"""
experiments/demo_graph_autoupdate.py
====================================
Demo script for Phase 3 acceptance check.

Simulates raw_events sequences from 2-3 toy bug scenarios, updates the causal graph,
and prints out the resulting nodes and edges for manual inspection.

Usage:
    .\.venv\Scripts\python.exe experiments/demo_graph_autoupdate.py
"""

from __future__ import annotations

import sys
import json
import sqlite3
import tempfile
from pathlib import Path

# Fix Windows cp1252 console encoding
sys.stdout.reconfigure(encoding="utf-8", errors="replace")

sys.path.insert(0, str(Path(__file__).parent.parent))

from causaldebug.graph.store import GraphStore
from causaldebug.graph.update import GraphUpdater, build_import_dependencies


def run_demo():
    db_path = Path("demo_causal_graph.db")
    if db_path.exists():
        db_path.unlink()

    store = GraphStore(db_path)
    updater = GraphUpdater(store, embed=False)

    print("=========================================================")
    print(" CausalDebug Phase 3 - Graph Auto-Update Demo")
    print("=========================================================\n")

    # --- Scenario 1: TypeError bug ---
    print("--> Simulating Bug 1: TypeError in utils.py ...")
    updater.process_event({
        "tool_name": "file_read",
        "arguments": json.dumps({"filename": "utils.py"}),
        "result_summary": "{}",
        "timestamp": "2025-01-01T10:00:00Z",
        "session_id": "session_bug1",
    })
    updater.process_event({
        "tool_name": "edit_apply",
        "arguments": json.dumps({"filename": "utils.py", "diff": "- return a + b\n+ return a + int(b)"}),
        "result_summary": "{}",
        "timestamp": "2025-01-01T10:01:00Z",
        "session_id": "session_bug1",
    })
    updater.process_event({
        "tool_name": "shell_exec",
        "arguments": json.dumps({"cmd": "pytest test_utils.py"}),
        "result_summary": json.dumps({
            "exit_code": 1,
            "output": "FAILED test_utils.py::test_add - TypeError: can only concatenate str (not 'int') to str",
        }),
        "timestamp": "2025-01-01T10:02:00Z",
        "session_id": "session_bug1",
    })
    updater.process_event({
        "tool_name": "edit_apply",
        "arguments": json.dumps({"filename": "utils.py", "diff": "+ return str(a) + str(b)"}),
        "result_summary": "{}",
        "timestamp": "2025-01-01T10:03:00Z",
        "session_id": "session_bug1",
    })
    updater.process_event({
        "tool_name": "shell_exec",
        "arguments": json.dumps({"cmd": "pytest test_utils.py"}),
        "result_summary": json.dumps({
            "exit_code": 0,
            "output": "test_utils.py . [100%]\n1 passed in 0.02s",
        }),
        "timestamp": "2025-01-01T10:04:00Z",
        "session_id": "session_bug1",
    })

    # --- Scenario 2: ImportError bug ---
    print("--> Simulating Bug 2: ImportError in app.py ...")
    updater.process_event({
        "tool_name": "file_read",
        "arguments": json.dumps({"filename": "app.py"}),
        "result_summary": "{}",
        "timestamp": "2025-01-01T11:00:00Z",
        "session_id": "session_bug2",
    })
    updater.process_event({
        "tool_name": "edit_apply",
        "arguments": json.dumps({"filename": "app.py", "diff": "- from utils import foo\n+ from utils import bar"}),
        "result_summary": "{}",
        "timestamp": "2025-01-01T11:01:00Z",
        "session_id": "session_bug2",
    })
    updater.process_event({
        "tool_name": "shell_exec",
        "arguments": json.dumps({"cmd": "python app.py"}),
        "result_summary": json.dumps({
            "exit_code": 1,
            "output": "ImportError: cannot import name 'bar' from 'utils' (utils.py)",
        }),
        "timestamp": "2025-01-01T11:02:00Z",
        "session_id": "session_bug2",
    })
    updater.process_event({
        "tool_name": "edit_apply",
        "arguments": json.dumps({"filename": "app.py", "diff": "+ from utils import foo as bar"}),
        "result_summary": "{}",
        "timestamp": "2025-01-01T11:03:00Z",
        "session_id": "session_bug2",
    })
    updater.process_event({
        "tool_name": "shell_exec",
        "arguments": json.dumps({"cmd": "python app.py"}),
        "result_summary": json.dumps({
            "exit_code": 0,
            "output": "App started successfully.",
        }),
        "timestamp": "2025-01-01T11:04:00Z",
        "session_id": "session_bug2",
    })

    print("\n--- [Inspecting Graph Tables] ---")
    with sqlite3.connect(str(db_path)) as con:
        con.row_factory = sqlite3.Row

        errors = con.execute("SELECT error_id, signature, source FROM errors").fetchall()
        print(f"\n[Errors Table] Count: {len(errors)}")
        for e in errors:
            print(f"  - Error ID: {e['error_id'][:8]}... | Signature: {e['signature']}")

        fixes = con.execute("SELECT fix_id, diff, session_id FROM fixes").fetchall()
        print(f"\n[Fixes Table] Count: {len(fixes)}")
        for f in fixes:
            print(f"  - Fix ID: {f['fix_id'][:8]}... | Session: {f['session_id']} | Diff: {f['diff'][:50]}...")

        edges = con.execute("SELECT src_id, dst_id, relation, outcome, frequency FROM edges").fetchall()
        print(f"\n[Edges Table] Count: {len(edges)}")
        for eg in edges:
            src = eg['src_id'][:12] if len(eg['src_id']) > 12 else eg['src_id']
            dst = eg['dst_id'][:12] if len(eg['dst_id']) > 12 else eg['dst_id']
            print(f"  - Edge: ({src}) --[{eg['relation']} (outcome={eg['outcome']})]-> ({dst}) | Freq: {eg['frequency']}")

    store.close()
    print("\nPASS: Phase 3 Demo Completed Successfully. Database saved to: demo_causal_graph.db")


if __name__ == "__main__":
    run_demo()
