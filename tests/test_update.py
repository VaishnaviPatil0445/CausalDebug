"""
tests/test_update.py
====================
Tests GraphUpdater processing raw execution events and structured events.
Includes synthetic raw_events sequence test:
(read A -> edit A -> terminal fails -> edit A -> terminal passes)
asserting 1 Error node, 1 Fix node with outcome=success, and 1 FIXED_BY edge.
Also tests AST import parser and co-occurrence edges.
"""

import json
import uuid
import pytest
from pathlib import Path

from causaldebug.graph.store import GraphStore
from causaldebug.graph.update import (
    GraphUpdater, build_import_dependencies, parse_ast_imports, process_raw_events
)


@pytest.fixture
def store(tmp_path):
    s = GraphStore(tmp_path / "test_update.db")
    yield s
    s.close()


def test_synthetic_raw_events_sequence(store):
    """
    Synthetic sequence required by Phase 3:
      1. read A (file_read: file_A.py)
      2. edit A (edit_apply: file_A.py)
      3. terminal fails (shell_exec: pytest fails with AssertionError)
      4. edit A (edit_apply: file_A.py fix)
      5. terminal passes (shell_exec: pytest 1 passed)

    Asserts:
      - Exactly 1 Error node
      - Exactly 1 Fix node with outcome=success
      - Exactly 1 FIXED_BY edge linking Error -> Fix
    """
    updater = GraphUpdater(store, embed=False)
    session_id = "synthetic_session"

    # Step 1: Read A
    updater.process_event({
        "tool_name": "file_read",
        "arguments": json.dumps({"filename": "file_A.py"}),
        "result_summary": json.dumps({"content": "def func(): pass"}),
        "timestamp": "2025-01-01T00:00:00Z",
        "session_id": session_id,
    })

    # Step 2: Edit A (broken edit)
    updater.process_event({
        "tool_name": "edit_apply",
        "arguments": json.dumps({"filename": "file_A.py", "diff": "- return a + b\n+ return a - b"}),
        "result_summary": json.dumps({"status": "applied"}),
        "timestamp": "2025-01-01T00:01:00Z",
        "session_id": session_id,
    })

    # Step 3: Terminal fails
    updater.process_event({
        "tool_name": "shell_exec",
        "arguments": json.dumps({"command": "pytest test_a.py"}),
        "result_summary": json.dumps({
            "exit_code": 1,
            "output": "FAILED test_a.py::test_add - AssertionError: 1 != 2\nTraceback (most recent call last):\n  File 'test_a.py', line 5, in test_add\n    assert add(1, 1) == 2",
        }),
        "timestamp": "2025-01-01T00:02:00Z",
        "session_id": session_id,
    })

    # Step 4: Edit A (fix edit)
    updater.process_event({
        "tool_name": "edit_apply",
        "arguments": json.dumps({"filename": "file_A.py", "diff": "- return a - b\n+ return a + b"}),
        "result_summary": json.dumps({"status": "applied"}),
        "timestamp": "2025-01-01T00:03:00Z",
        "session_id": session_id,
    })

    # Step 5: Terminal passes
    updater.process_event({
        "tool_name": "shell_exec",
        "arguments": json.dumps({"command": "pytest test_a.py"}),
        "result_summary": json.dumps({
            "exit_code": 0,
            "output": "test_a.py . [100%]\n1 passed in 0.05s",
        }),
        "timestamp": "2025-01-01T00:04:00Z",
        "session_id": session_id,
    })

    # --- Assertions ---
    errors = store._con.execute("SELECT * FROM errors").fetchall()
    assert len(errors) == 1
    assert "AssertionError" in errors[0]["signature"] or "FAILED" in errors[0]["signature"]

    fixes = store._con.execute("SELECT * FROM fixes").fetchall()
    assert len(fixes) == 1
    assert "return a + b" in fixes[0]["diff"]

    fixed_by_edges = store._con.execute(
        "SELECT * FROM edges WHERE relation='FIXED_BY'"
    ).fetchall()
    assert len(fixed_by_edges) == 1
    assert fixed_by_edges[0]["src_id"] == errors[0]["error_id"]
    assert fixed_by_edges[0]["dst_id"] == fixes[0]["fix_id"]
    assert fixed_by_edges[0]["outcome"] == "success"


def test_cooccurrence_edges_for_read_files(store):
    updater = GraphUpdater(store, embed=False)
    session_id = "cooccur_session"

    # Read File A and File B
    updater.process_event({
        "tool_name": "file_read",
        "arguments": json.dumps({"filename": "file_A.py"}),
        "result_summary": "{}",
        "timestamp": "2025-01-01T00:00:00Z",
        "session_id": session_id,
    })
    updater.process_event({
        "tool_name": "file_read",
        "arguments": json.dumps({"filename": "file_B.py"}),
        "result_summary": "{}",
        "timestamp": "2025-01-01T00:01:00Z",
        "session_id": session_id,
    })

    # Edit B, fail, edit B, pass
    updater.process_event({"tool_name": "edit_apply", "arguments": json.dumps({"filename": "file_B.py", "diff": "d1"}), "result_summary": "{}", "timestamp": "t1", "session_id": session_id})
    updater.process_event({"tool_name": "shell_exec", "arguments": json.dumps({"cmd": "pytest"}), "result_summary": json.dumps({"exit_code": 1, "output": "AssertionError"}), "timestamp": "t2", "session_id": session_id})
    updater.process_event({"tool_name": "edit_apply", "arguments": json.dumps({"filename": "file_B.py", "diff": "d2"}), "result_summary": "{}", "timestamp": "t3", "session_id": session_id})
    updater.process_event({"tool_name": "shell_exec", "arguments": json.dumps({"cmd": "pytest"}), "result_summary": json.dumps({"exit_code": 0, "output": "1 passed"}), "timestamp": "t4", "session_id": session_id})

    # CO_OCCURRED_WITH edge created between file_A.py and file_B.py
    co_edges = store._con.execute("SELECT * FROM edges WHERE relation='CO_OCCURRED_WITH'").fetchall()
    assert len(co_edges) == 1
    assert {co_edges[0]["src_id"], co_edges[0]["dst_id"]} == {"file_A.py", "file_B.py"}


def test_ast_import_parser(tmp_path, store):
    # Create toy python files with imports
    mod_b = tmp_path / "helper.py"
    mod_b.write_text("def assist(): pass\n", encoding="utf-8")

    mod_a = tmp_path / "main.py"
    mod_a.write_text("import helper\nfrom helper import assist\n", encoding="utf-8")

    imports = parse_ast_imports(mod_a, tmp_path)
    assert imports == ["helper.py"]

    count = build_import_dependencies(store, tmp_path)
    assert count == 1

    dep_edges = store._con.execute("SELECT * FROM edges WHERE relation='DEPENDS_ON'").fetchall()
    assert len(dep_edges) == 1
    assert dep_edges[0]["src_id"] == "main.py"
    assert dep_edges[0]["dst_id"] == "helper.py"


def test_legacy_events(store):
    updater = GraphUpdater(store, embed=False)
    updater.process_event({
        "kind": "commit",
        "session_id": "s1",
        "timestamp": "ts",
        "payload": {"commit_hash": "c1", "message": "msg", "files": ["f1.py"]},
    })
    commits = store._con.execute("SELECT * FROM commits").fetchall()
    assert len(commits) == 1
