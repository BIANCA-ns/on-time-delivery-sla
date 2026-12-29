-- 05 | Is the gap between carriers the carrier? Compare like with like.
-- Observational: these cuts show where the gap sits. They do not prove who caused it.

CREATE OR REPLACE TABLE out_gap_drivers AS
WITH strata AS (
    SELECT destination_region, late_dc_handoff,
           avg(is_on_time) FILTER (WHERE carrier_code = 'A') AS rate_a,
           avg(is_on_time) FILTER (WHERE carrier_code = 'B') AS rate_b,
           count(*) AS n
    FROM q3_eligible
    GROUP BY ALL
),
views AS (
    SELECT 1 AS ord, 'All eligible deliveries' AS comparison,
           avg(is_on_time) FILTER (WHERE carrier_code = 'A') AS rate_a,
           avg(is_on_time) FILTER (WHERE carrier_code = 'B') AS rate_b, count(*) AS n FROM q3_eligible
    UNION ALL
    SELECT 2, 'Same region and handoff mix (standardized)', sum(rate_a * n) / sum(n), sum(rate_b * n) / sum(n), sum(n) FROM strata
    UNION ALL
    SELECT 3, 'Freight released on time by the DC', avg(is_on_time) FILTER (WHERE carrier_code = 'A'),
           avg(is_on_time) FILTER (WHERE carrier_code = 'B'), count(*) FROM q3_eligible WHERE late_dc_handoff = 0
    UNION ALL
    SELECT 4, 'Outside the South', avg(is_on_time) FILTER (WHERE carrier_code = 'A'),
           avg(is_on_time) FILTER (WHERE carrier_code = 'B'), count(*) FROM q3_eligible WHERE destination_region <> 'South'
)
SELECT ord, comparison, n::INT AS deliveries, round(rate_a, 4) AS carrier_a_rate, round(rate_b, 4) AS carrier_b_rate,
       round((rate_a - rate_b) * 100, 1) AS gap_pp
FROM views ORDER BY ord;

-- Carrier x region x handoff: the table to walk through with operations.
CREATE OR REPLACE TABLE out_handoff_matrix AS
SELECT carrier_name, destination_region,
       CASE late_dc_handoff WHEN 1 THEN 'Released late' ELSE 'Released on time' END AS dc_handoff,
       count(*) AS eligible_deliveries, (count(*) - sum(is_on_time))::INT AS late, round(avg(is_on_time), 4) AS on_time_rate
FROM q3_eligible
GROUP BY ALL
ORDER BY ALL;
