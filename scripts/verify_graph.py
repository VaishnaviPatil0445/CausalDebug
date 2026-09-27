"""
scripts/verify_graph.py
========================
Verifies and prints the full causal graph chain:
    Commit -> File -> Error -> RootCause -> Fix
for a given session_id using GraphStore query functions.
"""

from __future__ import annotations

import os
import sys
import argparse
from pathlib import Path

# Ensure repo root is on sys.path
repo_root = Path(__file__).parent.parent
if str(repo_root) not in sys.path:
    sys.path.insert(0, str(repo_root))

from causaldebug.graph.store import GraphStore
from causaldebug.graph.update import GraphUpdater


def simulate_toy_bug(db_path: Path, session_id: str) -> None:
    """Simulates a complete bug lifecycle (Error -> Edit -> Pass -> Commit) to populate graph."""
    if db_path.exists():
        os.remove(db_path)

    store = GraphStore(db_path)
    updater = GraphUpdater(store=store, embed=False, repo_dir=repo_root)

    try:
        # 1. File read
        updater.process_event({
            "tool_name": "file_read",
            "session_id": session_id,
            "timestamp": "2026-08-13T10:00:00Z",
            "arguments": {"filename": "calculator/math_ops.py"}
        })

        # 2. File edit with bug
        updater.process_event({
            "tool_name": "edit_apply",
            "session_id": session_id,
            "timestamp": "2026-08-13T10:01:00Z",
            "arguments": {
                "filename": "calculator/math_ops.py",
                "diff": "- return a / b\n+ return a / 0"
            }
        })

        # 3. Execution failure with stack trace
        updater.process_event({
            "tool_name": "shell_exec",
            "session_id": session_id,
            "timestamp": "2026-08-13T10:02:00Z",
            "arguments": {"cmd": "pytest tests/test_math.py"},
            "result_summary": {
                "exit_code": 1,
                "output": "ZeroDivisionError: division by zero in calculator/math_ops.py line 12"
            }
        })

        # 4. File edit fixing bug
        updater.process_event({
            "tool_name": "edit_apply",
            "session_id": session_id,
            "timestamp": "2026-08-13T10:03:00Z",
            "arguments": {
                "filename": "calculator/math_ops.py",
                "diff": "- return a / 0\n+ return a / (b if b != 0 else 1.0)"
            }
        })

        # 5. Execution success after fix
        updater.process_event({
            "tool_name": "shell_exec",
            "session_id": session_id,
            "timestamp": "2026-08-13T10:04:00Z",
            "arguments": {"cmd": "pytest tests/test_math.py"},
            "result_summary": {
                "exit_code": 0,
                "output": "1 passed in 0.05s"
            },
            "git_commit": {
                "commit_hash": "c01a2f9b87c1d3e",
                "message": "fix: prevent division by zero in math_ops.py",
                "timestamp": "2026-08-13T10:04:00Z",
                "files": ["calculator/math_ops.py"]
            }
        })
    finally:
        store.close()


def print_causal_chain(db_path: Path, session_id: str) -> None:
    """Queries store.py and prints the full causal chain: Commit -> File -> Error -> RootCause -> Fix."""
    store = GraphStore(db_path)
    try:
        nodes = store.get_all_nodes()
        edges = store.get_all_edges()

        commits = [n for n in nodes if n["type"] == "Commit"]
        files = [n for n in nodes if n["type"] == "File"]
        errors = [n for n in nodes if n["type"] == "Error"]
        root_causes = [n for n in nodes if n["type"] == "RootCause"]
        fixes = [n for n in nodes if n["type"] == "Fix"]

        print("=" * 75)
        print(f"🔗 CAUSAL GRAPH VERIFICATION OUTPUT (Session: '{session_id}')")
        print("=" * 75)
        print(f"Database Location : {db_path.absolute()}")
        print(f"Total Nodes       : {len(nodes)} (Commits: {len(commits)}, Files: {len(files)}, Errors: {len(errors)}, RootCauses: {len(root_causes)}, Fixes: {len(fixes)})")
        print(f"Total Edges       : {len(edges)}")
        print("-" * 75)

        print("\n📍 FULL CAUSAL CHAIN WALKTHROUGH:")
        print("---------------------------------------------------------------------------")

        # 1. Commit Node
        for c in commits:
            chash = c["id"]
            cmsg = c["data"].get("message", "")
            print(f"[COMMIT] Hash: {chash} | Message: '{cmsg}'")

        # 2. File Node
        for f in files:
            fpath = f["data"].get("path") or f.get("id") or "unknown"
            print(f"   └── [FILE] Path: {fpath}")

        # 3. Error Node
        for e in errors:
            eid = e["id"]
            esig = e["data"].get("signature", "")
            print(f"        └── [ERROR] ID: {eid}")
            print(f"             Signature: '{esig}'")

        # 4. RootCause Node
        for rc in root_causes:
            rcid = rc["id"]
            label = rc["data"].get("label", "")
            print(f"             └── [ROOT CAUSE] ID: {rcid[:12]}... | Label: '{label}'")

        # 5. Fix Node
        for fx in fixes:
            fid = fx["id"]
            fdiff = fx["data"].get("diff", "").replace("\n", " ")
            chash_link = fx["data"].get("commit_hash", "N/A")
            print(f"                  └── [FIX] ID: {fid} | Linked Commit: {chash_link}")
            print(f"                       Diff: {fdiff}")

        print("\n🕸️ EDGES LINKING THE CAUSAL CHAIN:")
        print("---------------------------------------------------------------------------")
        for ed in edges:
            print(f"  • ({ed['src_id']}) ──[{ed['relation']}]──► ({ed['dst_id']})")
        print("=" * 75)

    finally:
        store.close()


def main():
    parser = argparse.ArgumentParser(description="Verify Causal Graph Chain")
    parser.add_argument("--session-id", default="toy_bug_session", help="Session ID to verify")
    parser.add_argument("--db-path", default="data/toy_bug_verify.db", help="SQLite DB path")
    parser.add_argument("--no-simulate", action="store_true", help="Do not run toy simulation")
    args = parser.parse_args()

    db_path = Path(args.db_path)
    if not args.no_simulate:
        simulate_toy_bug(db_path, args.session_id)

    print_causal_chain(db_path, args.session_id)


if __name__ == "__main__":
    main()
