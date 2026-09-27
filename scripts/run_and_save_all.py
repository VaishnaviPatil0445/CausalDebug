"""
scripts/run_and_save_all.py
===========================
Clean, synchronous benchmark runner for all 15 real task runs.
"""

import sys
import json
import time
import pandas as pd
from pathlib import Path

repo_root = Path(__file__).parent.parent
if str(repo_root) not in sys.path:
    sys.path.insert(0, str(repo_root))

from experiments.engine import run_benchmark_task, save_result_row
from experiments.generate_plots import generate_all_plots
from scripts.setup_phase6_hard_bench import create_hard_task_fixtures


def reset_task_files(task: dict):
    tdir = Path(task["work_dir"])
    if "hard_task_1" in task["instance_id"]:
        (tdir / "network" / "client.py").write_text("from config import settings\n\ndef get_timeout(val=None):\n    if val is None:\n        val = settings.MAX_TIMEOUT\n    if val <= 0:\n        raise ValueError('Invalid timeout value')\n    return val\n", encoding="utf-8")
    elif "hard_task_2" in task["instance_id"]:
        (tdir / "models" / "user.py").write_text("from cache.store import cache_store\n\nclass User:\n    def __init__(self, user_id, email):\n        self.user_id = user_id\n        self.email = email\n    def update_email(self, new_email):\n        self.email = new_email\n", encoding="utf-8")
    elif "hard_task_3" in task["instance_id"]:
        (tdir / "utils" / "serializer.py").write_text("from models.product import Product\n\ndef serialize_obj(obj):\n    return {'id': obj.id, 'type': obj.__class__.__name__}\n", encoding="utf-8")
    elif "hard_task_4" in task["instance_id"]:
        (tdir / "pipeline" / "cleaner.py").write_text("def truncate_text(text, max_bytes=10):\n    b = text.encode('utf-8')[:max_bytes]\n    return b.decode('utf-8')\n", encoding="utf-8")
    elif "hard_task_5" in task["instance_id"]:
        (tdir / "middleware" / "logger_middleware.py").write_text("def sanitize_headers(headers):\n    res = {}\n    for k, v in headers.items():\n        res[k] = v\n    return res\n", encoding="utf-8")


def main():
    create_hard_task_fixtures()

    tasks_file = repo_root / "data" / "swebench_subsample_5.json"
    tasks = json.loads(tasks_file.read_text(encoding="utf-8"))

    db_path = repo_root / "data" / "real_causaldebug_bench.db"
    csv_path = repo_root / "experiments" / "results" / "results.csv"

    csv_path.parent.mkdir(parents=True, exist_ok=True)
    if csv_path.exists():
        csv_path.unlink()

    conditions = ["baseline", "causaldebug", "structural_only"]
    total_runs = len(tasks) * len(conditions)
    run_idx = 0

    print("=" * 80)
    print(f"🚀 RUNNING ALL 15 REAL BENCHMARK TASKS (5 Tasks x 3 Conditions)")
    print("=" * 80)

    for cond in conditions:
        print(f"\n▶️ CONDITION: {cond.upper()}")
        for task in tasks:
            run_idx += 1
            reset_task_files(task)

            print(f"[{run_idx}/{total_runs}] {task['instance_id']} under '{cond}'...")
            res = run_benchmark_task(
                task=task,
                condition=cond,
                db_path=db_path,
                model_name="gemini/gemini-2.5-flash-lite",
            )
            save_result_row(csv_path, res)
            print(f"   ↳ Resolved={res['resolved']}, Tokens={res['total_tokens']} (In: {res['tokens_input']}, Out: {res['tokens_output']}), Time={res['wall_clock_sec']}s, Cost=${res['api_cost_usd']:.6f}")
            time.sleep(8)  # 8-second delay between runs for free-tier 15 RPM safety

    print("\n" + "=" * 80)
    print("📊 REAL BENCHMARK RESULTS SUMMARY (PANDAS DATASET):")
    print("=" * 80)
    df = pd.read_csv(csv_path)
    print(df.to_string())

    print("\n" + "=" * 80)
    print("📈 STATISTICAL METRICS SUMMARY BY CONDITION:")
    print("=" * 80)
    print(df.groupby("condition")[["total_tokens", "wall_clock_sec", "agent_turns", "resolved", "api_cost_usd"]].mean())

    generate_all_plots(csv_path, repo_root / "experiments" / "results")
    print("\n✅ All 15 Real Benchmark Runs Finished & Charts Generated!")


if __name__ == "__main__":
    main()
