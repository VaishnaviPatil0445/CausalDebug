"""
scoring/recency.py
==================
Recency score — prefer root causes seen more recently.

Score = exp(-λ * age_in_days)   where λ = config.RECENCY_LAMBDA (default 0.1)
Returns 0 if no timestamp is available.
"""

from __future__ import annotations
import math
from datetime import datetime, timezone
from causaldebug.graph.store import GraphStore
from causaldebug import config


def score(rc_id: str, store: GraphStore) -> float:
    """Return exponential-decay recency score for a root-cause node."""
    # Find the most recent error linked to this root cause
    row = store._con.execute(
        """SELECT e.timestamp FROM errors e
           JOIN edges ed ON ed.src_id = e.error_id
           WHERE ed.dst_id=? AND (ed.relation='CAUSED_BY' OR ed.relation='ERROR_HAS_ROOT_CAUSE')
           ORDER BY e.timestamp DESC LIMIT 1""",
        (rc_id,)
    ).fetchone()

    if row is None:
        return 0.0

    try:
        ts = datetime.fromisoformat(row[0])
        now = datetime.now(timezone.utc)
        if ts.tzinfo is None:
            ts = ts.replace(tzinfo=timezone.utc)
        age_days = (now - ts).total_seconds() / 86400.0
        lam = getattr(config, "RECENCY_LAMBDA", 0.1)
        return math.exp(-lam * age_days)
    except Exception:
        return 0.0
