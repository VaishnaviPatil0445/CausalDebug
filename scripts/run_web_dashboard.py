"""
scripts/run_web_dashboard.py
============================
CLI launcher for the CausalDebug Standalone Web Dashboard (Approach A).
Runs the FastAPI + Uvicorn server hosting the interactive HTML5/CSS/JS frontend.

Usage:
    python scripts/run_web_dashboard.py
    python scripts/run_web_dashboard.py --port 8080 --reload
"""

import sys
import os
from pathlib import Path

# UTF-8 stdout setup for Windows
os.environ["PYTHONUTF8"] = "1"
os.environ["PYTHONIOENCODING"] = "utf-8"

repo_root = Path(__file__).parent.parent
if str(repo_root) not in sys.path:
    sys.path.insert(0, str(repo_root))

from dashboard.server import main

if __name__ == "__main__":
    main()
