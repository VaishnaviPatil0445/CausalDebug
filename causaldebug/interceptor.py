"""
interceptor.py
==============
Intercepts raw execution events from Aider's runtime.

Responsibility (phase boundary):
  - CAPTURE only: hook into Aider's file I/O, git operations, and stderr/stdout
    streams and emit structured EventRecord objects.
  - Does NOT touch the causal graph — that is graph/update.py's job.

EventRecord schema (emitted as dicts, written to a JSONL event log):
  {
    "event_id":   str,          # uuid4
    "timestamp":  str,          # ISO-8601
    "kind":       str,          # "commit" | "file_write" | "error" | "llm_response"
    "session_id": str,          # ties events to one Aider run
    "payload":    dict          # kind-specific fields (see inline comments below)
  }

Patching strategy:
  - Monkey-patch aider.io.InputOutput  (for user/assistant chat lines)
  - Monkey-patch aider.repo.GitRepo    (for commit metadata)
  - Wrap subprocess calls in aider.run_cmd for shell errors
  - All patches applied via install_hooks() / remove_hooks()

NOTE: This module is intentionally side-effect free until install_hooks() is called.
"""

from __future__ import annotations

import json
import uuid
import logging
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Callable

logger = logging.getLogger(__name__)

# ---------------------------------------------------------------------------
# Public event kinds
# ---------------------------------------------------------------------------
KIND_COMMIT       = "commit"
KIND_FILE_WRITE   = "file_write"
KIND_ERROR        = "error"
KIND_LLM_RESPONSE = "llm_response"

# ---------------------------------------------------------------------------
# EventRecord helpers
# ---------------------------------------------------------------------------

def _make_event(kind: str, session_id: str, payload: dict[str, Any]) -> dict:
    return {
        "event_id":  str(uuid.uuid4()),
        "timestamp": datetime.now(timezone.utc).isoformat(),
        "kind":      kind,
        "session_id": session_id,
        "payload":   payload,
    }


class EventSink:
    """
    Collects emitted events and writes them to a JSONL file.
    Consumers (graph/update.py) read from this file independently.
    """

    def __init__(self, log_path: Path) -> None:
        self.log_path = Path(log_path)
        self.log_path.parent.mkdir(parents=True, exist_ok=True)
        self._fh = self.log_path.open("a", encoding="utf-8")
        logger.info("EventSink opened: %s", self.log_path)

    def emit(self, event: dict) -> None:
        self._fh.write(json.dumps(event) + "\n")
        self._fh.flush()

    def close(self) -> None:
        self._fh.close()


# ---------------------------------------------------------------------------
# Interceptor — thin wrapper around EventSink
# ---------------------------------------------------------------------------

class Interceptor:
    """
    Central interceptor object.  One instance per Aider session.

    Usage::
        sink = EventSink(Path("events.jsonl"))
        ic   = Interceptor(session_id="abc123", sink=sink)
        ic.install_hooks()
        ...   # run Aider
        ic.remove_hooks()
        sink.close()
    """

    def __init__(self, session_id: str, sink: EventSink) -> None:
        self.session_id = session_id
        self.sink       = sink
        self._originals: dict[str, Any] = {}

    # ------------------------------------------------------------------
    # Emit helpers (called by patched functions)
    # ------------------------------------------------------------------

    def emit_commit(self, commit_hash: str, message: str, files: list[str]) -> None:
        self.sink.emit(_make_event(KIND_COMMIT, self.session_id, {
            "commit_hash": commit_hash,
            "message":     message,
            "files":       files,
        }))

    def emit_file_write(self, path: str, content_snippet: str) -> None:
        self.sink.emit(_make_event(KIND_FILE_WRITE, self.session_id, {
            "path":            path,
            "content_snippet": content_snippet[:200],   # truncate for storage
        }))

    def emit_error(self, error_text: str, source: str) -> None:
        self.sink.emit(_make_event(KIND_ERROR, self.session_id, {
            "error_text": error_text,
            "source":     source,
        }))

    def emit_llm_response(self, role: str, content: str) -> None:
        self.sink.emit(_make_event(KIND_LLM_RESPONSE, self.session_id, {
            "role":    role,
            "content": content[:500],   # truncate
        }))

    # ------------------------------------------------------------------
    # Hook management  (stubs — filled in after Aider import analysis)
    # ------------------------------------------------------------------

    def install_hooks(self) -> None:
        """
        Monkey-patch Aider internals.
        Implemented in Phase 1 once Aider import paths are confirmed.
        """
        logger.warning("install_hooks() is a stub — implement after Phase 1 import audit.")

    def remove_hooks(self) -> None:
        """Restore original Aider methods."""
        logger.warning("remove_hooks() is a stub — implement after Phase 1 import audit.")
