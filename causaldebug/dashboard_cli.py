"""
causaldebug/dashboard_cli.py
============================
CLI launcher for the CausalDebug Standalone Web Dashboard.

Entry point for:
    causaldebug-dashboard
    causal-debug-dashboard

Usage:
    causaldebug-dashboard [--host 127.0.0.1] [--port 8080] [--no-browser] [--reload]
"""

from __future__ import annotations

import argparse
import sys
import os
import time
import webbrowser
import threading
from pathlib import Path

# Force UTF-8 stdout setup for Windows
os.environ["PYTHONUTF8"] = "1"
os.environ["PYTHONIOENCODING"] = "utf-8"

# Add repository root / package parent to sys.path
repo_root = Path(__file__).resolve().parent.parent
if str(repo_root) not in sys.path:
    sys.path.insert(0, str(repo_root))


def main():
    parser = argparse.ArgumentParser(description="CausalDebug Standalone Interactive Web Dashboard Launcher")
    parser.add_argument("--host", type=str, default="127.0.0.1", help="Server host IP (default: 127.0.0.1)")
    parser.add_argument("--port", type=int, default=8080, help="Server port (default: 8080)")
    parser.add_argument("--reload", action="store_true", help="Enable hot reload mode")
    parser.add_argument("--no-browser", action="store_true", help="Do not automatically open web browser")
    args = parser.parse_args()

    url = f"http://{args.host}:{args.port}"

    print("=" * 70)
    print("🧠 CAUSALDEBUG INTERACTIVE WEB DASHBOARD")
    print(f"   URL:            {url}")
    print("   Knowledge Graph | 5-Factor Scoring | IEEE Analytics | Session Eval")
    print("=" * 70)

    if not args.no_browser:
        def open_browser():
            time.sleep(1.2)
            try:
                webbrowser.open(url)
            except Exception:
                pass

        threading.Thread(target=open_browser, daemon=True).start()

    # Import server module
    try:
        from dashboard.server import app
        module_str = "dashboard.server:app"
    except ImportError:
        try:
            from causaldebug.dashboard.server import app
            module_str = "causaldebug.dashboard.server:app"
        except ImportError:
            raise RuntimeError("Could not locate CausalDebug dashboard server module.")

    import uvicorn
    if args.reload:
        uvicorn.run(module_str, host=args.host, port=args.port, reload=True)
    else:
        uvicorn.run(app, host=args.host, port=args.port)


if __name__ == "__main__":
    main()
