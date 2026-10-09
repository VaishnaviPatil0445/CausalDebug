"""
tests/test_interceptor.py
=========================
Smoke test & transparency test for CausalDebug Interceptor.

1. Verifies decorator logs tool_name, arguments, result_summary, timestamp, session_id into raw_events.
2. Verifies wrapper is completely transparent (preserves return values, control flow, exceptions).
3. Verifies running wrapped vs unwrapped file modifications on a toy repo produces byte-identical diffs.
"""

import sqlite3
import tempfile
import pytest
from pathlib import Path

from causaldebug.interceptor import intercept_tool, Interceptor, log_raw_event


class AgentIO:
    """Mock agent file I/O harness for testing transparent tool interception."""
    def read_text(self, path):
        return Path(path).read_text(encoding="utf-8")

    def write_text(self, path, content):
        Path(path).write_text(content, encoding="utf-8")


def test_log_raw_event(tmp_path):
    db_path = tmp_path / "test_events.db"
    row_id = log_raw_event(
        tool_name="test_tool",
        arguments={"arg1": "val1"},
        result_summary={"status": "ok"},
        session_id="session_123",
        db_path=db_path,
    )
    assert isinstance(row_id, int)

    with sqlite3.connect(str(db_path)) as con:
        con.row_factory = sqlite3.Row
        row = con.execute("SELECT * FROM raw_events WHERE event_id=?", (row_id,)).fetchone()
        assert row["tool_name"] == "test_tool"
        assert "arg1" in row["arguments"]
        assert "ok" in row["result_summary"]
        assert row["session_id"] == "session_123"


def test_decorator_transparency(tmp_path):
    db_path = tmp_path / "test_events.db"

    @intercept_tool("add_func", session_id="s1", db_path=db_path)
    def add(a, b):
        return a + b

    @intercept_tool("fail_func", session_id="s1", db_path=db_path)
    def fail():
        raise ValueError("deliberate failure")

    # 1. Check successful call
    res = add(10, 20)
    assert res == 30

    # 2. Check exception re-raised
    with pytest.raises(ValueError, match="deliberate failure"):
        fail()

    # 3. Check DB entries
    with sqlite3.connect(str(db_path)) as con:
        con.row_factory = sqlite3.Row
        rows = con.execute("SELECT * FROM raw_events ORDER BY event_id ASC").fetchall()
        assert len(rows) == 2
        assert rows[0]["tool_name"] == "add_func"
        assert rows[0]["result_summary"] == '{"status": "success", "result": "30"}'

        assert rows[1]["tool_name"] == "fail_func"
        assert "ValueError" in rows[1]["result_summary"]


def test_interceptor_hooks_installation(tmp_path):
    db_path = tmp_path / "interceptor_hooks.db"
    ic = Interceptor(session_id="test_hook_session", db_path=db_path)

    io = AgentIO()
    try:
        ic.install_hooks(io)
        assert ic.installed

        # Invoke read_text (should log raw_event for file_read)
        test_file = tmp_path / "sample.txt"
        test_file.write_text("hello world", encoding="utf-8")

        content = io.read_text(str(test_file))
        assert content == "hello world"

        # Verify raw_events table has log
        with sqlite3.connect(str(db_path)) as con:
            rows = con.execute("SELECT * FROM raw_events WHERE tool_name='file_read'").fetchall()
            assert len(rows) >= 1

    finally:
        ic.remove_hooks()
        assert not ic.installed


def test_interceptor_smoke_test_byte_identical(tmp_path):
    """
    Smoke test: runs file operations on a toy repo with a broken function
    both unwrapped and wrapped, asserting the output diff/content is byte-identical.
    """
    db_path = tmp_path / "smoke_events.db"
    target_file = tmp_path / "calculator.py"

    broken_code = "def add(a, b):\n    # Broken implementation\n    return a - b\n"
    fixed_code  = "def add(a, b):\n    # Fixed implementation\n    return a + b\n"

    # --- Run 1: UNWRAPPED ---
    target_file.write_text(broken_code, encoding="utf-8")
    io_unwrapped = AgentIO()

    # Unwrapped write
    io_unwrapped.write_text(str(target_file), fixed_code)
    unwrapped_result_bytes = target_file.read_bytes()

    # Reset file
    target_file.write_text(broken_code, encoding="utf-8")

    # --- Run 2: WRAPPED with Interceptor ---
    io_wrapped = AgentIO()
    ic = Interceptor(session_id="smoke_test_session", db_path=db_path)
    ic.install_hooks(io_wrapped)
    try:
        io_wrapped.write_text(str(target_file), fixed_code)
        wrapped_result_bytes = target_file.read_bytes()
    finally:
        ic.remove_hooks()

    # --- Verification ---
    # 1. Output must be byte-identical!
    assert unwrapped_result_bytes == wrapped_result_bytes

    # 2. Raw events table must have logged the edit_apply event
    with sqlite3.connect(str(db_path)) as con:
        con.row_factory = sqlite3.Row
        events = con.execute("SELECT * FROM raw_events WHERE session_id='smoke_test_session'").fetchall()
        assert len(events) >= 1
        assert events[0]["tool_name"] == "edit_apply"
