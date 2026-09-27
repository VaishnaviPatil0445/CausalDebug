"""
scoring/hist.py
===============
Historical frequency score — how often a root-cause has appeared.

Score = log(1 + occurrence_count) / log(1 + max_count)
Normalised to [0, 1].
"""

from __future__ import annotations
import math
from causaldebug.graph.store import GraphStore


def score(rc_id: str, store: GraphStore) -> float:
    """Return historical frequency score for a root-cause node."""
    count = store._con.execute(
        "SELECT COALESCE(SUM(count), 0) FROM cooccurrence WHERE rc_id=?",
        (rc_id,)
    ).fetchone()[0]

    max_count = store._con.execute(
        "SELECT COALESCE(MAX(total), 1) FROM "
        "(SELECT rc_id, SUM(count) AS total FROM cooccurrence GROUP BY rc_id)"
    ).fetchone()[0] or 1

    return math.log1p(count) / math.log1p(max_count)
