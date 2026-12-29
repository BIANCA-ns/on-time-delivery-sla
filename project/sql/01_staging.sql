-- 01 | Staging: type the raw extracts, keep one row per shipment, put every clock in UTC.
-- Grain of stg_shipments: one row per shipment_id.

CREATE OR REPLACE TABLE raw_shipments   AS SELECT * FROM read_csv('data/raw/shipments.csv',   header = true, all_varchar = true);
CREATE OR REPLACE TABLE raw_promise_log AS SELECT * FROM read_csv('data/raw/promise_log.csv', header = true, all_varchar = true);
CREATE OR REPLACE TABLE raw_orders      AS SELECT * FROM read_csv('data/raw/orders.csv',      header = true, all_varchar = true);
CREATE OR REPLACE TABLE raw_carriers    AS SELECT * FROM read_csv('data/raw/carriers.csv',    header = true, all_varchar = true);
CREATE OR REPLACE TABLE raw_calendar    AS SELECT * FROM read_csv('data/raw/calendar.csv',    header = true, all_varchar = true);

-- Time the extract was taken. Open shipments are judged against this clock.
CREATE OR REPLACE MACRO extract_at() AS TIMESTAMP '2026-10-12 06:00:00';

-- Convert between UTC and a local wall clock. Inputs and outputs are plain TIMESTAMPs.
CREATE OR REPLACE MACRO utc_to_local(ts, tz) AS timezone(tz, timezone('UTC', ts));
CREATE OR REPLACE MACRO local_to_utc(ts, tz) AS timezone('UTC', timezone(tz, ts));

CREATE OR REPLACE TABLE stg_shipments AS
WITH typed AS (
    SELECT
        shipment_id,
        order_id,
        CASE WHEN lower(trim(carrier)) LIKE 'northline%' THEN 'A'
             WHEN lower(trim(carrier)) LIKE 'crestway%'  THEN 'B' END AS carrier_code,
        origin_region,
        destination_region,
        destination_state,
        destination_timezone,
        promised_at::TIMESTAMP                      AS current_promised_at_utc,
        nullif(delivered_at, '')::TIMESTAMP         AS delivered_at_raw,
        shipment_status,
        delivery_type,
        scheduled_pickup_at::TIMESTAMP              AS scheduled_pickup_at_utc,
        nullif(dc_released_at, '')::TIMESTAMP       AS dc_released_at_utc,
        nullif(picked_up_at, '')::TIMESTAMP         AS picked_up_at_utc,
        record_loaded_at::TIMESTAMP                 AS record_loaded_at_utc
    FROM raw_shipments
),
latest AS (
    -- The feed re-sends rows and leaves stale IN_TRANSIT versions behind: keep the newest load.
    SELECT *
    FROM typed
    QUALIFY row_number() OVER (PARTITION BY shipment_id ORDER BY record_loaded_at_utc DESC) = 1
)
SELECT
    l.* EXCLUDE (record_loaded_at_utc),
    c.carrier_name,
    c.sla_target::DOUBLE AS sla_target,
    -- Carrier B sends delivered_at in destination local time without an offset; Carrier A sends UTC.
    CASE WHEN c.delivered_at_basis = 'DESTINATION_LOCAL'
         THEN local_to_utc(l.delivered_at_raw, l.destination_timezone)
         ELSE l.delivered_at_raw END AS delivered_at_utc
FROM latest l
JOIN raw_carriers c USING (carrier_code);
