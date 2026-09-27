"""
scoring/struct.py
=================
Structural graph score — how deeply connected a root-cause node is.

Score = (in-degree + out-degree) / max_degree_in_graph
Normalised to [0, 1].
"""

from __future__ import annotations
from causaldebug.graph.store import GraphStore


def score(rc_id: str, store: GraphStore) -> float:
    """Return structural centrality score for a root-cause node."""
    # Count edges where this rc is src or dst
    in_deg  = store._con.execute(
        "SELECT COUNT(*) FROM edges WHERE dst_id=?", (rc_id,)
    ).fetchone()[0]
    out_deg = store._con.execute(
        "SELECT COUNT(*) FROM edges WHERE src_id=?", (rc_id,)
    ).fetchone()[0]
    total = in_deg + out_deg
    if total == 0:
        return 0.0
    max_deg = store._con.execute(
        """SELECT MAX(cnt) FROM (
             SELECT src_id AS nid, COUNT(*) AS cnt FROM edges GROUP BY src_id
             UNION
             SELECT dst_id AS nid, COUNT(*) AS cnt FROM edges GROUP BY dst_id
           )"""
    ).fetchone()[0] or 1
    return min(total / max_deg, 1.0)
