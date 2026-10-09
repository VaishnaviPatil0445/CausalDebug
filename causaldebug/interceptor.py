"""
interceptor.py
==============
Intercepts raw execution events from Aider's runtime.

Patches Aider's core functions:
  - File reading: InputOutput.read_text (tool_name="file_read")
  - Shell execution: Commands.run (tool_name="shell_exec")
  - Edit application: Coder.apply_edits / InputOutput.write_text (tool_name="edit_apply")

Logs {tool_name, arguments, result_summary, timestamp, session_id} into the
raw_events table in SQLite without altering return values, exceptions, or control flow.
"""

from __future__ import annotations

import json
import sqlite3
import functools
import logging
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Callable, Optional

from causaldebug import config

logger = logging.getLogger(__name__)

# Default DB Path
def _get_db_path(custom_path: Optional[Path] = None) -> Path:
    p = Path(custom_path or config.DB_PATH)
    p.parent.mkdir(parents=True, exist_ok=True)
    return p


def init_raw_events_table(db_path: Optional[Path] = None) -> None:
    """Ensure the raw_events table exists in the database."""
    p = _get_db_path(db_path)
    with sqlite3.connect(str(p)) as con:
        con.execute("""
            CREATE TABLE IF NOT EXISTS raw_events (
                event_id       INTEGER PRIMARY KEY AUTOINCREMENT,
                tool_name      TEXT NOT NULL,
                arguments      TEXT NOT NULL,
                result_summary TEXT NOT NULL,
                timestamp      TEXT NOT NULL,
                session_id     TEXT NOT NULL
            );
        """)
        con.execute("CREATE INDEX IF NOT EXISTS idx_raw_events_session ON raw_events(session_id);")
        con.execute("CREATE INDEX IF NOT EXISTS idx_raw_events_tool ON raw_events(tool_name);")
        con.commit()


def log_raw_event(
    tool_name: str,
    arguments: Any,
    result_summary: Any,
    session_id: str = "default",
    db_path: Optional[Path] = None,
) -> int:
    """Logs a single tool execution into the raw_events table in SQLite."""
    p = _get_db_path(db_path)
    init_raw_events_table(p)

    args_str = json.dumps(arguments, default=str) if not isinstance(arguments, str) else arguments
    res_str  = json.dumps(result_summary, default=str) if not isinstance(result_summary, str) else result_summary
    ts       = datetime.now(timezone.utc).isoformat()

    with sqlite3.connect(str(p)) as con:
        cur = con.execute(
            """INSERT INTO raw_events (tool_name, arguments, result_summary, timestamp, session_id)
               VALUES (?, ?, ?, ?, ?)""",
            (tool_name, args_str[:2000], res_str[:2000], ts, session_id)
        )
        con.commit()
        return cur.lastrowid  # type: ignore[return-value]


def intercept_tool(
    tool_name: str,
    session_id: str = "default",
    db_path: Optional[Path] = None,
) -> Callable:
    """
    Decorator for wrapping functions to capture raw_events without modifying control flow.
    """
    def decorator(fn: Callable) -> Callable:
        @functools.wraps(fn)
        def wrapper(*args, **kwargs):
            # Extract arguments
            arg_data = {"args": args[1:] if args and hasattr(args[0], fn.__name__) else args, "kwargs": kwargs}

            try:
                result = fn(*args, **kwargs)
                res_summary = {"status": "success", "result": str(result)[:500]}
                try:
                    log_raw_event(
                        tool_name=tool_name,
                        arguments=arg_data,
                        result_summary=res_summary,
                        session_id=session_id,
                        db_path=db_path,
                    )
                except Exception as log_exc:
                    logger.warning("Failed to log raw_event: %s", log_exc)
                return result

            except Exception as exc:
                res_summary = {"status": "error", "error": f"{type(exc).__name__}: {str(exc)}"}
                try:
                    log_raw_event(
                        tool_name=tool_name,
                        arguments=arg_data,
                        result_summary=res_summary,
                        session_id=session_id,
                        db_path=db_path,
                    )
                except Exception as log_exc:
                    logger.warning("Failed to log raw_event on exception: %s", log_exc)
                raise exc   # NEVER modify control flow or swallow exceptions

        return wrapper
    return decorator


# ---------------------------------------------------------------------------
# Universal Interceptor Hook Manager for AI Coding Agents
# ---------------------------------------------------------------------------

class Interceptor:
    """
    Universal tool and execution interceptor for AI coding agents.
    Provides transparent telemetry recording for file operations, shell executions,
    and code edits across any agent runtime (OpenCode, Claude Code, Windsurf, Cursor, Antigravity).
    """

    def __init__(self, session_id: str = "default", db_path: Optional[Path] = None) -> None:
        self.session_id = session_id
        self.db_path    = db_path
        self._originals: dict[str, Any] = {}
        self.installed  = False

    def hook_callable(self, target_obj: Any, attr_name: str, tool_name: str) -> None:
        """Universally intercept any method on any agent or harness."""
        init_raw_events_table(self.db_path)
        orig = getattr(target_obj, attr_name)
        key = f"{id(target_obj)}_{attr_name}"
        self._originals[key] = (target_obj, attr_name, orig)
        setattr(target_obj, attr_name, intercept_tool(tool_name, self.session_id, self.db_path)(orig))
        self.installed = True

    def install_hooks(self, target: Optional[Any] = None) -> None:
        """Installs interceptor hooks on target or runtime environment."""
        if self.installed:
            return

        init_raw_events_table(self.db_path)

        # If a custom agent target is supplied with read_text/write_text
        if target is not None:
            if hasattr(target, "read_text"):
                self.hook_callable(target, "read_text", "file_read")
            if hasattr(target, "write_text"):
                self.hook_callable(target, "write_text", "edit_apply")
            if hasattr(target, "run"):
                self.hook_callable(target, "run", "shell_exec")
            self.installed = True
            return

        # Optional fallback for legacy environments
        try:
            import importlib
            aider_io = importlib.util.find_spec("aider.io")
            if aider_io is not None:
                from aider.io import InputOutput
                self._originals["read_text"] = (InputOutput, "read_text", InputOutput.read_text)
                InputOutput.read_text = intercept_tool("file_read", self.session_id, self.db_path)(InputOutput.read_text)
                self._originals["write_text"] = (InputOutput, "write_text", InputOutput.write_text)
                InputOutput.write_text = intercept_tool("edit_apply", self.session_id, self.db_path)(InputOutput.write_text)
        except Exception:
            pass

        self.installed = True
        logger.info("CausalDebug Interceptor hooks initialized for session: %s", self.session_id)

    def remove_hooks(self) -> None:
        if not self.installed:
            return

        for key, val in list(self._originals.items()):
            if isinstance(val, tuple) and len(val) == 3:
                obj, attr, orig_fn = val
                setattr(obj, attr, orig_fn)

        self._originals.clear()
        self.installed = False
        logger.info("CausalDebug Interceptor hooks removed.")


# Legacy / EventSink support
class EventSink:
    def __init__(self, log_path: Path) -> None:
        self.log_path = Path(log_path)
        self.log_path.parent.mkdir(parents=True, exist_ok=True)
        self._fh = self.log_path.open("a", encoding="utf-8")

    def emit(self, event: dict) -> None:
        self._fh.write(json.dumps(event) + "\n")
        self._fh.flush()

    def close(self) -> None:
        self._fh.close()
