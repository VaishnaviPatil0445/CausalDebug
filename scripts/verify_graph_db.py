"""
scripts/verify_graph_db.py
==========================
Inspects GraphStore tables in real_causaldebug_bench.db.
"""

from __future__ import annotations

import sys
import sqlite3
from pathlib import Path

repo_root = Path(__file__).parent.parent
db_path = repo_root / "data" / "real_causaldebug_bench.db"

conn = sqlite3.connect(str(db_path))
c = conn.cursor()

tables = [row[0] for row in c.execute("SELECT name FROM sqlite_master WHERE type='table'").fetchall()]
print("DATABASE TABLES:", tables)

for t in tables:
    count = c.execute(f"SELECT COUNT(*) FROM {t}").fetchone()[0]
    print(f"  - Table '{t}': {count} rows")
    rows = c.execute(f"SELECT * FROM {t} LIMIT 3").fetchall()
    for r in rows:
        print("      ", r)

conn.close()
