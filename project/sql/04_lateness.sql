-- 04 | How late is late? Distribution of the delay, not only its average.

CREATE OR REPLACE TABLE out_lateness_summary AS
SELECT
    coalesce(carrier_name, 'All carriers')          AS carrier,
    count(*)                                        AS late_deliveries,
    round(avg(hours_late), 1)                       AS mean_hours_late,
    round(median(hours_late), 1)                    AS median_hours_late,
    round(quantile_cont(hours_late, 0.9), 1)        AS p90_hours_late,
    round(max(hours_late), 1)                       AS max_hours_late,
    sum((hours_late > 72)::INT)::INT                AS more_than_3_days
FROM q3_eligible
WHERE is_on_time = 0
GROUP BY ROLLUP (carrier_name)
ORDER BY carrier;

CREATE OR REPLACE TABLE out_lateness_bands AS
SELECT lateness_band, carrier_name, count(*) AS late_deliveries
FROM q3_eligible
WHERE is_on_time = 0
GROUP BY ALL
ORDER BY ALL;
