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
from typing import Optional

from causaldebug import config
from causaldebug.interceptor import Interceptor, EventSink
from causaldebug.graph.store import GraphStore
from causaldebug.graph.update import GraphUpdater

logger = logging.getLogger(__name__)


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
    ) -> None:
        self.session_id = session_id or str(uuid.uuid4())
        self.db_path    = Path(db_path  or config.DB_PATH)
        self.log_path   = Path(log_path or config.EVENT_LOG)
        self.embed      = embed

        self._sink:      Optional[EventSink]    = None
        self._store:     Optional[GraphStore]   = None
        self._ic:        Optional[Interceptor]  = None
        self._updater:   Optional[GraphUpdater] = None
        self._thread:    Optional[threading.Thread] = None
        self._stop_evt:  threading.Event = threading.Event()

    # ------------------------------------------------------------------
    # Context manager
    # ------------------------------------------------------------------

    def __enter__(self) -> "CausalDebugSession":
        self._sink    = EventSink(self.log_path)
        self._store   = GraphStore(self.db_path)
        self._store.register_session(
            self.session_id,
            datetime.now(timezone.utc).isoformat(),
        )
        self._ic      = Interceptor(self.session_id, self.db_path)
        self._updater = GraphUpdater(self._store, embed=self.embed)
        self._ic.install_hooks()

        # Tail-read thread
        self._thread = threading.Thread(
            target=self._tail_log, daemon=True, name="causaldebug-tailer"
        )
        self._thread.start()
        logger.info("CausalDebugSession started: %s", self.session_id)
        return self

    def __exit__(self, *_) -> None:
        self._stop_evt.set()
        if self._thread:
            self._thread.join(timeout=5)
        if self._ic:
            self._ic.remove_hooks()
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

def inject_into_aider(aider_fn, *args, **kwargs):
    """
    Run aider_fn inside a CausalDebugSession.

    Example::
        from aider.main import main as aider_main
        inject_into_aider(aider_main, ["--yes", "--model", "gpt-4o", ...])
    """
    with CausalDebugSession():
        return aider_fn(*args, **kwargs)
