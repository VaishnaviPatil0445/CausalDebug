"""
scripts/run_single_task.py
===========================
Executes Step 1 of the Staged Rollout for Phase 6 REAL Execution:
Runs ONLY 1 task (real_task_1_math_zerodiv), 1 condition (baseline) with Gemini 2.5 Flash.
Prints the real prompt, real API response, real tokens, real wall-clock time, and real pytest result.
"""

from __future__ import annotations

import sys
import json
import logging
from pathlib import Path

repo_root = Path(__file__).parent.parent
if str(repo_root) not in sys.path:
    sys.path.insert(0, str(repo_root))

from experiments.engine import run_benchmark_task, save_result_row

logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] %(message)s")
logger = logging.getLogger(__name__)


def main():
    tasks_file = repo_root / "data" / "swebench_subsample_5.json"
    tasks = json.loads(tasks_file.read_text(encoding="utf-8"))

    # Select Task #1 only
    task_1 = tasks[0]
    db_path = repo_root / "data" / "real_bench_single.db"
    csv_path = repo_root / "experiments" / "results" / "real_single_result.csv"

    if csv_path.exists():
        csv_path.unlink()

    print("=" * 80)
    print(f"🧪 STAGED ROLLOUT STEP 1: RUNNING TASK 1 ({task_1['instance_id']}) - BASELINE MODE")
    print("=" * 80)

    res = run_benchmark_task(
        task=task_1,
        condition="baseline",
        db_path=db_path,
        model_name="gemini/gemini-2.5-flash",
    )

    save_result_row(csv_path, res)

    print("\n--- [REAL PROMPT SENT TO MODEL] ---")
    print(res["raw_prompt"])

    print("\n--- [REAL TEST SUITE EXECUTION OUTPUT] ---")
    print(res["test_output"])

    print("\n" + "=" * 80)
    print("REAL METRICS CAPTURED FROM API & SYSTEM:")
    print("=" * 80)
    print(f"• Instance ID       : {res['instance_id']}")
    print(f"• Condition         : {res['condition']}")
    print(f"• Tokens Input      : {res['tokens_input']:,}")
    print(f"• Tokens Output     : {res['tokens_output']:,}")
    print(f"• Total Tokens      : {res['total_tokens']:,}")
    print(f"• Real Time Elapsed : {res['wall_clock_sec']:.2f} seconds")
    print(f"• Real Agent Turns  : {res['agent_turns']}")
    print(f"• Real Resolution   : {'✅ PASSED (Resolved=1)' if res['resolved'] == 1 else '❌ FAILED (Resolved=0)'}")
    print(f"• API Cost (Est)    : ${res['api_cost_usd']:.6f} USD")
    print("=" * 80)


if __name__ == "__main__":
    main()
