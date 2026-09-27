"""
scoring/struct.py
=================
Structural graph score — how deeply connected a root-cause node is.

Score = (in-degree + out-degree) / max_degree_in_graph
Normalised to [0, 1].
"""

from __future__ import annotations
from causaldebug.graph.store import GraphStore


def shortest_path_distance(src_id: str, dst_id: str, store: GraphStore) -> int | None:
    """Find shortest path distance between src_id and dst_id considering all edge relations."""
    if src_id == dst_id:
        return 0

    from collections import deque
    visited = {src_id}
    queue = deque([(src_id, 0)])

    while queue:
        curr, dist = queue.popleft()
        # Find all outgoing and incoming neighbors
        rows = store._con.execute(
            """SELECT dst_id FROM edges WHERE src_id=?
               UNION
               SELECT src_id FROM edges WHERE dst_id=?""",
            (curr, curr)
        ).fetchall()

        for (nxt,) in rows:
            if nxt == dst_id:
                return dist + 1
            if nxt not in visited:
                visited.add(nxt)
                queue.append((nxt, dist + 1))

    return None


def score(rc_id: str, store: GraphStore, target_id: str | None = None) -> float:
    """
    Return structural score for a root-cause or file node.
    
    If target_id is provided, returns normalized score based on shortest-path distance
    over graph edges: score = 1 / (1 + distance). Returns 0.0 if unreachable.
    If target_id is None, returns node degree centrality normalized to [0, 1].
    """
    if target_id is not None:
        dist = shortest_path_distance(rc_id, target_id, store)
        if dist is None:
            return 0.0
        return 1.0 / (1.0 + dist)

    # Fallback to degree centrality
    in_deg = store._con.execute(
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
