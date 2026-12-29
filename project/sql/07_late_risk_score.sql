-- 07 | Extra challenge: score late risk before delivery.
-- Trained on Q4 2025 to Q2 2026, tested on Q3 2026. Each score uses only fields known at that moment:
--   at_order   : carrier, destination region, bulky item
--   at_handoff : the same, plus whether the DC released the freight late
-- Score = segment late rate, shrunk toward the training average (weight of 20 deliveries)
-- so that a small segment cannot get an extreme score.

CREATE OR REPLACE TABLE risk_scored AS
WITH train AS (SELECT * FROM fact_shipments WHERE is_eligible = 1 AND promise_quarter < '2026-Q3'),
base AS (SELECT avg(1 - is_on_time) AS p FROM train),
m_order AS (
    SELECT carrier_code, destination_region, bulky_item_flag,
           (sum(1 - is_on_time) + 20 * (SELECT p FROM base)) / (count(*) + 20) AS score
    FROM train GROUP BY ALL
),
m_handoff AS (
    SELECT carrier_code, destination_region, bulky_item_flag, late_dc_handoff,
           (sum(1 - is_on_time) + 20 * (SELECT p FROM base)) / (count(*) + 20) AS score
    FROM train GROUP BY ALL
)
SELECT t.shipment_id, 1 - t.is_on_time AS is_late, b.p AS train_late_rate,
       coalesce(o.score, b.p) AS score_at_order, coalesce(h.score, b.p) AS score_at_handoff
FROM q3_eligible t
CROSS JOIN base b
LEFT JOIN m_order   o USING (carrier_code, destination_region, bulky_item_flag)
LEFT JOIN m_handoff h USING (carrier_code, destination_region, bulky_item_flag, late_dc_handoff);

CREATE OR REPLACE TABLE out_risk_model AS
WITH long AS (
    SELECT 'At order' AS decision_point, is_late, score_at_order AS score, train_late_rate FROM risk_scored
    UNION ALL
    SELECT 'At DC handoff', is_late, score_at_handoff, train_late_rate FROM risk_scored
),
ranked AS (
    -- Average rank for ties, so AUC treats equal scores as a coin toss.
    SELECT *, rank() OVER (PARTITION BY decision_point ORDER BY score)
              + (count(*) OVER (PARTITION BY decision_point, score) - 1) / 2.0 AS avg_rank
    FROM long
)
SELECT
    decision_point,
    count(*) AS test_deliveries,
    sum(is_late)::INT AS late,
    round((sum(avg_rank) FILTER (WHERE is_late = 1) - sum(is_late) * (sum(is_late) + 1) / 2.0)
          / (sum(is_late) * (count(*) - sum(is_late))), 3) AS auc,
    sum((score >= 1.5 * train_late_rate)::INT)::INT AS flagged,
    sum(CASE WHEN score >= 1.5 * train_late_rate THEN is_late ELSE 0 END)::INT AS late_caught,
    round(sum(CASE WHEN score >= 1.5 * train_late_rate THEN is_late ELSE 0 END) / sum(is_late), 3) AS recall,
    round(sum(CASE WHEN score >= 1.5 * train_late_rate THEN is_late ELSE 0 END)
          / nullif(sum((score >= 1.5 * train_late_rate)::INT), 0), 3) AS precision_when_flagged
FROM ranked
GROUP BY decision_point
ORDER BY decision_point DESC;
