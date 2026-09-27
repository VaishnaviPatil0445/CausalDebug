"""
tests/test_store.py
===================
Acceptance check AC-0: GraphStore CRUD on an in-memory SQLite DB.
"""

import pytest
import tempfile
from pathlib import Path
from causaldebug.graph.store import GraphStore
from causaldebug.graph.schema import (
    CommitNode, FileNode, ErrorNode, RootCauseNode, FixNode, Edge,
    EDGE_COMMIT_TOUCHES_FILE, EDGE_ERROR_HAS_ROOT_CAUSE, EDGE_ROOT_CAUSE_HAS_FIX,
)


@pytest.fixture
def store(tmp_path):
    s = GraphStore(tmp_path / "test.db")
    yield s
    s.close()


def test_migrations_applied(store):
    tables = {r[0] for r in store._con.execute(
        "SELECT name FROM sqlite_master WHERE type='table'"
    ).fetchall()}
    assert {"commits", "files", "errors", "root_causes", "fixes", "edges",
            "cooccurrence", "sessions"}.issubset(tables)


def test_upsert_commit(store):
    node = CommitNode(commit_hash="abc123", message="fix", session_id="s1",
                      timestamp="2025-01-01T00:00:00Z", files=["a.py"])
    store.upsert_commit(node)
    row = store._con.execute("SELECT * FROM commits WHERE commit_hash='abc123'").fetchone()
    assert row is not None
    assert row["message"] == "fix"


def test_upsert_file(store):
    store.upsert_file(FileNode(path="src/foo.py", session_id="s1"))
    row = store._con.execute("SELECT * FROM files WHERE path='src/foo.py'").fetchone()
    assert row is not None


def test_upsert_error(store):
    node = ErrorNode(error_id="e1", error_text="NameError: x", source="pytest",
                     session_id="s1", timestamp="2025-01-01T00:00:00Z")
    store.upsert_error(node)
    row = store._con.execute("SELECT * FROM errors WHERE error_id='e1'").fetchone()
    assert row["source"] == "pytest"


def test_upsert_root_cause(store):
    node = RootCauseNode(rc_id="rc1", label="NameError", session_id="s1")
    store.upsert_root_cause(node)
    rows = store.get_all_root_causes()
    assert len(rows) == 1


def test_upsert_fix(store):
    node = FixNode(fix_id="f1", diff_text="+ import os", session_id="s1",
                   timestamp="2025-01-01T00:00:00Z")
    store.upsert_fix(node)
    rows = store.get_all_fixes()
    assert len(rows) == 1


def test_add_edge(store):
    edge_id = store.add_edge(Edge(
        src_id="abc123", src_type="commits",
        dst_id="src/foo.py", dst_type="files",
        relation=EDGE_COMMIT_TOUCHES_FILE,
    ))
    assert isinstance(edge_id, int)
    edges = store.get_edges("abc123")
    assert len(edges) == 1
    assert edges[0]["relation"] == "COMMIT_TOUCHES_FILE"


def test_cooccurrence(store):
    store.increment_cooccurrence("rc1", "NameError")
    store.increment_cooccurrence("rc1", "NameError")
    assert store.get_cooccurrence("rc1", "NameError") == 2
    assert store.get_cooccurrence("rc1", "missing") == 0


def test_get_fixes_for_root_cause(store):
    store.upsert_root_cause(RootCauseNode(rc_id="rc1", label="NameError", session_id="s1"))
    store.upsert_fix(FixNode(fix_id="f1", diff_text="+ import os", session_id="s1",
                             timestamp="2025-01-01T00:00:00Z"))
    store.add_edge(Edge(src_id="rc1", src_type="root_causes",
                        dst_id="f1", dst_type="fixes",
                        relation=EDGE_ROOT_CAUSE_HAS_FIX))
    fixes = store.get_fixes_for_root_cause("rc1")
    assert len(fixes) == 1
    assert fixes[0]["fix_id"] == "f1"
