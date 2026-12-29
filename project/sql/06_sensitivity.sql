-- 06 | What the same quarter looks like under other rules. Shows why the definition matters.

CREATE OR REPLACE TABLE out_sensitivity AS
WITH scenarios AS (
    SELECT 1 AS ord, 'Contract rule (reported)' AS scenario, carrier_code, is_on_time AS hit FROM q3_eligible
    UNION ALL
    SELECT 2, 'Uses the promise as it stands now, after carrier rewrites', carrier_code,
           (delivered_at_utc <= current_promised_at_utc)::INT FROM q3_eligible
    UNION ALL
    SELECT 3, 'Reads every delivery scan as UTC', carrier_code,
           (delivered_at_raw <= contract_promised_at_utc)::INT FROM q3_eligible
    UNION ALL
    SELECT 4, 'Both mistakes together', carrier_code,
           (delivered_at_raw <= current_promised_at_utc)::INT FROM q3_eligible
    UNION ALL
    SELECT 5, 'Counts overdue open shipments as late', carrier_code, coalesce(is_on_time, 0)
    FROM q3 WHERE is_eligible = 1 OR eligibility = 'Open - past promise'
)
SELECT ord, scenario, count(*) AS deliveries, sum(hit)::INT AS on_time, round(avg(hit), 4) AS on_time_rate,
       round(avg(hit) FILTER (WHERE carrier_code = 'A'), 4) AS carrier_a_rate,
       round(avg(hit) FILTER (WHERE carrier_code = 'B'), 4) AS carrier_b_rate
FROM scenarios GROUP BY ord, scenario
UNION ALL
SELECT 6, 'Simple average of the eight carrier-region rates', sum(n)::INT, NULL, round(avg(r), 4),
       round(avg(r) FILTER (WHERE carrier_code = 'A'), 4), round(avg(r) FILTER (WHERE carrier_code = 'B'), 4)
FROM (SELECT carrier_code, destination_region, count(*) AS n, avg(is_on_time) AS r FROM q3_eligible GROUP BY ALL)
ORDER BY ord;
