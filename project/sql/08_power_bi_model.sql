-- 08 | Star schema for Power BI. One fact table, four dimensions.

-- dot_lane places each late delivery on the delay chart: Northline around 2, Crestway around 1.
-- Deliveries with a similar delay are stacked above and below the lane so the dots do not overlap.
CREATE OR REPLACE TABLE delay_dots AS
WITH stacked AS (
    SELECT shipment_id, carrier_code,
           row_number() OVER (PARTITION BY promise_quarter, carrier_code, floor(ln(hours_late) / 0.1)
                              ORDER BY hours_late, shipment_id) - 1 AS k
    FROM fact_shipments
    WHERE hours_late > 0
)
SELECT shipment_id,
       round(CASE carrier_code WHEN 'A' THEN 2 ELSE 1 END
             + CASE WHEN k % 2 = 1 THEN 1 ELSE -1 END * ceil(k / 2) * 0.09, 2) AS dot_lane
FROM stacked;

CREATE OR REPLACE TABLE mart_fact_shipments AS
SELECT
    f.shipment_id, f.carrier_code, f.destination_region AS region, f.promised_date_local AS promised_date,
    f.destination_state, f.delivery_type,
    CASE f.bulky_item_flag WHEN 1 THEN 'Bulky' ELSE 'Standard' END AS item_type,
    f.eligibility, f.is_eligible, f.is_on_time,
    round(f.hours_late, 3) AS hours_late, f.lateness_band,
    CASE f.late_dc_handoff WHEN 1 THEN 'Left late' WHEN 0 THEN 'Left on time' ELSE 'Not released' END AS dc_handoff,
    (f.delivered_at_utc <= f.current_promised_at_utc AND f.is_eligible = 1)::INT AS is_on_time_current_promise,
    (f.delivered_at_raw <= f.contract_promised_at_utc AND f.is_eligible = 1)::INT AS is_on_time_misread_clock,
    (f.delivered_at_raw <= f.current_promised_at_utc AND f.is_eligible = 1)::INT AS is_on_time_both_mistakes,
    f.promise_rewritten_by_carrier::INT AS promise_rewritten_by_carrier,
    f.order_value_usd, round(r.score_at_handoff, 4) AS late_risk_score, d.dot_lane
FROM fact_shipments f
LEFT JOIN risk_scored r USING (shipment_id)
LEFT JOIN delay_dots d USING (shipment_id)
ORDER BY f.shipment_id;

CREATE OR REPLACE TABLE mart_dim_carrier AS
SELECT carrier_code, carrier_name, split_part(carrier_name, ' ', 1) AS carrier, sla_target::DOUBLE AS sla_target FROM raw_carriers ORDER BY 1;

CREATE OR REPLACE TABLE mart_dim_region AS
SELECT DISTINCT destination_region AS region,
       CASE destination_region WHEN 'Northeast' THEN 1 WHEN 'Midwest' THEN 2 WHEN 'West' THEN 3 ELSE 4 END AS region_order
FROM fact_shipments ORDER BY 2;

CREATE OR REPLACE TABLE mart_dim_date AS
SELECT date::DATE AS date, year(date::DATE) AS year, year(date::DATE) || '-Q' || quarter(date::DATE) AS quarter,
       'Q' || quarter(date::DATE) || ' ' || year(date::DATE) AS quarter_label,
       strftime(date::DATE, '%Y-%m') AS month, holiday_flag::INT AS holiday_flag, holiday_name
FROM raw_calendar ORDER BY 1;
