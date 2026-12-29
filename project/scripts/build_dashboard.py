"""Embed the dashboard rows into one self-contained HTML file.

Usage (from the project folder): python scripts/build_dashboard.py
"""
import csv
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DIMS = ["promise_quarter", "carrier_code", "destination_region", "bulky_item_flag", "delivery_type", "eligibility"]
with open(ROOT / "data/model/dashboard_rows.csv", newline="", encoding="utf-8") as f:
    rows = list(csv.DictReader(f))
levels = {d: sorted({r[d] for r in rows}) for d in DIMS}


def number(text):
    return None if text == "" else float(text) if "." in text else int(text)


packed = [[levels[d].index(r[d]) for d in DIMS] + [number(r[c]) for c in list(r)[len(DIMS):]] for r in rows]
data = json.dumps({"levels": levels, "rows": packed}, separators=(",", ":"))
template = (ROOT / "scripts/dashboard_template.html").read_text(encoding="utf-8")
(ROOT.parent / "web/index.html").write_text(template.replace("/*DATA*/null", data), encoding="utf-8")
print(f"../web/index.html: {len(rows):,} rows embedded")
