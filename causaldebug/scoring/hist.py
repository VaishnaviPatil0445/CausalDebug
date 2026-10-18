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


def score(rc_id: str, store: GraphStore, error_sig: str | None = None) -> float:
    """Return historical frequency / FIXED_BY score for a root-cause node."""
    # Check FIX_RESOLVES / ROOT_CAUSE_HAS_FIX relations first
    fix_count = store._con.execute(
        """SELECT COUNT(*) FROM edges
           WHERE (src_id=? OR dst_id=?) AND relation IN ('FIX_RESOLVES', 'ROOT_CAUSE_HAS_FIX', 'FIXED_BY')""",
        (rc_id, rc_id)
    ).fetchone()[0]

    cooc_count = store._con.execute(
        "SELECT COALESCE(SUM(count), 0) FROM cooccurrence WHERE rc_id=?",
        (rc_id,)
    ).fetchone()[0]

    count = fix_count * 2 + cooc_count
    if count == 0:
        return 0.0

    max_count = store._con.execute(
        "SELECT COALESCE(MAX(total), 1) FROM "
        "(SELECT rc_id, SUM(count) AS total FROM cooccurrence GROUP BY rc_id)"
    ).fetchone()[0] or 1
    max_count = max(max_count, 1)
    raw_score = math.log1p(count) / math.log1p(max(count, max_count) + 2)
    return min(1.0, max(0.0, raw_score))
