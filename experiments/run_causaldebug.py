"""
experiments/run_causaldebug.py
================================
CausalDebug experiment: run Aider WITH CausalDebug injection,
record pass@1 / recovery rate + graph stats.

Usage:
    python experiments/run_causaldebug.py --tasks data/swebench_subsample.json \
                                           --out experiments/results/causaldebug.json
"""

from __future__ import annotations
import argparse
import json
import logging
from pathlib import Path

logging.basicConfig(level="INFO")
logger = logging.getLogger(__name__)


def main(tasks_path: Path, out_path: Path) -> None:
    tasks = json.loads(tasks_path.read_text())
    logger.info("Loaded %d tasks", len(tasks))
    results = []
    for task in tasks:
        # TODO (Phase 4): inject CausalDebugSession, execute Aider, capture result
        results.append({"task_id": task.get("instance_id", "?"),
                        "resolved": None, "method": "causaldebug",
                        "top_rc": None, "top_fix": None})
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text(json.dumps(results, indent=2))
    logger.info("Results written to %s", out_path)


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("--tasks", type=Path, default=Path("data/swebench_subsample.json"))
    p.add_argument("--out",   type=Path, default=Path("experiments/results/causaldebug.json"))
    args = p.parse_args()
    main(args.tasks, args.out)
