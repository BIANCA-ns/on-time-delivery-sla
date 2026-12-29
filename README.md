# Are deliveries arriving on time, and where do they get stuck?

An on-time delivery SLA analysis for **Clearhaven Home**, a fictional US furniture retailer that ships through two carriers. Built with **Power BI and SQL (DuckDB)**, with Python for data generation and validation. All data is synthetic.

**[Open the interactive dashboard](https://bianca-ns.github.io/on-time-delivery-sla/web/)** (runs in the browser, no Power BI needed)

[![First page of the delivery dashboard, Q3 2026: 92.0% on time against a 95% target, Northline at 96.0% and Crestway at 88.0%](project/images/web-1-on-time.png)](https://bianca-ns.github.io/on-time-delivery-sla/web/)

*Each block is 1% of a carrier's deliveries. Orange with ✕ arrived late.*

**Question.** The contract asks for 95% on time, and complaints rose in one region. Which carrier misses the target, and where does the problem sit?

**Answer.** In Q3 2026, 920 of 1,000 completed deliveries were on time: 92%. Northline reached 96% and Crestway 88%. One lane, Crestway to the South, holds 41 of the 80 late deliveries, and 27 of those 41 had left the retailer's own warehouse late.

**Recommendation.** Fix the warehouse release for Crestway's South loads first, then renegotiate with Crestway. On freight released on time, Crestway still trailed Northline by 4 points, so both sides have work to do. These are observed differences, not proof of cause.

## Where to look

| If you have | Open |
|---|---|
| 1 minute | [One-page summary](project/SUMMARY.md) |
| 5 minutes | [Full write-up: scope, metric definitions, validation, limits](project/README.md) |
| Power BI Desktop | [How to open the Power BI project](project/README.md#open-the-power-bi-project) |
| Time for the code | [SQL queries](project/sql) and [DAX measures](<project/powerbi/On-Time Delivery SLA.SemanticModel/definition/tables/_Measures.tmdl>) |

## Can the numbers be trusted?

- 32 of 32 checks match an independent calculation from the raw files in plain Python, with no SQL.
- All 354 Power BI results compared with the SQL match.
- All 1,320 values compared across the 60 filter combinations of the browser dashboard match the SQL.
- The definition matters: accepting promise dates rewritten by a carrier and misreading one carrier's time zone would have shown 95.6%, a target met by mistake.

## Folders

- `project/` has the analysis: SQL, Power BI, Python, data, summary and images.
- `web/` has the source of the [interactive dashboard](https://bianca-ns.github.io/on-time-delivery-sla/web/), a single HTML file.

To rebuild everything, run the commands in [Run it](project/README.md#run-it) from inside `project/`.
