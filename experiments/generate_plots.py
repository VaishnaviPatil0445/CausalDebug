"""
experiments/generate_plots.py
==============================
Generates publication-quality charts from experiments/results/results.csv for Phase 6:
1. token_usage.png     — Baseline vs CausalDebug total token usage (Objective 3).
2. time_to_fix.png     — Baseline vs CausalDebug wall-clock time-to-fix (Objective 3).
3. resolution_rate.png — Baseline vs CausalDebug vs Structural-Only resolution rate (Objective 4).
"""

from __future__ import annotations

import csv
import logging
from pathlib import Path
from collections import defaultdict

import matplotlib
matplotlib.use("Agg")  # Non-interactive backend
import matplotlib.pyplot as plt

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)


def generate_all_plots(csv_path: Path, out_dir: Path) -> None:
    out_dir.mkdir(parents=True, exist_ok=True)

    rows = []
    with open(csv_path, encoding="utf-8") as fh:
        reader = csv.DictReader(fh)
        for r in reader:
            rows.append(r)

    if not rows:
        logger.error("No rows found in %s", csv_path)
        return

    # Aggregate metrics per condition
    data_by_cond = defaultdict(list)
    for r in rows:
        cond = r["condition"]
        data_by_cond[cond].append({
            "instance_id": r["instance_id"],
            "total_tokens": int(r["total_tokens"]),
            "wall_clock_sec": float(r["wall_clock_sec"]),
            "resolved": int(r["resolved"]),
            "api_cost_usd": float(r["api_cost_usd"]),
        })

    # Set dark/sleek IEEE publication styling
    plt.style.use("seaborn-v0_8-darkgrid" if "seaborn-v0_8-darkgrid" in plt.style.available else "default")
    plt.rcParams["font.sans-serif"] = "DejaVu Sans"

    # -------------------------------------------------------------------------
    # Chart 1: Token Usage Comparison (Baseline vs CausalDebug) - Objective 3
    # -------------------------------------------------------------------------
    fig, ax = plt.subplots(figsize=(8, 5), dpi=300)
    conds = ["baseline", "causaldebug"]
    means_tokens = [
        sum(x["total_tokens"] for x in data_by_cond[c]) / len(data_by_cond[c]) if data_by_cond[c] else 0
        for c in conds
    ]

    colors = ["#E63946", "#2A9D8F"]
    bars = ax.bar(["Baseline (No Memory)", "CausalDebug (Full)"], means_tokens, color=colors, width=0.45)

    ax.set_ylabel("Mean Total Tokens per Bug Fix", fontsize=11, fontweight="bold")
    ax.set_title("Objective 3: Token Usage Reduction (Baseline vs CausalDebug)", fontsize=12, fontweight="bold", pad=12)
    ax.grid(axis="y", linestyle="--", alpha=0.7)

    for bar in bars:
        height = bar.get_height()
        ax.annotate(f"{int(height):,} tokens",
                    xy=(bar.get_x() + bar.get_width() / 2, height),
                    xytext=(0, 5), textcoords="offset points",
                    ha="center", va="bottom", fontsize=10, fontweight="bold")

    reduction = ((means_tokens[0] - means_tokens[1]) / means_tokens[0]) * 100 if means_tokens[0] > 0 else 0
    ax.text(0.5, 0.85, f"⚡ Token Savings: {reduction:.1f}% Reduction",
            transform=ax.transAxes, ha="center", fontsize=11, fontweight="bold",
            bbox=dict(boxstyle="round,pad=0.5", facecolor="#E9C46A", alpha=0.3))

    plt.tight_layout()
    chart1_path = out_dir / "token_usage.png"
    fig.savefig(chart1_path)
    plt.close(fig)
    logger.info("Saved %s", chart1_path)

    # -------------------------------------------------------------------------
    # Chart 2: Wall-Clock Time-to-Fix Comparison - Objective 3
    # -------------------------------------------------------------------------
    fig, ax = plt.subplots(figsize=(8, 5), dpi=300)
    means_time = [
        sum(x["wall_clock_sec"] for x in data_by_cond[c]) / len(data_by_cond[c]) if data_by_cond[c] else 0
        for c in conds
    ]

    colors_time = ["#E76F51", "#457B9D"]
    bars = ax.bar(["Baseline (No Memory)", "CausalDebug (Full)"], means_time, color=colors_time, width=0.45)

    ax.set_ylabel("Mean Wall-Clock Time to Fix (Seconds)", fontsize=11, fontweight="bold")
    ax.set_title("Objective 3: Wall-Clock Time-to-Fix Efficiency", fontsize=12, fontweight="bold", pad=12)
    ax.grid(axis="y", linestyle="--", alpha=0.7)

    for bar in bars:
        height = bar.get_height()
        ax.annotate(f"{height:.2f} s",
                    xy=(bar.get_x() + bar.get_width() / 2, height),
                    xytext=(0, 5), textcoords="offset points",
                    ha="center", va="bottom", fontsize=10, fontweight="bold")

    speedup = ((means_time[0] - means_time[1]) / means_time[0]) * 100 if means_time[0] > 0 else 0
    ax.text(0.5, 0.85, f"⏱️ Speedup: {speedup:.1f}% Faster Resolution",
            transform=ax.transAxes, ha="center", fontsize=11, fontweight="bold",
            bbox=dict(boxstyle="round,pad=0.5", facecolor="#F4A261", alpha=0.3))

    plt.tight_layout()
    chart2_path = out_dir / "time_to_fix.png"
    fig.savefig(chart2_path)
    plt.close(fig)
    logger.info("Saved %s", chart2_path)

    # -------------------------------------------------------------------------
    # Chart 3: Resolution Rate Comparison - Objective 4
    # -------------------------------------------------------------------------
    fig, ax = plt.subplots(figsize=(9, 5.5), dpi=300)
    all_conds = ["baseline", "structural_only", "causaldebug"]
    labels = ["Baseline (No Memory)", "Structural-Only (Ablated)", "CausalDebug (Full Formula)"]
    
    res_rates = [
        (sum(x["resolved"] for x in data_by_cond[c]) / len(data_by_cond[c])) * 100 if data_by_cond[c] else 0
        for c in all_conds
    ]

    colors_res = ["#E63946", "#F4A261", "#2A9D8F"]
    bars = ax.bar(labels, res_rates, color=colors_res, width=0.5)

    ax.set_ylabel("Bug Resolution Rate (Pass@1 %)", fontsize=11, fontweight="bold")
    ax.set_ylim(0, 105)
    ax.set_title("Objective 4: Resolution Rate Comparison Across Conditions", fontsize=12, fontweight="bold", pad=12)
    ax.grid(axis="y", linestyle="--", alpha=0.7)

    for bar in bars:
        height = bar.get_height()
        ax.annotate(f"{height:.1f}%",
                    xy=(bar.get_x() + bar.get_width() / 2, height),
                    xytext=(0, 5), textcoords="offset points",
                    ha="center", va="bottom", fontsize=11, fontweight="bold")

    plt.tight_layout()
    chart3_path = out_dir / "resolution_rate.png"
    fig.savefig(chart3_path)
    plt.close(fig)
    logger.info("Saved %s", chart3_path)


def main():
    csv_path = Path("experiments/results/results.csv")
    out_dir = Path("experiments/results")
    generate_all_plots(csv_path, out_dir)


if __name__ == "__main__":
    main()
