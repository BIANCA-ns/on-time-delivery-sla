-- 03 | On-time rate with its denominator and a 95% Wilson interval, for every segment.

CREATE OR REPLACE MACRO wilson_low(x, n)  AS (x/n + 1.9208/n - 1.96*sqrt((x/n)*(1-x/n)/n + 0.9604/(n*n))) / (1 + 3.8416/n);
CREATE OR REPLACE MACRO wilson_high(x, n) AS (x/n + 1.9208/n + 1.96*sqrt((x/n)*(1-x/n)/n + 0.9604/(n*n))) / (1 + 3.8416/n);

-- How 4,000+ raw rows become the eligible base.
CREATE OR REPLACE TABLE out_reconciliation AS
SELECT 1 AS step, 'Raw rows in shipments.csv' AS line, (SELECT count(*) FROM raw_shipments) AS shipments
UNION ALL SELECT 2, 'Less: re-sent and stale feed rows', (SELECT count(*) FROM fact_shipments) - (SELECT count(*) FROM raw_shipments)
UNION ALL SELECT 3, 'Unique shipments', (SELECT count(*) FROM fact_shipments)
UNION ALL SELECT 4, 'Less: promised outside Q3 2026', (SELECT count(*) FROM q3) - (SELECT count(*) FROM fact_shipments)
UNION ALL SELECT 5, 'Promised in Q3 2026', (SELECT count(*) FROM q3)
UNION ALL SELECT 5 + row_number() OVER (ORDER BY eligibility), 'Less: ' || eligibility, -count(*) FROM q3 WHERE is_eligible = 0 GROUP BY eligibility
UNION ALL SELECT 99, 'Eligible completed deliveries', (SELECT count(*) FROM q3_eligible)
ORDER BY step;

CREATE OR REPLACE TABLE out_sla_segments AS
WITH cut AS (
    SELECT 'Overall' AS dimension, 'All deliveries' AS segment, is_on_time FROM q3_eligible
    UNION ALL SELECT 'Carrier', carrier_name, is_on_time FROM q3_eligible
    UNION ALL SELECT 'Destination region', destination_region, is_on_time FROM q3_eligible
    UNION ALL SELECT 'Item type', CASE bulky_item_flag WHEN 1 THEN 'Bulky' ELSE 'Standard' END, is_on_time FROM q3_eligible
    UNION ALL SELECT 'Delivery type', delivery_type, is_on_time FROM q3_eligible
    UNION ALL SELECT 'DC handoff', CASE late_dc_handoff WHEN 1 THEN 'Released late' ELSE 'Released on time' END, is_on_time FROM q3_eligible
    UNION ALL SELECT 'Carrier x region', carrier_name || ' | ' || destination_region, is_on_time FROM q3_eligible
    UNION ALL SELECT 'Carrier x handoff', carrier_name || ' | ' || CASE late_dc_handoff WHEN 1 THEN 'Released late' ELSE 'Released on time' END, is_on_time FROM q3_eligible
)
SELECT
    dimension,
    segment,
    count(*)                              AS eligible_deliveries,
    sum(is_on_time)::INT                  AS on_time,
    (count(*) - sum(is_on_time))::INT     AS late,
    round(avg(is_on_time), 4)             AS on_time_rate,
    round(wilson_low(sum(is_on_time)::DOUBLE, count(*)::DOUBLE), 4)  AS ci95_low,
    round(wilson_high(sum(is_on_time)::DOUBLE, count(*)::DOUBLE), 4) AS ci95_high,
    round((avg(is_on_time) - 0.95) * 100, 1) AS gap_to_target_pp
FROM cut
GROUP BY dimension, segment
ORDER BY dimension, segment;

CREATE OR REPLACE TABLE out_quarterly_trend AS
SELECT promise_quarter, carrier_name, destination_region,
       count(*) AS eligible_deliveries, sum(is_on_time)::INT AS on_time, round(avg(is_on_time), 4) AS on_time_rate,
       sum(late_dc_handoff)::INT AS late_dc_handoffs, round(avg(late_dc_handoff), 4) AS late_handoff_rate
FROM fact_shipments
WHERE is_eligible = 1
GROUP BY ALL
ORDER BY ALL;
