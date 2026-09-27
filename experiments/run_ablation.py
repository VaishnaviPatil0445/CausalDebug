"""
experiments/run_ablation.py
============================
Ablation study: systematically disable individual scoring components
and measure the change in recovery rate.

Ablations run:
  - no_struct    (W_STRUCT=0)
  - no_hist      (W_HIST=0)
  - no_recency   (W_RECENCY=0)
  - no_cooccur   (W_COOCCUR=0)
  - no_sim       (W_SIM=0)
  - all_equal    (baseline equal weights)

Usage:
    python experiments/run_ablation.py --tasks data/swebench_subsample.json \
                                       --out experiments/results/ablation.json
"""

from __future__ import annotations
import argparse
import json
import logging
from pathlib import Path

logging.basicConfig(level="INFO")
logger = logging.getLogger(__name__)

ABLATIONS = {
    "no_struct":  dict(W_STRUCT=0.0, W_HIST=0.25, W_RECENCY=0.25, W_COOCCUR=0.25, W_SIM=0.25),
    "no_hist":    dict(W_STRUCT=0.25, W_HIST=0.0, W_RECENCY=0.25, W_COOCCUR=0.25, W_SIM=0.25),
    "no_recency": dict(W_STRUCT=0.25, W_HIST=0.25, W_RECENCY=0.0, W_COOCCUR=0.25, W_SIM=0.25),
    "no_cooccur": dict(W_STRUCT=0.25, W_HIST=0.25, W_RECENCY=0.25, W_COOCCUR=0.0, W_SIM=0.25),
    "no_sim":     dict(W_STRUCT=0.25, W_HIST=0.25, W_RECENCY=0.25, W_COOCCUR=0.25, W_SIM=0.0),
    "all_equal":  dict(W_STRUCT=0.2,  W_HIST=0.2,  W_RECENCY=0.2,  W_COOCCUR=0.2,  W_SIM=0.2),
}


def main(tasks_path: Path, out_path: Path) -> None:
    tasks = json.loads(tasks_path.read_text())
    logger.info("Loaded %d tasks", len(tasks))
    results = {name: [] for name in ABLATIONS}
    for ablation_name, weights in ABLATIONS.items():
        for task in tasks:
            # TODO (Phase 5): apply weights, run, collect results
            results[ablation_name].append({
                "task_id": task.get("instance_id", "?"),
                "resolved": None,
                "weights": weights,
            })
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text(json.dumps(results, indent=2))
    logger.info("Ablation results written to %s", out_path)


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("--tasks", type=Path, default=Path("data/swebench_subsample.json"))
    p.add_argument("--out",   type=Path, default=Path("experiments/results/ablation.json"))
    args = p.parse_args()
    main(args.tasks, args.out)
