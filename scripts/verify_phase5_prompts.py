"""
scripts/verify_phase5_prompts.py
=================================
Verification script for Phase 5:
1. Runs Aider prompt formatting with causaldebug_enabled=False.
2. Runs Aider prompt formatting with causaldebug_enabled=True.
3. Prints side-by-side prompt comparison and confirms byte-identity of False mode with vanilla Aider.
"""

from __future__ import annotations

import sys
from pathlib import Path

repo_root = Path(__file__).parent.parent
if str(repo_root) not in sys.path:
    sys.path.insert(0, str(repo_root))

from causaldebug.graph.store import GraphStore
from causaldebug.graph.schema import RootCauseNode, FixNode, FileNode
from causaldebug.injection import CausalDebugSession, compact_context


def seed_toy_database(db_path: Path) -> None:
    """Seeds a toy database with historical bug fix data to test compact_context injection."""
    if db_path.exists():
        db_path.unlink()

    store = GraphStore(db_path)
    try:
        # File node
        store.upsert_file(FileNode(path="math_ops.py", session_id="historical_session"))

        # RootCause node
        rc_node = RootCauseNode(
            rc_id="rc_zerodiv_123",
            description="ZeroDivisionError: division by zero in math_ops.py",
            label="Unchecked division by zero in math_ops.py",
            session_id="historical_session"
        )
        store.upsert_root_cause(rc_node)

        # Fix node
        fix_node = FixNode(
            fix_id="fix_zerodiv_456",
            diff="- return a / 0\n+ return a / (b if b != 0 else 1.0)",
            diff_text="- return a / 0\n+ return a / (b if b != 0 else 1.0)",
            session_id="historical_session",
            commit_hash="c01a2f9b87c1d3e"
        )
        store.upsert_fix(fix_node)

        # Link RootCause -> Fix
        store.upsert_edge(
            source_id="rc_zerodiv_123",
            target_id="fix_zerodiv_456",
            relation="FIXED_BY",
            source_type="root_causes",
            target_type="fixes"
        )
    finally:
        store.close()


def main():
    db_path = repo_root / "data" / "phase5_prompt_test.db"
    seed_toy_database(db_path)

    try:
        from aider.coders import Coder
        from aider.models import Model
        from aider.io import InputOutput

        # Create a lightweight dummy coder instance
        io = InputOutput(yes=True)
        main_model = Model("gpt-4o")
        coder = Coder.create(main_model=main_model, io=io, fnames=["math_ops.py"])
    except Exception as exc:
        print(f"Failed to instantiate Aider Coder: {exc}")
        return

    print("=" * 80)
    print("🧪 PHASE 5 PROMPT VERIFICATION: UNMODIFIED VS CAUSALDEBUG INJECTED")
    print("=" * 80)

    # 1. Run #1: Vanilla unmodified Aider (causaldebug_enabled=False)
    with CausalDebugSession(causaldebug_enabled=False):
        chunks_false = coder.format_messages()
        prompt_false = str(getattr(chunks_false, "system", chunks_false.all_messages()))

    # 2. Run #2: CausalDebug Active (causaldebug_enabled=True)
    with CausalDebugSession(causaldebug_enabled=True, db_path=db_path, max_tokens=500):
        chunks_true = coder.format_messages()
        prompt_true = str(getattr(chunks_true, "system", chunks_true.all_messages()))

    # 3. Check byte-identity with vanilla Aider
    vanilla_chunks = coder.format_messages()
    vanilla_prompt = str(getattr(vanilla_chunks, "system", vanilla_chunks.all_messages()))
    is_byte_identical = (prompt_false == vanilla_prompt)

    print("\n--- [PROMPT #1: causaldebug_enabled=False] ---")
    print(prompt_false[:400] + ("..." if len(prompt_false) > 400 else ""))

    print("\n--- [PROMPT #2: causaldebug_enabled=True] ---")
    print(prompt_true[:700] + ("..." if len(prompt_true) > 700 else ""))

    print("\n" + "=" * 80)
    print("PROMPT COMPARISON VERIFICATION SUMMARY:")
    print("=" * 80)
    print(f"1. Disabled Mode Prompt Length : {len(prompt_false)} chars")
    print(f"2. Enabled Mode Prompt Length  : {len(prompt_true)} chars (Added +{len(prompt_true) - len(prompt_false)} chars context)")
    print(f"3. Disabled Mode Byte-Identical to Vanilla Aider: {'✅ YES (100% Byte-Identical)' if is_byte_identical else '❌ NO'}")
    print("=" * 80)


if __name__ == "__main__":
    main()
