"""
tests/test_update.py
====================
Tests GraphUpdater processing raw execution events and structured events.
Includes synthetic raw_events sequence test with git commit capture:
(read A -> edit A -> terminal fails -> edit A -> terminal passes -> git commit created)
asserting the full chain Commit -> File -> Error -> RootCause -> Fix can be
walked with a single query, and that Commit links back to the Fix it produced.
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


def test_synthetic_raw_events_sequence_with_commit(store):
    """
    Synthetic sequence:
      1. read A (file_read: file_A.py)
      2. edit A (edit_apply: file_A.py)
      3. terminal fails (shell_exec: pytest fails with AssertionError)
      4. edit A (edit_apply: file_A.py fix)
      5. terminal passes (shell_exec: pytest 1 passed) + Git commit created

    Asserts:
      - 1 Commit node created
      - 1 Error node created
      - 1 RootCause node created
      - 1 Fix node created with outcome=success and commit_hash link
      - RESULTED_IN edge links Fix -> Commit
      - FIX_TOUCHED edge links Commit -> file_A.py
      - Single query walk_causal_chain(commit_hash) returns full chain!
    """
    updater = GraphUpdater(store, embed=False)
    session_id = "synthetic_commit_session"
    fake_commit_hash = "abc123456789def0"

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

    # Step 5: Terminal passes with Git commit info
    updater.process_event({
        "tool_name": "shell_exec",
        "arguments": json.dumps({"command": "pytest test_a.py"}),
        "result_summary": json.dumps({
            "exit_code": 0,
            "output": "test_a.py . [100%]\n1 passed in 0.05s",
        }),
        "git_commit": {
            "commit_hash": fake_commit_hash,
            "message": "fix: correct addition operator in file_A.py",
            "timestamp": "2025-01-01T00:04:00Z",
            "files": ["file_A.py"],
        },
        "timestamp": "2025-01-01T00:04:00Z",
        "session_id": session_id,
    })

    # --- Assertions ---
    # 1. Commit Node
    commit_row = store._con.execute("SELECT * FROM commits WHERE commit_hash=?", (fake_commit_hash,)).fetchone()
    assert commit_row is not None
    assert commit_row["message"] == "fix: correct addition operator in file_A.py"

    # 2. Fix Node linked to Commit
    fix_row = store._con.execute("SELECT * FROM fixes WHERE commit_hash=?", (fake_commit_hash,)).fetchone()
    assert fix_row is not None
    assert "return a + b" in fix_row["diff"]

    # 3. RESULTED_IN Edge
    res_edge = store._con.execute(
        "SELECT * FROM edges WHERE relation='RESULTED_IN' AND src_id=? AND dst_id=?",
        (fix_row["fix_id"], fake_commit_hash)
    ).fetchone()
    assert res_edge is not None
    assert res_edge["outcome"] == "success"

    # 4. FIX_TOUCHED Edge from Commit -> file_A.py
    touch_edge = store._con.execute(
        "SELECT * FROM edges WHERE relation='FIX_TOUCHED' AND src_id=? AND dst_id='file_A.py'",
        (fake_commit_hash,)
    ).fetchone()
    assert touch_edge is not None

    # 5. Single Query Walk Causal Chain!
    chain = store.walk_causal_chain(fake_commit_hash)
    assert chain["commit"]["commit_hash"] == fake_commit_hash
    assert chain["fix"]["fix_id"] == fix_row["fix_id"]
    assert chain["error"] is not None
    assert "AssertionError" in chain["error"]["signature"] or "FAILED" in chain["error"]["signature"]
    assert chain["root_cause"] is not None
    assert len(chain["files"]) >= 1


def test_cooccurrence_edges_for_read_files(store):
    updater = GraphUpdater(store, embed=False)
    session_id = "cooccur_session"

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

    updater.process_event({"tool_name": "edit_apply", "arguments": json.dumps({"filename": "file_B.py", "diff": "d1"}), "result_summary": "{}", "timestamp": "t1", "session_id": session_id})
    updater.process_event({"tool_name": "shell_exec", "arguments": json.dumps({"cmd": "pytest"}), "result_summary": json.dumps({"exit_code": 1, "output": "AssertionError"}), "timestamp": "t2", "session_id": session_id})
    updater.process_event({"tool_name": "edit_apply", "arguments": json.dumps({"filename": "file_B.py", "diff": "d2"}), "result_summary": "{}", "timestamp": "t3", "session_id": session_id})
    updater.process_event({"tool_name": "shell_exec", "arguments": json.dumps({"cmd": "pytest"}), "result_summary": json.dumps({"exit_code": 0, "output": "1 passed"}), "timestamp": "t4", "session_id": session_id})

    co_edges = store._con.execute("SELECT * FROM edges WHERE relation='CO_OCCURRED_WITH'").fetchall()
    assert len(co_edges) == 1
    assert {co_edges[0]["src_id"], co_edges[0]["dst_id"]} == {"file_A.py", "file_B.py"}


def test_ast_import_parser(tmp_path, store):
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
