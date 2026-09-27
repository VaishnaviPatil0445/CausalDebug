"""
experiments/run_ablation.py
============================
Ablation benchmark runner: runs Aider WITH structural_only mode (ablation_mode="structural_only").
Isolates the structural signal (zeroes out hist, cooccur, and sim weights).

Usage:
    python experiments/run_ablation.py --tasks data/swebench_subsample.json \
                                        --out-csv experiments/results/results.csv
"""

import sys
import json
import logging
import argparse
from pathlib import Path

repo_root = Path(__file__).parent.parent
if str(repo_root) not in sys.path:
    sys.path.insert(0, str(repo_root))

from experiments.engine import run_benchmark_task, save_result_row

logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] %(message)s")
logger = logging.getLogger(__name__)


def main(tasks_path: Path, csv_path: Path, db_path: Path) -> None:
    tasks = json.loads(tasks_path.read_text(encoding="utf-8"))
    logger.info("Starting Structural-Only Ablation experiment on %d tasks...", len(tasks))

    for idx, task in enumerate(tasks, 1):
        instance_id = task["instance_id"]
        logger.info("[%d/%d] Running Structural-Only Ablation on %s...", idx, len(tasks), instance_id)
        res = run_benchmark_task(task=task, condition="structural_only", db_path=db_path)
        save_result_row(csv_path, res)
        logger.info("  ↳ Completed %s: Resolved=%d, Tokens=%d, Time=%.2fs",
                    instance_id, res["resolved"], res["total_tokens"], res["wall_clock_sec"])

    logger.info("Structural-Only Ablation experiment completed. Results appended to %s", csv_path)


if __name__ == "__main__":
    p = argparse.ArgumentParser(description="Run Structural-Only Ablation Benchmark")
    p.add_argument("--tasks", type=Path, default=Path("data/swebench_subsample.json"))
    p.add_argument("--out-csv", type=Path, default=Path("experiments/results/results.csv"))
    p.add_argument("--db-path", type=Path, default=Path("data/causaldebug_bench.db"))
    args = p.parse_args()
    main(args.tasks, args.out_csv, args.db_path)
