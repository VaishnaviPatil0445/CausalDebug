"""
scoring/sim.py
==============
Semantic similarity score — cosine similarity between query embedding
and a root-cause node embedding.

Returns 0.0 if either embedding is missing.
"""

from __future__ import annotations
from typing import Optional

import numpy as np


def cosine(a: np.ndarray, b: np.ndarray) -> float:
    """Cosine similarity in [0, 1] (clipped from [-1, 1])."""
    denom = np.linalg.norm(a) * np.linalg.norm(b)
    if denom == 0:
        return 0.0
    raw = float(np.dot(a, b) / denom)
    return max(0.0, min(1.0, (raw + 1.0) / 2.0))   # map [-1,1] → [0,1]


def score(
    query_embedding: Optional[np.ndarray],
    rc_embedding_blob: Optional[bytes],
) -> float:
    """
    Compute semantic similarity between query and a stored root-cause embedding.

    Args:
        query_embedding:   float32 numpy array from Embedder.encode(query_text)
        rc_embedding_blob: raw bytes from the root_causes table (may be None)
    """
    if query_embedding is None or rc_embedding_blob is None:
        return 0.0
    rc_emb = np.frombuffer(rc_embedding_blob, dtype=np.float32)
    return cosine(query_embedding, rc_emb)
