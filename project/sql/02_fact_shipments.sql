-- 02 | Contract promise, eligibility and the on-time flag.
-- Grain of fact_shipments: one row per shipment_id.

-- Contract promise = the original promise, or the last date the CUSTOMER asked for
-- before the promise then in force fell due. Changes made by the carrier never count.
CREATE OR REPLACE TABLE contract_promise AS
WITH log AS (
    SELECT
        shipment_id,
        change_seq::INT          AS change_seq,
        promised_at::TIMESTAMP   AS promised_at_utc,
        changed_at::TIMESTAMP    AS changed_at_utc,
        change_reason,
        lag(promised_at::TIMESTAMP) OVER (PARTITION BY shipment_id ORDER BY change_seq::INT) AS previous_promise_utc
    FROM raw_promise_log
)
SELECT
    shipment_id,
    arg_max(promised_at_utc, change_seq) FILTER (
        WHERE change_reason = 'ORIGINAL'
           OR (change_reason = 'CUSTOMER_REQUEST' AND changed_at_utc < previous_promise_utc)
    ) AS contract_promised_at_utc,
    bool_or(change_reason = 'CARRIER_DELAY') AS promise_rewritten_by_carrier
FROM log
GROUP BY shipment_id;

CREATE OR REPLACE TABLE fact_shipments AS
WITH base AS (
    SELECT
        s.*,
        p.contract_promised_at_utc,
        p.promise_rewritten_by_carrier,
        o.ordered_at::TIMESTAMP                  AS ordered_at_utc,
        o.order_value::DECIMAL(10, 2)            AS order_value_usd,
        o.bulky_item_flag::INT                   AS bulky_item_flag,
        utc_to_local(p.contract_promised_at_utc, s.destination_timezone)::DATE AS promised_date_local,
        date_diff('minute', p.contract_promised_at_utc, s.delivered_at_utc) / 60.0 AS hours_vs_promise,
        date_diff('minute', s.scheduled_pickup_at_utc, s.dc_released_at_utc) / 60.0 AS dc_release_delay_hours
    FROM stg_shipments s
    JOIN contract_promise p USING (shipment_id)
    JOIN raw_orders o USING (order_id)
),
classified AS (
    SELECT
        *,
        year(promised_date_local) || '-Q' || quarter(promised_date_local) AS promise_quarter,
        CASE
            WHEN shipment_status = 'CANCELLED' THEN 'Cancelled'
            WHEN shipment_status = 'RETURNED'  THEN 'Returned'
            WHEN shipment_status IN ('IN_TRANSIT', 'SCHEDULED')
                 THEN CASE WHEN contract_promised_at_utc < extract_at() THEN 'Open - past promise' ELSE 'Open - not yet due' END
            WHEN delivered_at_utc IS NULL THEN 'Delivered - no timestamp'
            WHEN delivered_at_utc < picked_up_at_utc THEN 'Delivered - impossible timestamp'
            ELSE 'Eligible'
        END AS eligibility
    FROM base
)
SELECT
    *,
    (eligibility = 'Eligible')::INT AS is_eligible,
    CASE WHEN eligibility = 'Eligible' THEN (delivered_at_utc <= contract_promised_at_utc)::INT END AS is_on_time,
    CASE WHEN eligibility = 'Eligible' AND delivered_at_utc > contract_promised_at_utc THEN hours_vs_promise END AS hours_late,
    CASE WHEN eligibility <> 'Eligible' OR hours_vs_promise <= 0 THEN NULL
         WHEN hours_vs_promise <= 4  THEN '1. Up to 4 hours'
         WHEN hours_vs_promise <= 24 THEN '2. 4 to 24 hours'
         WHEN hours_vs_promise <= 72 THEN '3. 1 to 3 days'
         ELSE '4. More than 3 days' END AS lateness_band,
    -- Late handoff = our own DC released the freight after the carrier's scheduled pickup.
    (dc_released_at_utc > scheduled_pickup_at_utc)::INT AS late_dc_handoff
FROM classified;

-- The contract quarter under review. Every headline number reads from this view.
CREATE OR REPLACE VIEW q3 AS SELECT * FROM fact_shipments WHERE promise_quarter = '2026-Q3';
CREATE OR REPLACE VIEW q3_eligible AS SELECT * FROM q3 WHERE is_eligible = 1;
