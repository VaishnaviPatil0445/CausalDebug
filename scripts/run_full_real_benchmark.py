"""
scripts/run_full_real_benchmark.py
==================================
Runs the complete REAL benchmark suite across 5 tasks and 3 conditions (baseline, causaldebug, structural_only).
All executions are real Aider calls to Gemini 2.5 Flash API with real pytest verification.
Outputs real results directly to experiments/results/results.csv.
"""

from __future__ import annotations

import sys
import json
import time
import logging
from pathlib import Path

repo_root = Path(__file__).parent.parent
if str(repo_root) not in sys.path:
    sys.path.insert(0, str(repo_root))

from experiments.engine import run_benchmark_task, save_result_row
from experiments.generate_plots import generate_all_plots

logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] %(message)s")
logger = logging.getLogger(__name__)


def reset_task_files(task: dict):
    """Resets task files before each condition run."""
    tdir = Path(task["work_dir"])
    if "real_task_1" in task["instance_id"]:
        (tdir / "calculator" / "math_ops.py").write_text("def divide(a, b):\n    return a / b\n", encoding="utf-8")
    elif "real_task_2" in task["instance_id"]:
        (tdir / "utils" / "string_utils.py").write_text("import urllib.parse\n\ndef url_encode(text):\n    return urllib.parse.quote(text)\n", encoding="utf-8")
    elif "real_task_3" in task["instance_id"]:
        (tdir / "parser" / "json_parser.py").write_text("import json\n\ndef parse_json_string(raw_json):\n    return json.loads(raw_json)\n", encoding="utf-8")
    elif "real_task_4" in task["instance_id"]:
        (tdir / "utils" / "dict_utils.py").write_text("def deep_merge(dict1, dict2):\n    res = dict1.copy()\n    res.update(dict2 or {})\n    return res\n", encoding="utf-8")
    elif "real_task_5" in task["instance_id"]:
        (tdir / "validators" / "regex_val.py").write_text("import re\n\ndef validate_username(name):\n    pattern = r'^[a-zA-Z0-9_]+$'\n    return bool(re.match(pattern, name))\n", encoding="utf-8")


def main():
    tasks_file = repo_root / "data" / "swebench_subsample_5.json"
    tasks = json.loads(tasks_file.read_text(encoding="utf-8"))

    db_path = repo_root / "data" / "real_causaldebug_bench.db"
    csv_path = repo_root / "experiments" / "results" / "results.csv"

    if csv_path.exists():
        csv_path.unlink()

    conditions = ["baseline", "causaldebug", "structural_only"]
    total_runs = len(tasks) * len(conditions)
    run_idx = 0

    print("=" * 80)
    print(f"🚀 STARTING FULL REAL BENCHMARK EXECUTION ({len(tasks)} Tasks x {len(conditions)} Conditions = {total_runs} Runs)")
    print("=" * 80)

    for cond in conditions:
        print(f"\n▶️ EXECUTING CONDITION: {cond.upper()}")
        print("-" * 80)

        for task in tasks:
            run_idx += 1
            instance_id = task["instance_id"]
            reset_task_files(task)

            print(f"[{run_idx}/{total_runs}] Running {instance_id} under '{cond}'...")
            res = run_benchmark_task(
                task=task,
                condition=cond,
                db_path=db_path,
                model_name="gemini/gemini-2.5-flash",
            )
            save_result_row(csv_path, res)
            print(f"   ↳ Result: Resolved={res['resolved']}, Tokens={res['total_tokens']} (In: {res['tokens_input']}, Out: {res['tokens_output']}), Time={res['wall_clock_sec']}s, Cost=${res['api_cost_usd']:.6f}")
            time.sleep(2)  # Respect free tier rate limits (15 RPM)

    print("\n" + "=" * 80)
    print("📊 GENERATING PLOTS FROM REAL EXPERIMENT RESULTS...")
    print("=" * 80)
    generate_all_plots(csv_path, repo_root / "experiments" / "results")
    print("✅ Full Real Benchmark Suite Completed Successfully!")


if __name__ == "__main__":
    main()
