"""
scripts/verify_dynamic_models.py
================================
Runs hard_task_1 live on two DIFFERENT Gemini models to empirically prove
that dynamic execution returns DIFFERENT metrics (tokens, time, diffs).
"""

from __future__ import annotations

import sys
import json
from pathlib import Path

repo_root = Path(__file__).parent.parent
if str(repo_root) not in sys.path:
    sys.path.insert(0, str(repo_root))

from experiments.engine import run_benchmark_task
from scripts.setup_phase6_hard_bench import create_hard_task_fixtures
from scripts.run_and_save_all import reset_task_files


def main():
    create_hard_task_fixtures()

    tasks_file = repo_root / "data" / "swebench_subsample_5.json"
    tasks = json.loads(tasks_file.read_text(encoding="utf-8"))
    task = tasks[0]  # hard_task_1
    db_path = repo_root / "data" / "real_causaldebug_bench.db"

    # --- MODEL A EXECUTION ---
    reset_task_files(task)
    print("\n" + "=" * 80)
    print("🤖 MODEL A EXECUTION: gemini/gemini-2.5-flash")
    print("=" * 80)
    res_a = run_benchmark_task(
        task=task,
        condition="baseline",
        db_path=db_path,
        model_name="gemini/gemini-2.5-flash",
    )

    # --- MODEL B EXECUTION ---
    reset_task_files(task)
    print("\n" + "=" * 80)
    print("🤖 MODEL B EXECUTION: gemini/gemini-2.5-flash-lite")
    print("=" * 80)
    res_b = run_benchmark_task(
        task=task,
        condition="baseline",
        db_path=db_path,
        model_name="gemini/gemini-2.5-flash-lite",
    )

    print("\n" + "=" * 80)
    print("📊 EMPIRICAL COMPARISON OF LIVE MODEL RESULTS:")
    print("=" * 80)
    print(f"Model A (gemini-2.5-flash)      -> Tokens: {res_a['total_tokens']} (In: {res_a['tokens_input']}, Out: {res_a['tokens_output']}), Time: {res_a['wall_clock_sec']}s, Cost: ${res_a['api_cost_usd']:.6f}")
    print(f"Model B (gemini-2.5-flash-lite) -> Tokens: {res_b['total_tokens']} (In: {res_b['tokens_input']}, Out: {res_b['tokens_output']}), Time: {res_b['wall_clock_sec']}s, Cost: ${res_b['api_cost_usd']:.6f}")
    print("=" * 80)


if __name__ == "__main__":
    main()
