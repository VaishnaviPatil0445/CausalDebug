"""
scripts/clean_csv.py
Filters experiments/results/results.csv to keep the latest 15 real execution rows (rows 15-29).
Re-generates publication plots from the cleaned dataset.
"""

import sys
import pandas as pd
from pathlib import Path

repo_root = Path(__file__).parent.parent
if str(repo_root) not in sys.path:
    sys.path.insert(0, str(repo_root))

from experiments.generate_plots import generate_all_plots

csv_path = repo_root / "experiments" / "results" / "results.csv"

if csv_path.exists():
    df = pd.read_csv(csv_path)
    # Take the latest 15 rows from the live run
    if len(df) >= 15:
        clean_df = df.tail(15)
        clean_df.to_csv(csv_path, index=False)
        print(f"Cleaned results.csv saved with {len(clean_df)} live execution rows.")
        generate_all_plots(csv_path, csv_path.parent)
        print("Updated plots successfully.")
