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


def rank(
    query_text:   str,
    error_sig:    str,
    store:        GraphStore,
    query_emb:    Optional[np.ndarray] = None,
    top_k:        int = 5,
) -> list[RankResult]:
    """
    Rank all root causes in the graph for a given query.

    Args:
        query_text:  Raw error text from the new failure.
        error_sig:   Normalised error signature (used for co-occurrence lookup).
        store:       GraphStore instance.
        query_emb:   Pre-computed embedding; computed on-demand if None.
        top_k:       Number of results to return.
    """
    # Load weights from config (with defaults)
    w = {
        "struct": getattr(config, "W_STRUCT",  0.2),
        "hist":   getattr(config, "W_HIST",    0.2),
        "rec":    getattr(config, "W_RECENCY", 0.2),
        "cooc":   getattr(config, "W_COOCCUR", 0.2),
        "sim":    getattr(config, "W_SIM",     0.2),
    }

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
        s_struct  = struct.score(rc_id, store)
        s_hist    = hist.score(rc_id, store)
        s_rec     = recency.score(rc_id, store)
        s_cooc    = cooccur.score(rc_id, error_sig, store)
        s_sim     = sim.score(query_emb, row["embedding"])

        final = (w["struct"] * s_struct + w["hist"] * s_hist +
                 w["rec"]    * s_rec    + w["cooc"] * s_cooc +
                 w["sim"]    * s_sim)

        # Fetch linked fixes
        fix_rows = store.get_fixes_for_root_cause(rc_id)
        fixes = [{"fix_id": f["fix_id"], "diff_text": f["diff_text"][:200]}
                 for f in fix_rows]

        results.append(RankResult(
            rc_id=rc_id, label=row["label"], final_score=final,
            score_struct=s_struct, score_hist=s_hist,
            score_recency=s_rec, score_cooccur=s_cooc, score_sim=s_sim,
            fixes=fixes,
        ))

    results.sort(key=lambda r: r.final_score, reverse=True)
    return results[:top_k]
