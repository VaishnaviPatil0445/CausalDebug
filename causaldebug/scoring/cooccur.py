"""
scoring/cooccur.py
==================
Co-occurrence score — how strongly a root-cause co-occurs with a query error signature.

Score = count(rc_id, error_sig) / max_count_for_rc_id
"""

from __future__ import annotations
from causaldebug.graph.store import GraphStore


def score(rc_id: str, error_sig: str, store: GraphStore) -> float:
    """Return co-occurrence score between a root-cause and an error signature."""
    count = store.get_cooccurrence(rc_id, error_sig)
    if count == 0:
        return 0.0

    max_count = store._con.execute(
        "SELECT MAX(count) FROM cooccurrence WHERE rc_id=?", (rc_id,)
    ).fetchone()[0] or 1

    return count / max_count
