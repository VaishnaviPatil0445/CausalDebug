"""
causaldebug/api.py
==================
Universal, Agent-Agnostic Python SDK for CausalDebug.

Allows ANY AI coding agent (OpenCode, Claude Code, Antigravity, SWE-agent, 
Devin-style agent, etc.) to:
1. Retrieve compact, 5-factor ranked causal debugging context for any error.
2. Record successful fixes and update the Causal Knowledge Graph.

Zero dependency on Aider.
"""

from __future__ import annotations

import json
import os
import uuid
import datetime
from pathlib import Path
from typing import Optional, Union, List, Dict, Any

from causaldebug import config
from causaldebug.graph.store import GraphStore
from causaldebug.graph.schema import FileNode, ErrorNode, RootCauseNode, FixNode, CommitNode
from causaldebug.scoring.rank import rank
from causaldebug.injection import compact_context


def _log_event(event_type: str, session_id: str, payload: dict):
    """Appends an event entry to data/events.jsonl for dashboard streaming."""
    try:
        from causaldebug import config
        event_path = config.EVENT_LOG if hasattr(config, "EVENT_LOG") else Path("data/events.jsonl")
        event_path = Path(event_path)
        event_path.parent.mkdir(parents=True, exist_ok=True)
        evt = {
            "type": event_type,
            "event_type": event_type,
            "session_id": session_id,
            "timestamp": datetime.datetime.now(datetime.timezone.utc).isoformat(),
            "payload": payload,
        }
        with open(event_path, "a", encoding="utf-8") as f:
            f.write(json.dumps(evt) + "\n")
    except Exception:
        pass


class CausalAgent:
    """
    Universal CausalDebug Client for any AI Coding Agent.
    """

    def __init__(self, db_path: Optional[Union[str, Path]] = None):
        if db_path is not None:
            self.db_path = Path(db_path)
        else:
            self.db_path = Path(config.DB_PATH)

        self.store = GraphStore(self.db_path)

    def retrieve_context(
        self,
        error_message: str,
        current_file: str = "",
        top_k: int = 3,
        max_tokens: int = 450,
        ablation_mode: str = "full",
        session_id: Optional[str] = None,
    ) -> str:
        """
        Queries the Causal Knowledge Graph using the 5-factor hybrid scoring algorithm,
        retrieves top-k historical fixes/root causes, and formats them into a compact,
        token-bounded prompt text block ready to inject into ANY LLM system prompt.
        """
        if not error_message:
            return ""

        err_sig = error_message.splitlines()[0] if error_message else ""
        ranked_results = rank(
            query_text=error_message,
            error_sig=err_sig,
            store=self.store,
            top_k=top_k,
            ablation_mode=ablation_mode,
        )

        if not ranked_results:
            return ""

        context = compact_context(ranked_results, max_tokens=max_tokens)

        # Log event if session is tracked
        if session_id:
            _log_event(
                event_type="context_retrieved",
                session_id=session_id,
                payload={
                    "error_signature": err_sig[:120],
                    "target_file": current_file,
                    "top_k": top_k,
                    "candidates_found": len(ranked_results),
                    "prompt_bytes": len(context),
                }
            )

        return context

    def record_fix(
        self,
        error_message: str,
        fixed_files: List[str],
        diff: str,
        root_cause_explanation: str = "",
        session_id: Optional[str] = None,
        commit_hash: Optional[str] = None,
        root_cause_id: Optional[str] = None,
        agent_name: str = "OpenCode",
    ) -> Dict[str, Any]:
        """
        Records a successful bug resolution into the SQLite Causal Knowledge Graph.
        Creates: SessionNode -> FileNode -> ErrorNode -> RootCauseNode -> FixNode + Causal Edges.
        """
        sess_id = session_id or f"opencode_sess_{uuid.uuid4().hex[:8]}"
        commit = commit_hash or f"commit_{uuid.uuid4().hex[:8]}"
        timestamp = datetime.datetime.now(datetime.timezone.utc).isoformat()

        # 0. Register session in sessions table
        self.store.register_session(
            session_id=sess_id,
            started_at=timestamp,
            meta={"agent_name": agent_name, "error_preview": error_message[:100]}
        )

        # 1. Upsert Files
        for fpath in fixed_files:
            self.store.upsert_file(FileNode(path=fpath, session_id=sess_id))

        # 2. Upsert Error Node
        err_sig = error_message.splitlines()[-1] if error_message else "UnknownError"
        err_id = f"err_{uuid.uuid4().hex[:8]}"
        self.store.upsert_error(ErrorNode(
            error_id=err_id,
            signature=err_sig,
            error_text=error_message[:400],
            stack_trace=error_message[:400],
            session_id=sess_id,
        ))

        # 3. Upsert Root Cause Node (with embedding if available)
        rc_id = root_cause_id or f"rc_{uuid.uuid4().hex[:8]}"
        rc_desc = root_cause_explanation or f"Root cause for {err_sig}"
        rc_emb = None
        try:
            from causaldebug.graph.update import _Embedder
            rc_emb = _Embedder.get().encode(rc_desc)
        except Exception:
            pass

        self.store.upsert_root_cause(RootCauseNode(
            rc_id=rc_id,
            description=rc_desc,
            label=rc_desc[:120],
            session_id=sess_id,
            embedding=rc_emb,
        ))

        # 4. Upsert Fix Node
        fix_id = f"fix_{uuid.uuid4().hex[:8]}"
        self.store.upsert_fix(FixNode(
            fix_id=fix_id,
            diff=diff[:800],
            diff_text=diff[:800],
            session_id=sess_id,
            commit_hash=commit,
        ))

        # 5. Connect Causal Edges with session_id attribution
        self.store.upsert_edge(
            source_id=err_id,
            target_id=rc_id,
            relation="CAUSED_BY",
            source_type="errors",
            target_type="root_causes",
            session_id=sess_id,
        )
        self.store.upsert_edge(
            source_id=rc_id,
            target_id=fix_id,
            relation="FIXED_BY",
            source_type="root_causes",
            target_type="fixes",
            session_id=sess_id,
        )

        for fpath in fixed_files:
            self.store.upsert_edge(
                source_id=rc_id,
                target_id=fpath,
                relation="LOCATED_IN",
                source_type="root_causes",
                target_type="files",
                session_id=sess_id,
            )

        # 6. Increment co-occurrence for 5-factor scoring
        try:
            self.store.increment_cooccurrence(rc_id, err_sig)
        except Exception:
            pass

        # 7. Append structured event to events.jsonl
        _log_event(
            event_type="fix_recorded",
            session_id=sess_id,
            payload={
                "error_id": err_id,
                "root_cause_id": rc_id,
                "fix_id": fix_id,
                "files_linked": fixed_files,
                "explanation": rc_desc[:160],
            }
        )

        return {
            "status": "success",
            "session_id": sess_id,
            "error_id": err_id,
            "root_cause_id": rc_id,
            "fix_id": fix_id,
            "files_linked": fixed_files,
        }

    def get_session_memory(self, session_id: str) -> Dict[str, Any]:
        """Returns the full graph memory created within a specific session."""
        return self.store.get_session_memory(session_id)

    def list_sessions(self) -> List[Dict[str, Any]]:
        """Returns all recorded sessions and their node counts."""
        return self.store.get_sessions()

    def close(self):
        """Close the underlying SQLite connection."""
        self.store.close()

    def __enter__(self):
        return self

    def __exit__(self, exc_type, exc_val, exc_tb):
        self.close()
