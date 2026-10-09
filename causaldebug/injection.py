"""
injection.py
============
Entry point that wires Interceptor + GraphUpdater together for a live Aider session.

Provides:
  - CausalDebugSession  — context manager for a single Aider run
  - inject_into_aider() — convenience function used by experiments/

Usage (from an Aider wrapper script)::

    from causaldebug.injection import CausalDebugSession
    with CausalDebugSession() as session:
        # launch Aider here
        run_aider(...)

The session will:
  1. Open EventSink → JSONL log.
  2. Open GraphStore → SQLite DB.
  3. Install interceptor hooks into Aider.
  4. Start a background thread that tail-reads the log and feeds GraphUpdater.
  5. On exit: flush, remove hooks, join thread, close stores.
"""

from __future__ import annotations

import threading
import time
import uuid
import logging
from datetime import datetime, timezone
from pathlib import Path
from typing import Optional, Any

from causaldebug import config
from causaldebug.interceptor import Interceptor, EventSink
from causaldebug.graph.store import GraphStore
from causaldebug.graph.update import GraphUpdater
from causaldebug.scoring import rank
from causaldebug.scoring.rank import RankResult

logger = logging.getLogger(__name__)


def compact_context(
    ranked_results: list[RankResult],
    max_tokens: int = 500,
    model_name: str = "cl100k_base",
) -> str:
    """
    Takes top-k ranked nodes from rank.py and produces a token-bounded summary
    (file path, why relevant, snippet from past fix), using tiktoken to enforce max_tokens.
    """
    if not ranked_results:
        return ""

    lines = ["💡 [CAUSALDEBUG RETRIEVED CONTEXT]:"]

    for idx, r in enumerate(ranked_results, start=1):
        lines.append(f"• Candidate #{idx}: {r.rc_id} - {r.label}")
        lines.append(
            f"  - Why Relevant (Score: {r.final_score:.4f}): "
            f"Struct={r.score_struct:.2f}, Hist={r.score_hist:.2f}, "
            f"Rec={r.score_recency:.2f}, Cooc={r.score_cooccur:.2f}, Sim={r.score_sim:.2f}"
        )
        if r.fixes:
            fix_diff = r.fixes[0].get("diff_text", "").strip()
            if fix_diff:
                lines.append("  - Snippet from Past Fix:")
                lines.append("    ```diff")
                lines.append(f"    {fix_diff[:300]}")
                lines.append("    ```")

    full_text = "\n".join(lines)

    # Use tiktoken to enforce max_tokens limit
    try:
        import tiktoken
        try:
            encoding = tiktoken.get_encoding(model_name)
        except Exception:
            encoding = tiktoken.encoding_for_model("gpt-4o")

        tokens = encoding.encode(full_text)
        if len(tokens) > max_tokens:
            truncated_tokens = tokens[:max_tokens]
            full_text = encoding.decode(truncated_tokens) + "\n[... truncated by max_tokens limit ...]"
    except Exception:
        # Fallback character approximation (~4 chars per token)
        max_chars = max_tokens * 4
        if len(full_text) > max_chars:
            full_text = full_text[:max_chars] + "\n[... truncated by max_tokens limit ...]"

    return full_text


def patch_aider_prompt(session_id: str, db_path: Optional[Path] = None, max_tokens: int = 500, ablation_mode: str = "full"):
    """
    Adds ONE insertion point to Aider's prompt-assembly code (Coder.format_messages)
    that prepends compact_context summary when causaldebug_enabled=True.
    """
    try:
        from aider.coders import Coder

        orig_format_messages = Coder.format_messages

        def patched_format_messages(self_coder):
            chunks = orig_format_messages(self_coder)
            store = GraphStore(db_path)
            try:
                results = rank.rank(
                    query_text="Aider prompt failure",
                    error_sig="default",
                    store=store,
                    top_k=3,
                    ablation_mode=ablation_mode,
                )
                if results:
                    summary = compact_context(results, max_tokens=max_tokens)
                    if hasattr(chunks, "system") and chunks.system is not None:
                        if isinstance(chunks.system, list):
                            if chunks.system and isinstance(chunks.system[0], dict):
                                chunks.system.insert(0, {"role": "system", "content": summary})
                            else:
                                chunks.system.insert(0, summary)
                        else:
                            chunks.system = summary + "\n\n" + str(chunks.system)
                    elif hasattr(chunks, "all_messages"):
                        msgs = chunks.all_messages()
                        if msgs and isinstance(msgs, list) and len(msgs) > 0:
                            if isinstance(msgs[0], dict) and "content" in msgs[0]:
                                msgs[0]["content"] = summary + "\n\n" + str(msgs[0]["content"])
            except Exception as exc:
                logger.warning("Failed to inject CausalDebug context: %s", exc)
            finally:
                store.close()

            return chunks

        Coder.format_messages = patched_format_messages
        return orig_format_messages
    except Exception as exc:
        logger.warning("Could not patch Coder.format_messages: %s", exc)
        return None


class CausalDebugSession:
    """
    Context manager that activates CausalDebug for one Aider session.
    """

    def __init__(
        self,
        session_id: Optional[str] = None,
        db_path:    Optional[Path] = None,
        log_path:   Optional[Path] = None,
        embed:      bool = True,
        causaldebug_enabled: bool = True,
        max_tokens: int = 500,
        ablation_mode: str = "full",
    ) -> None:
        self.session_id          = session_id or str(uuid.uuid4())
        self.db_path             = Path(db_path  or config.DB_PATH)
        self.log_path            = Path(log_path or config.EVENT_LOG)
        self.embed               = embed
        self.causaldebug_enabled = causaldebug_enabled
        self.max_tokens          = max_tokens
        self.ablation_mode       = ablation_mode

        self._sink:      Optional[EventSink]    = None
        self._store:     Optional[GraphStore]   = None
        self._ic:        Optional[Interceptor]  = None
        self._updater:   Optional[GraphUpdater] = None
        self._thread:    Optional[threading.Thread] = None
        self._stop_evt:  threading.Event = threading.Event()
        self._orig_prompt_fn: Optional[Any] = None

    # ------------------------------------------------------------------
    # Context manager
    # ------------------------------------------------------------------

    def __enter__(self) -> "CausalDebugSession":
        if not self.causaldebug_enabled:
            logger.info("CausalDebugSession disabled (causaldebug_enabled=False)")
            return self

        self._sink    = EventSink(self.log_path)
        self._store   = GraphStore(self.db_path)
        self._store.register_session(
            self.session_id,
            datetime.now(timezone.utc).isoformat(),
        )
        self._ic      = Interceptor(self.session_id, self.db_path)
        self._updater = GraphUpdater(self._store, embed=self.embed)
        self._ic.install_hooks()
        self._orig_prompt_fn = patch_aider_prompt(self.session_id, self.db_path, self.max_tokens, self.ablation_mode)

        # Tail-read thread
        self._thread = threading.Thread(
            target=self._tail_log, daemon=True, name="causaldebug-tailer"
        )
        self._thread.start()
        logger.info("CausalDebugSession started: %s", self.session_id)
        return self

    def __exit__(self, *_) -> None:
        if not self.causaldebug_enabled:
            return

        self._stop_evt.set()
        if self._thread:
            self._thread.join(timeout=5)
        if self._ic:
            self._ic.remove_hooks()
        if self._orig_prompt_fn:
            try:
                from aider.coders import Coder
                Coder.format_messages = self._orig_prompt_fn
            except Exception:
                pass
        if self._sink:
            self._sink.close()
        if self._store:
            self._store.close()
        logger.info("CausalDebugSession closed: %s", self.session_id)

    # ------------------------------------------------------------------
    # Log tailer (runs in background thread)
    # ------------------------------------------------------------------

    def _tail_log(self) -> None:
        import json
        pos = 0
        while not self._stop_evt.is_set():
            try:
                with open(self.log_path, encoding="utf-8") as fh:
                    fh.seek(pos)
                    for line in fh:
                        line = line.strip()
                        if line:
                            try:
                                event = json.loads(line)
                                self._updater.process_event(event)  # type: ignore
                            except json.JSONDecodeError:
                                pass
                    pos = fh.tell()
            except FileNotFoundError:
                pass
            time.sleep(0.2)


# ---------------------------------------------------------------------------
# Convenience wrapper
# ---------------------------------------------------------------------------

def inject_into_agent(agent_fn, *args, causaldebug_enabled: bool = True, **kwargs):
    """
    Run any coding agent callable inside a CausalDebugSession.
    Compatible with OpenCode, Claude Code, Cursor, Windsurf, Antigravity, or custom agent runners.
    """
    with CausalDebugSession(causaldebug_enabled=causaldebug_enabled):
        return agent_fn(*args, **kwargs)


# Backward compatibility alias
inject_into_aider = inject_into_agent
