"""
scoring/rank.py
===============
Aggregates individual scores into a final ranking of root causes and fixes.

Final score = w_struct * S_struct
            + w_hist   * S_hist
            + w_rec    * S_recency
            + w_cooc   * S_cooccur
            + w_sim    * S_sim

Weights are read from config.py (default: equal 0.2 each).
Returns a sorted list of RankResult objects.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Optional

import numpy as np

from causaldebug.graph.store import GraphStore
from causaldebug import config
from causaldebug.scoring import struct, hist, recency, cooccur, sim


@dataclass
class RankResult:
    rc_id:          str
    label:          str
    final_score:    float
    score_struct:   float
    score_hist:     float
    score_recency:  float
    score_cooccur:  float
    score_sim:      float
    fixes:          list[dict] = field(default_factory=list)


def score(
    rc_id: str,
    error_sig: str,
    store: GraphStore,
    weights: dict[str, float] | None = None,
    query_emb: Optional[np.ndarray] = None,
    rc_embedding_blob: Optional[bytes] = None,
    ablation_mode: str | None = None,
) -> tuple[float, dict[str, float]]:
    """
    Compute combined multi-factor score:
        score = α·struct + β·hist + γ·recency + δ·cooccur + ε·sim

    Returns:
        (final_score, breakdown_dict)
    """
    if weights is None:
        weights = config.get_weights(ablation_mode)

    s_struct = struct.score(rc_id, store)
    s_hist = hist.score(rc_id, store, error_sig)
    s_rec = recency.score(rc_id, store)
    s_cooc = cooccur.score(rc_id, error_sig, store)
    s_sim = sim.score(query_emb, rc_embedding_blob)

    final = (
        weights["struct"] * s_struct +
        weights["hist"]   * s_hist +
        weights["rec"]    * s_rec +
        weights["cooc"]   * s_cooc +
        weights["sim"]    * s_sim
    )

    breakdown = {
        "struct": s_struct,
        "hist": s_hist,
        "rec": s_rec,
        "cooc": s_cooc,
        "sim": s_sim,
    }
    return final, breakdown


def rank(
    query_text:   str,
    error_sig:    str,
    store:        GraphStore,
    query_emb:    Optional[np.ndarray] = None,
    top_k:        int = 5,
    ablation_mode: Optional[str] = None,
    weights:      Optional[dict[str, float]] = None,
) -> list[RankResult]:
    """
    Rank all root causes in the graph for a given query.

    Args:
        query_text:    Raw error text from the new failure.
        error_sig:     Normalised error signature (used for co-occurrence lookup).
        store:         GraphStore instance.
        query_emb:     Pre-computed embedding; computed on-demand if None.
        top_k:         Number of results to return.
        ablation_mode: Optional 'full' or 'structural_only' override.
        weights:       Optional dictionary of scoring weights.
    """
    w = weights if weights is not None else config.get_weights(ablation_mode)

    # Lazy embed query
    if query_emb is None:
        try:
            from causaldebug.graph.update import _Embedder
            query_emb = _Embedder.get().encode(query_text)
        except Exception:
            query_emb = None

    rows = store.get_all_root_causes()
    results: list[RankResult] = []

    for row in rows:
        rc_id = row["rc_id"]
        final, b = score(
            rc_id=rc_id,
            error_sig=error_sig,
            store=store,
            weights=w,
            query_emb=query_emb,
            rc_embedding_blob=row["embedding"],
            ablation_mode=ablation_mode,
        )

        # Fetch linked fixes
        fix_rows = store.get_fixes_for_root_cause(rc_id)
        fixes = [{"fix_id": f["fix_id"], "diff_text": f["diff_text"][:200]}
                 for f in fix_rows]

        results.append(RankResult(
            rc_id=rc_id, label=row["label"], final_score=final,
            score_struct=b["struct"], score_hist=b["hist"],
            score_recency=b["rec"], score_cooccur=b["cooc"], score_sim=b["sim"],
            fixes=fixes,
        ))

    results.sort(key=lambda r: r.final_score, reverse=True)
    return results[:top_k]
