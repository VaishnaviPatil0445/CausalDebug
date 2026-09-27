"""
tests/test_schema.py
====================
Acceptance check AC-0: verify all dataclasses instantiate and edge constants exist.
"""

import pytest
from causaldebug.graph.schema import (
    CommitNode, FileNode, ErrorNode, RootCauseNode, FixNode, Edge,
    EDGE_COMMIT_TOUCHES_FILE, EDGE_FILE_CAUSES_ERROR,
    EDGE_ERROR_HAS_ROOT_CAUSE, EDGE_ROOT_CAUSE_HAS_FIX, EDGE_FIX_MODIFIES_FILE,
)


def test_commit_node():
    n = CommitNode(commit_hash="abc", message="fix bug", session_id="s1",
                   timestamp="2025-01-01T00:00:00Z")
    assert n.commit_hash == "abc"
    assert n.embedding is None


def test_file_node():
    n = FileNode(path="src/foo.py", session_id="s1")
    assert n.path == "src/foo.py"


def test_error_node():
    n = ErrorNode(error_id="e1", error_text="NameError", source="pytest",
                  session_id="s1", timestamp="2025-01-01T00:00:00Z")
    assert n.source == "pytest"


def test_root_cause_node():
    n = RootCauseNode(rc_id="rc1", label="NameError in foo.py", session_id="s1")
    assert "NameError" in n.label


def test_fix_node():
    n = FixNode(fix_id="f1", diff_text="+ import os", session_id="s1",
                timestamp="2025-01-01T00:00:00Z")
    assert n.diff_text.startswith("+")


def test_edge():
    e = Edge(src_id="abc", src_type="commits", dst_id="src/foo.py",
             dst_type="files", relation=EDGE_COMMIT_TOUCHES_FILE)
    assert e.weight == 1.0


def test_edge_constants():
    assert EDGE_COMMIT_TOUCHES_FILE  == "COMMIT_TOUCHES_FILE"
    assert EDGE_FILE_CAUSES_ERROR    == "FILE_CAUSES_ERROR"
    assert EDGE_ERROR_HAS_ROOT_CAUSE == "ERROR_HAS_ROOT_CAUSE"
    assert EDGE_ROOT_CAUSE_HAS_FIX   == "ROOT_CAUSE_HAS_FIX"
    assert EDGE_FIX_MODIFIES_FILE    == "FIX_MODIFIES_FILE"
