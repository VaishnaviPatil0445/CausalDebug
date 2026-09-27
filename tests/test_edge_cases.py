"""
tests/test_edge_cases.py
========================
Comprehensive edge-case unit tests for causaldebug components.
Prints explicit debug information on terminal to explain what it is doing,
what it does, and how it does in terms of code execution.
"""

from __future__ import annotations
import math
import numpy as np
import pytest
from pathlib import Path

from causaldebug.scoring import sim, recency, cooccur, hist, struct, rank
from causaldebug.graph.store import GraphStore
from causaldebug.graph.schema import RootCauseNode, ErrorNode, Edge, EDGE_ERROR_HAS_ROOT_CAUSE


def print_step(title: str, doing: str, does: str, how: str):
    """Helper utility to format terminal output as requested by the user."""
    print(f"\n==================================================")
    print(f"[TEST RUN]: {title}")
    print(f"  - WHAT IT IS DOING: {doing}")
    print(f"  - WHAT IT DOES    : {does}")
    print(f"  - HOW IT DOES     : {how}")
    print(f"==================================================")


class TestSimilarityScoringEdgeCases:

    def test_zero_vector_similarity(self):
        print_step(
            "Cosine Similarity with Zero Vector",
            "Testing similarity between a zero-vector and a non-zero vector.",
            "Handles divide-by-zero norm safely and returns 0.0 similarity.",
            "Calls sim.cosine(np.zeros(3), np.array([1.0, 2.0, 3.0])) and checks result == 0.0"
        )
        vec_zero = np.zeros(3, dtype=np.float32)
        vec_norm = np.array([1.0, 2.0, 3.0], dtype=np.float32)
        result = sim.cosine(vec_zero, vec_norm)
        assert result == 0.0
        print(f"Result for zero vector cosine similarity: {result}")

    def test_orthogonal_vectors_similarity(self):
        print_step(
            "Orthogonal Vectors Mapping",
            "Testing similarity between perpendicular/orthogonal vectors.",
            "Maps dot product 0 to similarity score 0.5 in [0, 1] range.",
            "Calls sim.cosine(np.array([1, 0]), np.array([0, 1]))"
        )
        vec_a = np.array([1.0, 0.0], dtype=np.float32)
        vec_b = np.array([0.0, 1.0], dtype=np.float32)
        result = sim.cosine(vec_a, vec_b)
        assert pytest.approx(result, 0.001) == 0.5
        print(f"Result for orthogonal vectors: {result}")

    def test_opposite_vectors_clipping(self):
        print_step(
            "Opposite Vectors Similarity",
            "Testing similarity between perfectly opposite vectors [-1, 0] vs [1, 0].",
            "Maps dot product -1.0 to minimum similarity bound 0.0.",
            "Calls sim.cosine(np.array([-1, 0]), np.array([1, 0]))"
        )
        vec_a = np.array([-1.0, 0.0], dtype=np.float32)
        vec_b = np.array([1.0, 0.0], dtype=np.float32)
        result = sim.cosine(vec_a, vec_b)
        assert result == 0.0
        print(f"Result for opposite vectors: {result}")

    def test_none_embedding_blobs(self):
        print_step(
            "Null/None Embedding Input",
            "Testing sim.score function when query_embedding or root cause blob is None.",
            "Gracefully guards against None inputs and returns 0.0.",
            "Calls sim.score(None, b'raw_bytes') and sim.score(np.array([1.0]), None)"
        )
        assert sim.score(None, b"\x00" * 8) == 0.0
        assert sim.score(np.array([1.0, 2.0], dtype=np.float32), None) == 0.0
        print("Successfully handled None inputs with 0.0 return value.")


class TestRecencyScoringEdgeCases:

    def test_missing_root_cause_recency(self, tmp_path):
        print_step(
            "Non-existent Root Cause Recency",
            "Calculating recency score for non-existent root-cause ID in database.",
            "Returns 0.0 score when no error timestamp linked to rc_id exists.",
            "Calls recency.score('rc_unknown', store) with empty store."
        )
        store = GraphStore(tmp_path / "rec_test.db")
        try:
            score = recency.score("rc_non_existent", store)
            assert score == 0.0
            print(f"Recency score for missing root cause: {score}")
        finally:
            store.close()

    def test_invalid_timestamp_recency(self, tmp_path):
        print_step(
            "Corrupt Timestamp Parsing",
            "Testing recency score when timestamp string in DB is malformed.",
            "Catches datetime parsing exception gracefully and returns 0.0.",
            "Inserts error with invalid timestamp 'invalid-date-string' and queries recency.score"
        )
        store = GraphStore(tmp_path / "corrupt_ts.db")
        try:
            rc = RootCauseNode(rc_id="rc_bad_ts", label="Bad TS", description="Test")
            err = ErrorNode(error_id="err_bad_ts", signature="TypeError", error_text="Err", timestamp="invalid-date-string")
            store.upsert_node("RootCause", rc)
            store.upsert_node("Error", err)
            store.upsert_edge("err_bad_ts", "rc_bad_ts", EDGE_ERROR_HAS_ROOT_CAUSE)

            score = recency.score("rc_bad_ts", store)
            assert score == 0.0
            print(f"Recency score for corrupt timestamp: {score}")
        finally:
            store.close()


class TestCooccurrenceScoringEdgeCases:

    def test_zero_cooccurrence(self, tmp_path):
        print_step(
            "Zero Co-occurrence Score",
            "Testing cooccurrence score when rc_id and error_sig have no co-occurrence entries.",
            "Returns 0.0 immediately when get_cooccurrence count is zero.",
            "Calls cooccur.score('rc_test', 'TypeError: missing', store)"
        )
        store = GraphStore(tmp_path / "cooc_test.db")
        try:
            score = cooccur.score("rc_test", "TypeError: missing", store)
            assert score == 0.0
            print(f"Co-occurrence score for missing pair: {score}")
        finally:
            store.close()

    def test_cooccurrence_max_normalization(self, tmp_path):
        print_step(
            "Co-occurrence Max Normalization",
            "Testing cooccurrence score calculation normalized against max count.",
            "Divides current pair count by maximum count across all signatures for that rc_id.",
            "Increments cooccurrence for pair A twice and pair B once, verifying score == 0.5"
        )
        store = GraphStore(tmp_path / "cooc_max.db")
        try:
            store.increment_cooccurrence("rc_1", "sig_a")
            store.increment_cooccurrence("rc_1", "sig_a")
            store.increment_cooccurrence("rc_1", "sig_b")

            score_b = cooccur.score("rc_1", "sig_b", store)
            assert pytest.approx(score_b, 0.001) == 0.5
            print(f"Normalized co-occurrence score for sig_b: {score_b}")
        finally:
            store.close()


class TestRankingEdgeCases:

    def test_rank_empty_store(self, tmp_path):
        print_step(
            "Ranking Empty Database",
            "Ranking root causes when database store is completely empty.",
            "Returns an empty list [] without raising errors.",
            "Calls rank.rank('query text', 'error signature', store)"
        )
        store = GraphStore(tmp_path / "rank_empty.db")
        try:
            res = rank.rank("ValueError: crash", "ValueError", store)
            assert res == []
            print(f"Rank results count for empty store: {len(res)}")
        finally:
            store.close()

    def test_rank_special_characters(self, tmp_path):
        print_step(
            "Ranking with Special SQL Characters",
            "Testing ranking query with quotes, SQL keywords, and unusual characters.",
            "Safely handles parameters without SQL syntax errors.",
            "Calls store and ranking with query parameters containing quotes and symbols."
        )
        store = GraphStore(tmp_path / "rank_special.db")
        try:
            rc = RootCauseNode(rc_id="rc_'quote'", label="Special ' -- char", description="Test ' quote")
            store.upsert_node("RootCause", rc)
            res = rank.rank("SELECT * FROM 'DROP TABLE'", "sig_'quote'", store)
            assert len(res) == 1
            assert res[0].rc_id == "rc_'quote'"
            print(f"Successfully ranked special character node: {res[0].rc_id}")
        finally:
            store.close()


class TestGraphStoreEdgeCases:

    def test_store_lifecycle_close(self, tmp_path):
        print_step(
            "GraphStore Connection Lifecycle",
            "Testing GraphStore explicit close and resource cleanup.",
            "Ensures database connection closes cleanly.",
            "Instantiates GraphStore, executes query, and calls store.close()"
        )
        db_file = tmp_path / "close_test.db"
        store = GraphStore(db_file)
        store.upsert_node("RootCause", RootCauseNode(rc_id="rc_ctx", label="Close Test", description="Summary"))
        store.close()
        print("GraphStore database connection closed cleanly.")
