"""Independent check: recompute the headline numbers from the raw CSV files in plain Python.

This script does not read the SQL, DuckDB or the fact table. It applies the written metric
definitions row by row, then compares the result with (1) the case reference and
(2) the CSV files the SQL exported. Standard library only.

Usage (from the project folder): python scripts/validate.py
"""
import csv
import sys
from collections import Counter, defaultdict
from datetime import datetime, timezone
from pathlib import Path
from statistics import median
from zoneinfo import ZoneInfo

ROOT = Path(__file__).resolve().parents[1]
UTC = timezone.utc
results = []


def rows(path):
    with open(ROOT / path, newline="", encoding="utf-8") as f:
        return list(csv.DictReader(f))


def utc(text):
    return datetime.fromisoformat(text).replace(tzinfo=UTC) if text else None


def check(name, actual, expected, tolerance=0.0):
    ok = abs(actual - expected) <= tolerance
    results.append((name, actual, expected, ok))


# Contract promise, walked change by change.
contract = {}
for r in sorted(rows("data/raw/promise_log.csv"), key=lambda r: (r["shipment_id"], int(r["change_seq"]))):
    new, changed = utc(r["promised_at"]), utc(r["changed_at"])
    if r["change_reason"] == "ORIGINAL":
        contract[r["shipment_id"]] = new
    elif r["change_reason"] == "CUSTOMER_REQUEST" and changed < contract[r["shipment_id"]]:
        contract[r["shipment_id"]] = new

newest = {}
for r in rows("data/raw/shipments.csv"):
    if r["shipment_id"] not in newest or r["record_loaded_at"] > newest[r["shipment_id"]]["record_loaded_at"]:
        newest[r["shipment_id"]] = r

n, hit = Counter(), Counter()
region_n, region_hit = Counter(), Counter()
excluded, late_hours = Counter(), defaultdict(list)
for sid, r in newest.items():
    tz = ZoneInfo(r["destination_timezone"])
    promise = contract[sid]
    local = promise.astimezone(tz)
    if (local.year, (local.month + 2) // 3) != (2026, 3):
        continue
    carrier = "A" if r["carrier"].strip().lower().startswith("north") else "B"
    if r["shipment_status"] != "DELIVERED":
        excluded[r["shipment_status"]] += 1
        continue
    if not r["delivered_at"]:
        excluded["NO_TIMESTAMP"] += 1
        continue
    naive = datetime.fromisoformat(r["delivered_at"])
    delivered = naive.replace(tzinfo=UTC if carrier == "A" else tz).astimezone(UTC)
    if delivered < utc(r["picked_up_at"]):
        excluded["IMPOSSIBLE_TIMESTAMP"] += 1
        continue
    on_time = delivered <= promise
    n[carrier] += 1
    hit[carrier] += on_time
    region_n[carrier, r["destination_region"]] += 1
    region_hit[carrier, r["destination_region"]] += on_time
    if not on_time:
        late_hours[carrier].append((delivered - promise).total_seconds() / 3600)

check("Reference: eligible completed deliveries", sum(n.values()), 1000)
check("Reference: on-time deliveries", sum(hit.values()), 920)
check("Reference: Carrier A eligible", n["A"], 500)
check("Reference: Carrier A on time", hit["A"], 480)
check("Reference: Carrier B eligible", n["B"], 500)
check("Reference: Carrier B on time", hit["B"], 440)
check("Reference: gap A minus B, points", round((hit["A"] / n["A"] - hit["B"] / n["B"]) * 100, 6), 8)

names = {"Northline Delivery": "A", "Crestway Logistics": "B"}
sql = {(r["dimension"], r["segment"]): r for r in rows("outputs/sla_segments.csv")}
for (carrier, region), count in sorted(region_n.items()):
    name = next(k for k, v in names.items() if v == carrier)
    out = sql["Carrier x region", f"{name} | {region}"]
    check(f"SQL: {name} | {region} eligible", int(out["eligible_deliveries"]), count)
    check(f"SQL: {name} | {region} on time", int(out["on_time"]), region_hit[carrier, region])
for r in rows("outputs/lateness_summary.csv"):
    hours = late_hours[names[r["carrier"]]] if r["carrier"] in names else late_hours["A"] + late_hours["B"]
    check(f"SQL: median hours late, {r['carrier']}", float(r["median_hours_late"]), round(median(hours), 1), 0.11)
recon = {r["line"]: int(r["shipments"]) for r in rows("outputs/reconciliation.csv")}
check("SQL: cancelled", -recon["Less: Cancelled"], excluded["CANCELLED"])
check("SQL: returned", -recon["Less: Returned"], excluded["RETURNED"])
check("SQL: open past promise", -recon["Less: Open - past promise"], excluded["IN_TRANSIT"])
check("SQL: delivered without timestamp", -recon["Less: Delivered - no timestamp"], excluded["NO_TIMESTAMP"])
check("SQL: impossible timestamp", -recon["Less: Delivered - impossible timestamp"], excluded["IMPOSSIBLE_TIMESTAMP"])
check("Waterfall: cohort less exclusions", sum(n.values()) + sum(excluded.values()), recon["Promised in Q3 2026"])

with open(ROOT / "outputs" / "validation_report.csv", "w", newline="", encoding="utf-8") as f:
    w = csv.writer(f, lineterminator="\n")
    w.writerow(["check", "actual", "expected", "status"])
    w.writerows([(a, b, c, "PASS" if ok else "FAIL") for a, b, c, ok in results])
for name, actual, expected, ok in results:
    print(f"{'PASS' if ok else 'FAIL'}  {name}: {actual} (expected {expected})")
failed = sum(not r[3] for r in results)
print(f"\n{len(results) - failed} of {len(results)} checks passed")
sys.exit(bool(failed))
