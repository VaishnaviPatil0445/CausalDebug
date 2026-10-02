"""
config.py
=========
Central configuration for CausalDebug.

All user data, database, events, and credentials are now globally rooted in the user's
home directory:
    Windows: C:\\Users\\<Username>\\.causaldebug
    Linux/macOS: ~/.causaldebug

This enables CausalDebug to run anywhere via PyPI ('pip install causaldebug')
with persistent global storage across all workspaces.

All values can be overridden via environment variables prefixed with CAUSALDEBUG_.
Example: CAUSALDEBUG_DB_PATH=/custom/path/causaldebug.db
"""

from __future__ import annotations

import getpass
import json
import os
import shutil
from pathlib import Path
from typing import Any, Dict

# ---------------------------------------------------------------------------
# Global User Root Directory (~/.causaldebug or C:\Users\<Username>\.causaldebug)
# ---------------------------------------------------------------------------

USER_DIR = Path(os.environ.get("CAUSALDEBUG_HOME", str(Path.home() / ".causaldebug")))
USER_DIR.mkdir(parents=True, exist_ok=True)

# Primary Persistent Files
CONFIG_FILE = Path(os.environ.get("CAUSALDEBUG_CONFIG_FILE", str(USER_DIR / "causaldebug.json")))
DB_PATH     = Path(os.environ.get("CAUSALDEBUG_DB_PATH", str(USER_DIR / "causaldebug.db")))
EVENT_LOG   = Path(os.environ.get("CAUSALDEBUG_EVENT_LOG", str(USER_DIR / "events.jsonl")))
DATA_DIR    = USER_DIR

_REPO_ROOT = Path(__file__).resolve().parent.parent
RESULTS_DIR = Path(os.environ.get("CAUSALDEBUG_RESULTS_DIR", str(_REPO_ROOT / "experiments" / "results")))

# ---------------------------------------------------------------------------
# User Credentials & Settings Management
# ---------------------------------------------------------------------------

DEFAULT_CONFIG: Dict[str, Any] = {
    "version": "1.0.0",
    "user": getpass.getuser() if hasattr(getpass, "getuser") else "user",
    "api_key": "",
    "anthropic_api_key": "",
    "openai_api_key": "",
    "default_agent": "OpenCode",
    "ablation_mode": "full",
    "db_path": str(DB_PATH),
    "event_log": str(EVENT_LOG),
    "weights": {
        "w_struct": 0.2,
        "w_hist": 0.2,
        "w_recency": 0.2,
        "w_cooccur": 0.2,
        "w_sim": 0.2,
    },
    "recency_lambda": 0.1,
    "top_k": 5,
    "log_level": "INFO",
}


def load_user_config(config_path: Path | None = None) -> Dict[str, Any]:
    """Loads configuration and user credentials from ~/.causaldebug/causaldebug.json or custom path."""
    target = config_path or CONFIG_FILE
    if not target.exists():
        save_user_config(DEFAULT_CONFIG, target)
        return DEFAULT_CONFIG.copy()
    try:
        data = json.loads(target.read_text(encoding="utf-8"))
        merged = DEFAULT_CONFIG.copy()
        merged.update(data)
        return merged
    except Exception:
        return DEFAULT_CONFIG.copy()


def save_user_config(cfg: Dict[str, Any], config_path: Path | None = None) -> None:
    """Saves configuration and user credentials to ~/.causaldebug/causaldebug.json or custom path."""
    target = config_path or CONFIG_FILE
    try:
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(json.dumps(cfg, indent=2), encoding="utf-8")
    except Exception:
        pass


def _bootstrap_root_storage(target_dir: Path | None = None) -> bool:
    """
    Checks if root ~/.causaldebug directory exists:
    - If it already exists: DOES NOT touch, alter, or overwrite anything!
    - If it does NOT exist (first run): creates the directory, seeds causaldebug.db,
      creates causaldebug.json, and initializes events.jsonl.
    Returns True if a fresh setup occurred, False if existing folder was preserved.
    """
    root = target_dir or USER_DIR
    if root.exists():
        return False

    cfg_file = root / "causaldebug.json"
    db_file  = root / "causaldebug.db"
    evt_file = root / "events.jsonl"

    import sys
    sys.stderr.write(f"\n[CausalDebug] First-time setup detected. Initializing root directory at {root}...\n")
    try:
        root.mkdir(parents=True, exist_ok=True)
    except Exception:
        pass

    # 1. Initialize causaldebug.json with default configuration & credentials
    if not cfg_file.exists():
        save_user_config(DEFAULT_CONFIG, cfg_file)

    # 2. Seed initial causaldebug.db if a template or repo DB is available
    if not db_file.exists():
        local_candidates = [
            _REPO_ROOT / "data" / "causaldebug.db",
            _REPO_ROOT / "data" / "real_causaldebug_bench.db",
        ]
        seeded = False
        for cand in local_candidates:
            if cand.exists():
                try:
                    shutil.copy2(cand, db_file)
                    seeded = True
                    break
                except Exception:
                    pass
        if not seeded:
            # Clean SQLite schema creation for fresh PyPI install
            try:
                from causaldebug.graph.store import GraphStore
                st = GraphStore(db_file)
                st.close()
            except Exception:
                pass

    # 3. Initialize events.jsonl
    if not evt_file.exists():
        local_events = _REPO_ROOT / "data" / "events.jsonl"
        if local_events.exists():
            try:
                shutil.copy2(local_events, evt_file)
            except Exception:
                pass
        else:
            try:
                evt_file.touch(exist_ok=True)
            except Exception:
                pass

    sys.stderr.write(f"[CausalDebug] [SUCCESS] Initialized {root} with causaldebug.db and causaldebug.json\n\n")
    sys.stderr.flush()
    return True


# Auto-bootstrap on module import (only runs first time if directory doesn't exist)
_IS_FIRST_SETUP = _bootstrap_root_storage()
_USER_CFG = load_user_config()

# ---------------------------------------------------------------------------
# Embedding model
# ---------------------------------------------------------------------------

EMBEDDING_MODEL = os.environ.get("CAUSALDEBUG_EMBEDDING_MODEL", "all-MiniLM-L6-v2")

# ---------------------------------------------------------------------------
# Scoring weights (must sum to 1.0)
# ---------------------------------------------------------------------------

ABLATION_MODE = os.environ.get("CAUSALDEBUG_ABLATION_MODE", _USER_CFG.get("ablation_mode", "full"))

_weights_cfg = _USER_CFG.get("weights", {})
W_STRUCT  = float(os.environ.get("CAUSALDEBUG_W_STRUCT",  str(_weights_cfg.get("w_struct", 0.2))))
W_HIST    = float(os.environ.get("CAUSALDEBUG_W_HIST",    str(_weights_cfg.get("w_hist", 0.2))))
W_RECENCY = float(os.environ.get("CAUSALDEBUG_W_RECENCY", str(_weights_cfg.get("w_recency", 0.2))))
W_COOCCUR = float(os.environ.get("CAUSALDEBUG_W_COOCCUR", str(_weights_cfg.get("w_cooccur", 0.2))))
W_SIM     = float(os.environ.get("CAUSALDEBUG_W_SIM",     str(_weights_cfg.get("w_sim", 0.2))))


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

RECENCY_LAMBDA = float(os.environ.get("CAUSALDEBUG_RECENCY_LAMBDA", str(_USER_CFG.get("recency_lambda", 0.1))))

# ---------------------------------------------------------------------------
# Ranking & Defaults
# ---------------------------------------------------------------------------

TOP_K = int(os.environ.get("CAUSALDEBUG_TOP_K", str(_USER_CFG.get("top_k", 5))))
LOG_LEVEL = os.environ.get("CAUSALDEBUG_LOG_LEVEL", str(_USER_CFG.get("log_level", "INFO")))
DEFAULT_AGENT = _USER_CFG.get("default_agent", "OpenCode")
