"""
tests/test_store.py
===================
Tests for GraphStore using a synthetic graph (3 files, 2 errors, 2 fixes).
Asserts node and edge upserts, frequency incrementing on conflict, and query
functions (get_edges_for_file, get_fixes_for_error_signature, get_dependency_neighbors).
"""

import pytest
from pathlib import Path
from causaldebug.graph.store import GraphStore
from causaldebug.graph.schema import (
    CommitNode, FileNode, ErrorNode, RootCauseNode, FixNode, SessionNode, Edge,
    EDGE_CAUSED, EDGE_FIXED_BY, EDGE_FIX_TOUCHED, EDGE_DEPENDS_ON, EDGE_CO_OCCURRED_WITH,
    EDGE_COMMIT_TOUCHES_FILE, EDGE_ERROR_HAS_ROOT_CAUSE, EDGE_ROOT_CAUSE_HAS_FIX,
)


@pytest.fixture
def store(tmp_path):
    s = GraphStore(tmp_path / "synthetic_graph.db")
    yield s
    s.close()


@pytest.fixture
def synthetic_graph(store):
    """
    Populates a synthetic graph with:
      - 3 Files: app.py, utils.py, models.py
      - 2 Errors: Err_TypeError, Err_ImportError
      - 2 Fixes: Fix_1, Fix_2
      - 1 Session: Sess_1
      - 1 Commit: Commit_1
    """
    # 1. Upsert Nodes
    store.upsert_node("Session", {"session_id": "Sess_1", "agent_name": "Aider"})
    store.upsert_node("Commit", {"commit_hash": "Commit_1", "message": "Initial work", "files": ["app.py", "utils.py"]})

    store.upsert_node("File", {"path": "app.py"})
    store.upsert_node("File", {"path": "utils.py"})
    store.upsert_node("File", {"path": "models.py"})

    store.upsert_node("Error", {
        "error_id": "Err_TypeError",
        "signature": "TypeError: expected int",
        "stack_trace": "TypeError: expected int at utils.py:10",
        "source": "pytest",
    })
    store.upsert_node("Error", {
        "error_id": "Err_ImportError",
        "signature": "ImportError: cannot import name foo",
        "stack_trace": "ImportError: cannot import name foo at app.py:2",
        "source": "pytest",
    })

    store.upsert_node("Fix", {
        "fix_id": "Fix_1",
        "diff": "+ int(val) in utils.py",
    })
    store.upsert_node("Fix", {
        "fix_id": "Fix_2",
        "diff": "+ import foo in app.py",
    })

    # 2. Upsert Edges
    store.upsert_edge("app.py", "utils.py", EDGE_DEPENDS_ON)
    store.upsert_edge("utils.py", "models.py", EDGE_DEPENDS_ON)

    store.upsert_edge("utils.py", "Err_TypeError", EDGE_CAUSED)
    store.upsert_edge("Err_TypeError", "Fix_1", EDGE_FIXED_BY)
    store.upsert_edge("Fix_1", "utils.py", EDGE_FIX_TOUCHED)

    store.upsert_edge("app.py", "Err_ImportError", EDGE_CAUSED)
    store.upsert_edge("Err_ImportError", "Fix_2", EDGE_FIXED_BY)
    store.upsert_edge("Fix_2", "app.py", EDGE_FIX_TOUCHED)

    store.upsert_edge("Err_TypeError", "Err_ImportError", EDGE_CO_OCCURRED_WITH)

    return store


# ---------------------------------------------------------------------------
# Test Cases
# ---------------------------------------------------------------------------

def test_migrations_applied(store):
    tables = {r[0] for r in store._con.execute(
        "SELECT name FROM sqlite_master WHERE type='table'"
    ).fetchall()}
    assert {"commits", "files", "errors", "root_causes", "fixes", "edges",
            "cooccurrence", "sessions"}.issubset(tables)


def test_upsert_all_node_types(store):
    store.upsert_node("Commit", {"commit_hash": "c1", "message": "msg"})
    store.upsert_node("File", {"path": "f1.py"})
    store.upsert_node("Error", {"error_id": "e1", "signature": "Sig1", "stack_trace": "Trace1"})
    store.upsert_node("RootCause", {"rc_id": "rc1", "description": "RC desc"})
    store.upsert_node("Fix", {"fix_id": "fix1", "diff": "diff text"})
    store.upsert_node("Session", {"session_id": "s1", "agent_name": "Aider"})

    assert store._con.execute("SELECT COUNT(*) FROM commits").fetchone()[0] == 1
    assert store._con.execute("SELECT COUNT(*) FROM files").fetchone()[0] == 1
    assert store._con.execute("SELECT COUNT(*) FROM errors").fetchone()[0] == 1
    assert store._con.execute("SELECT COUNT(*) FROM root_causes").fetchone()[0] == 1
    assert store._con.execute("SELECT COUNT(*) FROM fixes").fetchone()[0] == 1
    assert store._con.execute("SELECT COUNT(*) FROM sessions").fetchone()[0] == 1


def test_upsert_edge_frequency_increment(store):
    # First insert
    store.upsert_edge("app.py", "utils.py", EDGE_DEPENDS_ON)
    row = store._con.execute(
        "SELECT frequency FROM edges WHERE src_id='app.py' AND dst_id='utils.py' AND relation='DEPENDS_ON'"
    ).fetchone()
    assert row["frequency"] == 1

    # Conflict insert -> should increment frequency to 2
    store.upsert_edge("app.py", "utils.py", EDGE_DEPENDS_ON)
    row = store._con.execute(
        "SELECT frequency FROM edges WHERE src_id='app.py' AND dst_id='utils.py' AND relation='DEPENDS_ON'"
    ).fetchone()
    assert row["frequency"] == 2


def test_get_dependency_neighbors(synthetic_graph):
    neighbors_app = synthetic_graph.get_dependency_neighbors("app.py")
    assert "utils.py" in neighbors_app

    neighbors_utils = synthetic_graph.get_dependency_neighbors("utils.py")
    assert set(neighbors_utils) == {"app.py", "models.py"}


def test_get_edges_for_file(synthetic_graph):
    edges_utils = synthetic_graph.get_edges_for_file("utils.py")
    # utils.py is in: app->utils (DEPENDS_ON), utils->models (DEPENDS_ON), utils->Err_TypeError (CAUSED), Fix_1->utils (FIX_TOUCHED)
    assert len(edges_utils) == 4
    relations = {e["relation"] for e in edges_utils}
    assert {EDGE_DEPENDS_ON, EDGE_CAUSED, EDGE_FIX_TOUCHED}.issubset(relations)


def test_get_fixes_for_error_signature(synthetic_graph):
    fixes = synthetic_graph.get_fixes_for_error_signature("TypeError: expected int")
    assert len(fixes) == 1
    assert fixes[0]["fix_id"] == "Fix_1"
    assert "int(val)" in fixes[0]["diff"]


def test_legacy_methods(store):
    # Ensure legacy methods work without error for backwards compatibility
    store.upsert_commit(CommitNode(commit_hash="abc", message="msg"))
    store.upsert_file(FileNode(path="foo.py"))
    store.upsert_error(ErrorNode(error_id="e1", error_text="txt", source="src", timestamp="ts", signature="sig"))
    store.upsert_root_cause(RootCauseNode(rc_id="rc1", label="lbl"))
    store.upsert_fix(FixNode(fix_id="f1", diff_text="diff", timestamp="ts"))
    store.add_edge(Edge(src_id="rc1", dst_id="f1", relation=EDGE_ROOT_CAUSE_HAS_FIX))

    fixes = store.get_fixes_for_root_cause("rc1")
    assert len(fixes) == 1
    assert fixes[0]["fix_id"] == "f1"
