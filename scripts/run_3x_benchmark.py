"""
scripts/run_3x_benchmark.py
===========================
Executes the 15-task benchmark suite 3 consecutive times (45 total real Gemini API runs).
Logs raw results to experiments/results/results_3x.csv and computes mean + std dev.
"""

import os
import sys

os.environ["PYTHONUTF8"] = "1"
os.environ["PYTHONIOENCODING"] = "utf-8"
if hasattr(sys.stdout, "reconfigure"):
    try:
        sys.stdout.reconfigure(encoding="utf-8")
        sys.stderr.reconfigure(encoding="utf-8")
    except Exception:
        pass

import json
import time
import pandas as pd
from pathlib import Path

repo_root = Path(__file__).parent.parent
if str(repo_root) not in sys.path:
    sys.path.insert(0, str(repo_root))

from experiments.engine import run_benchmark_task, save_result_row
from scripts.setup_phase6_hard_bench import create_hard_task_fixtures
from scripts.run_and_save_all import reset_task_files


def main():
    create_hard_task_fixtures()

    tasks_file = repo_root / "data" / "swebench_subsample_5.json"
    tasks = json.loads(tasks_file.read_text(encoding="utf-8"))

    db_path = repo_root / "data" / "real_causaldebug_bench.db"
    csv_3x_path = repo_root / "experiments" / "results" / "results_3x.csv"
    csv_3x_path.parent.mkdir(parents=True, exist_ok=True)

    # Initialize CSV header if file doesn't exist
    if not csv_3x_path.exists():
        with open(csv_3x_path, "w", encoding="utf-8") as f:
            f.write("run_num,instance_id,condition,difficulty,tokens_input,tokens_output,total_tokens,wall_clock_sec,agent_turns,resolved,api_cost_usd\n")

    conditions = ["baseline", "causaldebug", "structural_only"]
    total_runs_per_iteration = len(tasks) * len(conditions)

    for run_num in range(1, 4):
        print(f"\n================================================================================")
        print(f"=== STARTING BENCHMARK ITERATION {run_num} OF 3 (15 RUNS) ===")
        print(f"================================================================================")

        run_idx = 0
        for task in tasks:
            for cond in conditions:
                run_idx += 1
                reset_task_files(task)

                print(f"[Iter {run_num} | Run {run_idx}/{total_runs_per_iteration}] {task['instance_id']} under '{cond}'...")
                res = run_benchmark_task(
                    task=task,
                    condition=cond,
                    db_path=db_path,
                    model_name="gemini/gemini-2.5-flash-lite",
                )
                
                # Append row with run_num
                with open(csv_3x_path, "a", encoding="utf-8") as f:
                    f.write(f"{run_num},{res['instance_id']},{res['condition']},{res['difficulty']},"
                            f"{res['tokens_input']},{res['tokens_output']},{res['total_tokens']},"
                            f"{res['wall_clock_sec']},{res['agent_turns']},{res['resolved']},{res['api_cost_usd']:.6f}\n")
                
                print(f"   -> Resolved={res['resolved']}, Turns={res['agent_turns']}, Tokens={res['total_tokens']} (In: {res['tokens_input']}, Out: {res['tokens_output']}), Time={res['wall_clock_sec']}s, Cost=${res['api_cost_usd']:.6f}")
                time.sleep(8)  # 8-second delay between runs for free-tier 15 RPM safety

    print("\n" + "=" * 80)
    print("=== 3X BENCHMARK STATISTICAL SUMMARY (MEAN +- STD DEV ACROSS ALL 45 RUNS): ===")
    print("=" * 80)
    
    df = pd.read_csv(csv_3x_path)
    
    # Filter for non-zero valid LLM executions
    valid_df = df[df["total_tokens"] > 0]
    
    metrics = ["total_tokens", "wall_clock_sec", "agent_turns", "resolved", "api_cost_usd"]
    mean_df = valid_df.groupby("condition")[metrics].mean()
    std_df = valid_df.groupby("condition")[metrics].std()

    summary_df = pd.DataFrame()
    for col in metrics:
        summary_df[f"{col}_mean"] = mean_df[col]
        summary_df[f"{col}_std"] = std_df[col]

    print(summary_df.to_string())
    print("\nExecution completed successfully.")


if __name__ == "__main__":
    main()
