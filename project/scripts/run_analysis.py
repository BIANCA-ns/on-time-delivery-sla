"""Run the SQL files in order and export every result table to CSV.

Usage (from the project folder): python scripts/run_analysis.py
"""
import os
from pathlib import Path

import duckdb

ROOT = Path(__file__).resolve().parents[1]
os.chdir(ROOT)
Path("outputs").mkdir(exist_ok=True)
Path("data/model").mkdir(parents=True, exist_ok=True)

con = duckdb.connect()
for path in sorted(Path("sql").glob("*.sql")):
    con.execute(path.read_text(encoding="utf-8"))
    print("ran", path)

for (name,) in con.execute("SELECT table_name FROM information_schema.tables ORDER BY 1").fetchall():
    if name.startswith("out_"):
        target = f"outputs/{name[4:]}.csv"
    elif name.startswith("mart_"):
        target = f"data/model/{name[5:]}.csv"
    else:
        continue
    con.execute(f"COPY {name} TO '{target}' (HEADER, DELIMITER ',')")
    if name.startswith("out_"):
        print(f"\n{target}")
        con.sql(f"SELECT * FROM {name}").show(max_rows=60, max_width=200)
