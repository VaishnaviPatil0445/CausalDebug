"""
config.py
=========
Central configuration for CausalDebug.

All values can be overridden via environment variables prefixed with CAUSALDEBUG_.
Example: CAUSALDEBUG_DB_PATH=/tmp/mydb.db
"""

from __future__ import annotations
import os
from pathlib import Path

# ---------------------------------------------------------------------------
# Paths
# ---------------------------------------------------------------------------

_BASE = Path(__file__).parent.parent   # repo root

DB_PATH       = Path(os.environ.get("CAUSALDEBUG_DB_PATH",
                                    str(_BASE / "data" / "causaldebug.db")))

EVENT_LOG     = Path(os.environ.get("CAUSALDEBUG_EVENT_LOG",
                                    str(_BASE / "data" / "events.jsonl")))

DATA_DIR      = Path(os.environ.get("CAUSALDEBUG_DATA_DIR",
                                    str(_BASE / "data")))

RESULTS_DIR   = Path(os.environ.get("CAUSALDEBUG_RESULTS_DIR",
                                    str(_BASE / "experiments" / "results")))

# ---------------------------------------------------------------------------
# Embedding model
# ---------------------------------------------------------------------------

EMBEDDING_MODEL = os.environ.get("CAUSALDEBUG_EMBEDDING_MODEL",
                                 "all-MiniLM-L6-v2")

# ---------------------------------------------------------------------------
# Scoring weights  (must sum to 1.0)
# ---------------------------------------------------------------------------

ABLATION_MODE = os.environ.get("CAUSALDEBUG_ABLATION_MODE", "full")  # "full" | "structural_only"

W_STRUCT  = float(os.environ.get("CAUSALDEBUG_W_STRUCT",  "0.2"))
W_HIST    = float(os.environ.get("CAUSALDEBUG_W_HIST",    "0.2"))
W_RECENCY = float(os.environ.get("CAUSALDEBUG_W_RECENCY", "0.2"))
W_COOCCUR = float(os.environ.get("CAUSALDEBUG_W_COOCCUR", "0.2"))
W_SIM     = float(os.environ.get("CAUSALDEBUG_W_SIM",     "0.2"))


def get_weights(ablation_mode: str | None = None) -> dict[str, float]:
    """Return dictionary of active weights based on ablation_mode ('full' or 'structural_only')."""
    mode = ablation_mode if ablation_mode is not None else ABLATION_MODE
    if mode == "structural_only":
        return {
            "struct": 1.0,
            "hist": 0.0,
            "rec": 0.0,
            "cooc": 0.0,
            "sim": 0.0,
        }
    return {
        "struct": W_STRUCT,
        "hist": W_HIST,
        "rec": W_RECENCY,
        "cooc": W_COOCCUR,
        "sim": W_SIM,
    }

# ---------------------------------------------------------------------------
# Recency decay
# ---------------------------------------------------------------------------

RECENCY_LAMBDA = float(os.environ.get("CAUSALDEBUG_RECENCY_LAMBDA", "0.1"))

# ---------------------------------------------------------------------------
# Ranking
# ---------------------------------------------------------------------------

TOP_K = int(os.environ.get("CAUSALDEBUG_TOP_K", "5"))

# ---------------------------------------------------------------------------
# Logging
# ---------------------------------------------------------------------------

LOG_LEVEL = os.environ.get("CAUSALDEBUG_LOG_LEVEL", "INFO")
