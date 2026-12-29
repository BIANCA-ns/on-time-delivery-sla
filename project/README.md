# On-Time Delivery SLA by Carrier

**Are deliveries arriving on time, and where does the problem sit?** An SLA analysis for a US furniture retailer that outsources delivery to two carriers. Built with **SQL (DuckDB)** and **Power BI**, plus a browser dashboard.

> The company, carriers and data are fictional. All records come from [`scripts/generate_data.py`](scripts/generate_data.py) with a fixed seed.

| 1. On time? | 2. Where? | 3. How late? |
|---|---|---|
| ![Overall rate, both carriers and the quarterly trend](images/power-bi-1.png) | ![Path of the late deliveries, lanes and warehouse handoff](images/power-bi-2.png) | ![Delay of each late delivery, order types and counting rules](images/power-bi-3.png) |

The dashboard follows a delivery route with three stops, one question per page. Mint with ✓ means on target, orange with ✕ means late or below target, so the reading never depends on color alone. The images above are the Power BI report. [`../web/index.html`](../web/index.html) has the same three pages for the browser: [1](images/web-1-on-time.png), [2](images/web-2-where.png), [3](images/web-3-how-late.png).

## Result in 30 seconds

In Q3 2026, **920 of 1,000 completed deliveries were on time: 92%, against a 95% target.** Northline reached 96% (480 of 500) and Crestway 88% (440 of 500).

- **One lane holds half the misses.** Crestway's deliveries to the South were on time 80.5% of the time and account for 41 of the 80 late deliveries.
- **Part of the delay starts in our own warehouse.** Of those 41, 27 were released by our distribution center (DC) after the scheduled pickup.
- **Crestway still has a gap of its own.** On freight released on time it reached 93.4%, against Northline's 97.4%.

The one-page brief for operations is in [`SUMMARY.md`](SUMMARY.md).

## Business context

Clearhaven Home sells furniture online and pays its carriers a bonus or a penalty based on on-time delivery. Complaints rose in one region. Operations needs to locate the problem before it renegotiates the service.

## Scope

| Item | Choice |
|---|---|
| Period under review | Deliveries promised in Q3 2026 (July 1 to September 30), in destination local time |
| History | Q4 2025 to Q2 2026, for the trend and to train the risk score |
| Extract time | October 12, 2026, 06:00 UTC |
| Unit | One row per shipment |
| Regions | Destination, US Census regions |

## Metric definitions

| Metric | Definition |
|---|---|
| Contract promise | The original promise, or a new date the **customer** asked for before the earlier promise fell due. Dates rewritten by a carrier never count. |
| Eligible delivery | Status is delivered, with a delivery time that is present and later than the pickup. |
| On time | `delivered_at <= contract promise`, both in UTC |
| On-time rate | On-time deliveries ÷ eligible deliveries. Always a weighted rate, never an average of segment rates. |
| Hours late | Clock hours from the contract promise to the delivery, for late deliveries only |
| Late DC handoff | Our DC released the freight after the carrier's scheduled pickup |
| Reading | "Below target" or "Above target" only when the whole 95% Wilson interval is on that side of 95%. Otherwise "Too close to call". |

### From raw rows to the 1,000

| Step | Shipments |
|---|---:|
| Raw rows | 4,308 |
| Re-sent and stale feed rows | −73 |
| Promised outside Q3 2026 | −3,150 |
| **Promised in Q3 2026** | **1,085** |
| Cancelled | −38 |
| Returned | −22 |
| Open, past the promise | −15 |
| Delivered, no timestamp | −6 |
| Delivered, impossible timestamp | −4 |
| **Eligible completed deliveries** | **1,000** |

## Why the definition matters

The raw extract has two traps. Together they would have reported a quarter that met the target.

| Rule | All | Northline | Crestway |
|---|---:|---:|---:|
| **Contract promise, clocks aligned (reported)** | **92.0%** | **96.0%** | **88.0%** |
| Accepts promise dates rewritten by the carrier | 94.5% | 96.6% | 92.4% |
| Reads Crestway's local scan times as UTC | 94.2% | 96.0% | 92.4% |
| Both mistakes together | 95.6% | 96.6% | 94.6% |
| Counts open shipments past promise as late | 90.6% | 95.2% | 86.1% |

## Is the gap the carrier?

| Comparison | Northline | Crestway | Gap, points |
|---|---:|---:|---:|
| All eligible deliveries | 96.0% | 88.0% | 8.0 |
| Same region and handoff mix | 94.7% | 90.2% | 4.5 |
| Freight released on time by the DC | 97.4% | 93.4% | 4.0 |
| Outside the South | 96.6% | 93.4% | 3.1 |

About half the gap goes with where Crestway delivers and how late our DC hands it freight. The other half remains. This is an observed comparison, not proof of cause.

## Late-risk score (extra challenge)

[`sql/07_late_risk_score.sql`](sql/07_late_risk_score.sql) scores each shipment before delivery with past late rates by segment, shrunk toward the average. It is trained on Q4 2025 to Q2 2026 and tested on Q3 2026. A shipment is flagged when its score is at least 1.5 times the training average.

| Decision point | Fields known | AUC | Flagged | Late caught | Precision |
|---|---|---:|---:|---:|---:|
| At order | Carrier, region, bulky item | 0.666 | 185 | 29 of 80 | 16% |
| At DC handoff | The same, plus late release | 0.762 | 121 | 38 of 80 | 31% |

Waiting for the handoff signal finds more late deliveries with fewer flags. The pattern was planted in synthetic data, so these scores show the method and not what a real network would achieve.

## Validation

[`scripts/validate.py`](scripts/validate.py) recomputes the results from the raw CSV files in plain Python. It uses no SQL and no shared code. All 32 checks pass: the reference figures, every carrier and region cell, median delay, and each exclusion. See [`outputs/validation_report.csv`](outputs/validation_report.csv).

[`scripts/validate_dashboard.py`](scripts/validate_dashboard.py) opens the browser dashboard, applies all 60 filter combinations and compares what the page shows with SQL. All 1,320 comparisons match. That check is optional and needs `pip install playwright` and `playwright install chromium`.

## Repository

```
data/raw/        Synthetic extracts: shipments, promise_log, orders, carriers, calendar
data/model/      Star schema exported for Power BI
sql/             01 staging → 02 eligibility → 03–07 analysis → 08–09 exports
scripts/         Data generator, SQL runner, independent validation, dashboard build
outputs/         Result tables as CSV
powerbi/         Power BI project (PBIP): TMDL model, DAX measures, three report pages
../web/          index.html, a self-contained browser dashboard with three pages
images/          Dashboard screenshots
```

## Run it

Python 3.10 or later.

```bash
pip install -r requirements.txt
python scripts/generate_data.py
python scripts/run_analysis.py
python scripts/validate.py
python scripts/build_dashboard.py
```

On Windows, also run `pip install tzdata`, which supplies the time zone database.

## Open the Power BI project

Requires a current version of Power BI Desktop on Windows.

1. Open `powerbi/On-Time Delivery SLA.pbip`. If Desktop asks, turn on **Power BI Project (.pbip) save option** and **Store reports using enhanced metadata format (PBIR)** under File > Options and settings > Options > Preview features.
2. Go to Transform data > Edit parameters and set **DataFolder** to the full path of `data\model\`, ending in a backslash.
3. Apply changes, then select Refresh.
4. With the quarter set to Q3 2026, the page *On time?* should show 92.0%, 920 on time and 80 late. The measure `Reconciliation Check` should return `OK: 920 of 1,000 in Q3 2026`.

**Status:** opened and refreshed in Power BI Desktop. A temporary table compared 354 DAX results with SQL, across quarters, carriers, regions, item types and services, and all 354 matched. That table is not part of the delivered project. The route buttons use page navigation; in Desktop, select them with Ctrl+click.

## Assumptions added to the case

- US setting, company and carrier names, four regions and the state-to-time-zone map. Each state uses one time zone.
- The `promise_log`, `carriers` and warehouse timestamp fields. The case proposed only shipments, calendar and orders.
- Crestway sends delivery times in destination local time and Northline sends UTC.
- History, data defects and the South handoff pattern. Only the Q3 totals by carrier come from the case.

## Limits

- The contract's bonus and penalty terms were not supplied, so no dollar impact is calculated.
- Complaint records were not supplied. Whether complaints rose in the South is not tested.
- Northline's interval (93.9% to 97.4%) includes 95%, so one quarter does not settle whether it truly beats the target.
- Crestway collects in the afternoon and Northline in the morning. The effect of pickup hour cannot be separated from the carrier.
