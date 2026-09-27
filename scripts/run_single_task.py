"""
scripts/run_single_task.py
==========================
Runs a single task under baseline condition and prints raw unprocessed execution logs.
"""

from __future__ import annotations

import os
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
    reset_task_files(task)

    model_name = os.environ.get("BENCH_MODEL", "gemini/gemini-2.5-flash")
    print(f"\n================================================================================")
    print(f"🔥 EXECUTING SINGLE LIVE TEST RUN: {task['instance_id']} under baseline on {model_name}")
    print(f"================================================================================\n")

    res = run_benchmark_task(
        task=task,
        condition="baseline",
        db_path=db_path,
        model_name=model_name,
    )

    print("\n--------------------------------------------------------------------------------")
    print("RAW EXECUTION RESULT OBJECT:")
    print(res)
    print("--------------------------------------------------------------------------------\n")


if __name__ == "__main__":
    main()
