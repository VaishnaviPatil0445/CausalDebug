"""
tests/test_ablation_handlabelled.py
====================================
Hand-labelled synthetic graph test comparing Full CausalDebug formula vs. Structural-Only mode.

Acceptance Criterion:
On a hand-labelled synthetic graph, the full formula (α·struct + β·hist + γ·recency + δ·cooccur + ε·sim)
must rank the true root cause ('rc_target') highest, whereas 'structural_only' ranks a generic high-degree hub highest.
"""

from __future__ import annotations

from datetime import datetime, timezone
import numpy as np
import pytest

from causaldebug.graph.store import GraphStore
from causaldebug.scoring import rank
from causaldebug.scoring.sim import score as sim_score


def test_hand_labelled_ablation_comparison(tmp_path):
    """
    Construct a hand-labelled synthetic graph with two candidates:
      - 'rc_hub': Generic central node with many structural edges (high struct score), but no cooccurrence/fixes.
      - 'rc_target': True root cause with low structural degree, but high co-occurrence, recent fix, and embedding match.

    Asserts:
      1. Under 'full' formula, 'rc_target' ranks #1 (beats 'rc_hub').
      2. Under 'structural_only' formula, 'rc_hub' ranks #1.
    """
    db_file = tmp_path / "synthetic_ablation.db"
    store = GraphStore(db_file)

    try:
        # Create synthetic embeddings (384-dim normalized float32)
        rng = np.random.default_rng(42)
        query_emb = rng.standard_normal(384, dtype=np.float32)
        query_emb /= np.linalg.norm(query_emb)

        target_emb = query_emb.copy()  # High similarity (1.0)
        hub_emb = rng.standard_normal(384, dtype=np.float32)
        hub_emb /= np.linalg.norm(hub_emb)  # Low similarity (~0.0)

        # 1. Upsert Root Causes
        store.upsert_node("RootCause", {
            "rc_id": "rc_hub",
            "description": "Generic System Hub Component",
            "label": "Generic System Hub Component",
            "embedding": hub_emb.tobytes(),
            "session_id": "synthetic"
        })

        store.upsert_node("RootCause", {
            "rc_id": "rc_target",
            "description": "Unchecked Null Pointer in Pipeline",
            "label": "Unchecked Null Pointer in Pipeline",
            "embedding": target_emb.tobytes(),
            "session_id": "synthetic"
        })

        # 2. Add structural edges for 'rc_hub' (giving it high degree centrality)
        for i in range(10):
            store.upsert_node("File", {
                "path": f"dummy_{i}.py",
                "session_id": "synthetic"
            })
            store.upsert_edge("rc_hub", f"dummy_{i}.py", "ROOT_CAUSE_LOCATED_IN")

        # 3. Add co-occurrence and fix data for 'rc_target'
        target_error_sig = "AttributeError: 'NoneType' object has no attribute 'get'"
        store.increment_cooccurrence("rc_target", target_error_sig)
        store.increment_cooccurrence("rc_target", target_error_sig)

        # Add recent error linked to rc_target
        store.upsert_node("Error", {
            "error_id": "err_target_1",
            "signature": target_error_sig,
            "timestamp": datetime.now(timezone.utc).isoformat(),
            "session_id": "synthetic"
        })
        store.upsert_edge("err_target_1", "rc_target", "ERROR_HAS_ROOT_CAUSE")

        # Add fix linked to rc_target
        store.upsert_node("Fix", {
            "fix_id": "fix_target_1",
            "diff_text": "Add explicit null check before calling .get()",
            "session_id": "synthetic"
        })
        store.upsert_edge("fix_target_1", "rc_target", "FIX_RESOLVES")

        # -------------------------------------------------------------------
        # EXECUTE RANKING
        # -------------------------------------------------------------------

        # 1. Structural Only Ranking
        struct_results = rank.rank(
            query_text="NoneType object has no attribute get",
            error_sig=target_error_sig,
            store=store,
            query_emb=query_emb,
            ablation_mode="structural_only"
        )

        # 2. Full Formula Ranking
        full_results = rank.rank(
            query_text="NoneType object has no attribute get",
            error_sig=target_error_sig,
            store=store,
            query_emb=query_emb,
            ablation_mode="full"
        )

        # Print detailed outputs for comparison as requested
        print("\n" + "=" * 80)
        print("📊 CANDIDATE SCORE COMPARISON: FULL FORMULA vs STRUCTURAL-ONLY")
        print("=" * 80)
        print(f"{'Candidate ID':<15} | {'Full Score':<10} | {'Struct Score':<12} | {'Breakdown (Struct, Hist, Rec, Cooc, Sim)'}")
        print("-" * 80)

        for r_full in full_results:
            r_struct = next(r for r in struct_results if r.rc_id == r_full.rc_id)
            breakdown_str = f"({r_full.score_struct:.2f}, {r_full.score_hist:.2f}, {r_full.score_recency:.2f}, {r_full.score_cooccur:.2f}, {r_full.score_sim:.2f})"
            print(f"{r_full.rc_id:<15} | {r_full.final_score:<10.4f} | {r_struct.final_score:<12.4f} | {breakdown_str}")

        print("=" * 80)
        print(f"🏆 Structural-Only Mode Top Candidate : #{struct_results[0].rc_id} (Score: {struct_results[0].final_score:.4f})")
        print(f"🏆 Full CausalDebug Formula Top Candidate : #{full_results[0].rc_id} (Score: {full_results[0].final_score:.4f})")
        print("=" * 80)

        # ASSERTIONS
        # Structural-only ranks rc_hub first (due to high structural degree)
        assert struct_results[0].rc_id == "rc_hub", \
            f"Expected 'rc_hub' to rank highest in structural_only, but got '{struct_results[0].rc_id}'"

        # Full formula ranks rc_target first (because combined signals outweigh struct degree)
        assert full_results[0].rc_id == "rc_target", \
            f"Expected 'rc_target' to rank highest in full formula, but got '{full_results[0].rc_id}'"

        # Verification check: full formula score for rc_target > rc_hub
        target_full = next(r for r in full_results if r.rc_id == "rc_target")
        hub_full = next(r for r in full_results if r.rc_id == "rc_hub")
        assert target_full.final_score > hub_full.final_score, \
            "Acceptance check failed: Full formula did not beat structural_only on synthetic graph!"

    finally:
        store.close()
