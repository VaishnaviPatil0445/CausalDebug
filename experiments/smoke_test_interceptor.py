"""
experiments/smoke_test_interceptor.py
======================================
Manual acceptance check for Phase 2.

Creates a toy repo with a deliberately broken function (add returns a-b instead of a+b),
runs Aider (or a simulated write) both WITHOUT and WITH the CausalDebug interceptor,
and confirms the final diffs are byte-identical.

Usage:
    .\.venv\Scripts\python.exe experiments/smoke_test_interceptor.py

Expected output:
    [PASS] Byte-identical: True
    [PASS] Raw events logged: N events
"""

from __future__ import annotations

import sys
import sqlite3
import tempfile
from pathlib import Path

# Fix Windows cp1252 console encoding
sys.stdout.reconfigure(encoding="utf-8", errors="replace")

# ── ensure project root is importable ────────────────────────────────────────
sys.path.insert(0, str(Path(__file__).parent.parent))

from causaldebug.interceptor import Interceptor
from aider.io import InputOutput

# ─────────────────────────────────────────────────────────────────────────────
# Toy repo: a broken function
# ─────────────────────────────────────────────────────────────────────────────

BROKEN_CODE = """\
def add(a, b):
    # BUG: subtraction instead of addition
    return a - b

def multiply(a, b):
    return a * b
"""

FIXED_CODE = """\
def add(a, b):
    # FIX: use addition
    return a + b

def multiply(a, b):
    return a * b
"""


def run_unwrapped(target: Path) -> bytes:
    """Write fix without interceptor, return resulting file bytes."""
    target.write_text(BROKEN_CODE, encoding="utf-8")
    io = InputOutput()
    io.write_text(str(target), FIXED_CODE)
    return target.read_bytes()


def run_wrapped(target: Path, db_path: Path) -> bytes:
    """Write fix WITH interceptor, return resulting file bytes."""
    target.write_text(BROKEN_CODE, encoding="utf-8")
    ic = Interceptor(session_id="smoke_manual", db_path=db_path)
    ic.install_hooks()
    try:
        io = InputOutput()
        io.write_text(str(target), FIXED_CODE)
        return target.read_bytes()
    finally:
        ic.remove_hooks()


def main():
    tmpdir_obj = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
    try:
        tmp = Path(tmpdir_obj.name)
        target_unwr = tmp / "calculator_unwr.py"
        target_wr   = tmp / "calculator_wr.py"
        db_path     = tmp / "smoke_events.db"

        print("Running UNWRAPPED ...")
        unwr_bytes = run_unwrapped(target_unwr)

        print("Running WRAPPED (with CausalDebug Interceptor) ...")
        wr_bytes = run_wrapped(target_wr, db_path)

        identical = unwr_bytes == wr_bytes
        print(f"\n[{'PASS' if identical else 'FAIL'}] Byte-identical: {identical}")

        if not identical:
            print("--- UNWRAPPED ---")
            print(unwr_bytes.decode())
            print("--- WRAPPED ---")
            print(wr_bytes.decode())

        # Check raw events — close connection explicitly before tmpdir cleanup
        event_count = 0
        if db_path.exists():
            con = sqlite3.connect(str(db_path))
            try:
                event_count = con.execute("SELECT COUNT(*) FROM raw_events").fetchone()[0]
            finally:
                con.close()
        print(f"[{'PASS' if event_count > 0 else 'FAIL'}] Raw events logged: {event_count} events")

        if identical and event_count > 0:
            print("\nPASS: Phase 2 acceptance check PASSED")
            result = 0
        else:
            print("\nFAIL: Phase 2 acceptance check FAILED")
            result = 1
    finally:
        tmpdir_obj.cleanup()
    sys.exit(result)


if __name__ == "__main__":
    main()
