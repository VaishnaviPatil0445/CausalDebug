"""
tests/test_rank.py
==================
Acceptance check AC-0: rank() returns correct structure, handles empty graph.
Passes pre-computed dummy embeddings to stay 100% offline and fast.
"""

import numpy as np
import pytest
from causaldebug.graph.store import GraphStore
from causaldebug.graph.schema import (
    RootCauseNode, FixNode, Edge, EDGE_ROOT_CAUSE_HAS_FIX,
)
from causaldebug.scoring.rank import rank

DUMMY_EMB = np.zeros(384, dtype=np.float32)


@pytest.fixture
def store(tmp_path):
    s = GraphStore(tmp_path / "rank_test.db")
    # Populate a small graph
    s.upsert_root_cause(RootCauseNode(rc_id="rc1", label="NameError in utils.py", session_id="s1"))
    s.upsert_root_cause(RootCauseNode(rc_id="rc2", label="ImportError in main.py", session_id="s1"))
    s.upsert_fix(FixNode(fix_id="f1", diff_text="+ import os", session_id="s1",
                         timestamp="2025-01-01T00:00:00Z"))
    s.add_edge(Edge(src_id="rc1", src_type="root_causes",
                    dst_id="f1", dst_type="fixes",
                    relation=EDGE_ROOT_CAUSE_HAS_FIX))
    s.increment_cooccurrence("rc1", "NameError")
    s.increment_cooccurrence("rc1", "NameError")
    yield s
    s.close()


def test_rank_returns_list(store):
    results = rank("NameError: name 'x' is not defined", "NameError", store, query_emb=DUMMY_EMB, top_k=5)
    assert isinstance(results, list)
    assert len(results) <= 2


def test_rank_sorted_descending(store):
    results = rank("NameError: name 'x' is not defined", "NameError", store, query_emb=DUMMY_EMB, top_k=5)
    scores = [r.final_score for r in results]
    assert scores == sorted(scores, reverse=True)


def test_rank_top_k(store):
    results = rank("NameError", "NameError", store, query_emb=DUMMY_EMB, top_k=1)
    assert len(results) == 1


def test_rank_empty_graph(tmp_path):
    s = GraphStore(tmp_path / "empty.db")
    results = rank("anything", "sig", s, query_emb=DUMMY_EMB, top_k=5)
    assert results == []
    s.close()


def test_rank_result_has_fixes(store):
    results = rank("NameError: name 'x' is not defined", "NameError", store, query_emb=DUMMY_EMB, top_k=5)
    rc1_result = next((r for r in results if r.rc_id == "rc1"), None)
    assert rc1_result is not None
    assert len(rc1_result.fixes) == 1
