-- 09 | Compact row set behind the browser dashboard: one row per shipment, no identifiers.
CREATE OR REPLACE TABLE mart_dashboard_rows AS
SELECT promise_quarter, carrier_code, destination_region, bulky_item_flag, delivery_type, eligibility, is_on_time,
       round(hours_late, 3) AS hours_late, late_dc_handoff,
       CASE WHEN is_eligible = 1 THEN (delivered_at_utc <= current_promised_at_utc)::INT END AS hit_rewritten,
       CASE WHEN is_eligible = 1 THEN (delivered_at_raw <= contract_promised_at_utc)::INT END AS hit_misread_clock,
       CASE WHEN is_eligible = 1 THEN (delivered_at_raw <= current_promised_at_utc)::INT END AS hit_both,
       dot_lane
FROM fact_shipments
LEFT JOIN delay_dots USING (shipment_id)
WHERE eligibility <> 'Open - not yet due'
ORDER BY shipment_id;
