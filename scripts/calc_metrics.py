import sys
import pandas as pd
from pathlib import Path

repo_root = Path(__file__).parent.parent
csv_path = repo_root / "experiments" / "results" / "results.csv"

df = pd.read_csv(csv_path)

print("=======================================================================")
print("PANDAS STATISTICAL SUMMARY BY CONDITION")
print("=======================================================================")
grouped = df.groupby("condition")[["total_tokens", "wall_clock_sec", "agent_turns", "resolved", "api_cost_usd"]].mean()
print(grouped)
print("-----------------------------------------------------------------------")

b_df = df[df["condition"] == "baseline"]
c_df = df[df["condition"] == "causaldebug"]
s_df = df[df["condition"] == "structural_only"]

b_tok = b_df["total_tokens"].mean()
c_tok = c_df["total_tokens"].mean()

b_time = b_df["wall_clock_sec"].mean()
c_time = c_df["wall_clock_sec"].mean()

b_res = b_df["resolved"].mean()
c_res = c_df["resolved"].mean()
s_res = s_df["resolved"].mean()

b_pass = int(b_df["resolved"].sum())
c_pass = int(c_df["resolved"].sum())
s_pass = int(s_df["resolved"].sum())

b_tot = len(b_df)
c_tot = len(c_df)
s_tot = len(s_df)

total_cost = df["api_cost_usd"].sum()

token_red_pct = ((b_tok - c_tok) / b_tok) * 100.0 if b_tok else 0
time_red_pct = ((b_time - c_time) / b_time) * 100.0 if b_time else 0

print(f"1. Average Baseline Total Tokens    : {b_tok:.2f}")
print(f"   Average CausalDebug Total Tokens : {c_tok:.2f}")
print(f"   -> Average % Token Reduction     : {token_red_pct:.2f}%")
print()
print(f"2. Average Baseline Time (sec)     : {b_time:.2f} s")
print(f"   Average CausalDebug Time (sec)  : {c_time:.2f} s")
print(f"   -> Average % Time Reduction      : {time_red_pct:.2f}%")
print()
print(f"3. Resolution Rates (Pass@1):")
print(f"   * Baseline Pass Rate             : {b_res * 100.0:.2f}% ({b_pass}/{b_tot} bugs resolved)")
print(f"   * Structural-Only Pass Rate      : {s_res * 100.0:.2f}% ({s_pass}/{s_tot} bugs resolved)")
print(f"   * CausalDebug Pass Rate          : {c_res * 100.0:.2f}% ({c_pass}/{c_tot} bugs resolved)")
print()
print(f"4. Total Benchmark API Cost Spend   : ${total_cost:.4f} USD")
print("=======================================================================")
