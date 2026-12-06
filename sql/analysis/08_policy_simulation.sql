-- =====================================================================
-- 08. Credit policy simulation (input for the stage 8 recommendations)
-- What would have happened if a stricter rule had been applied at issue?
-- Back-test on loans with 12 months of history (mart.loan_risk_base):
-- share of loans and volume that would be declined, share of defaults
-- avoided, bad rate of the remaining book and net loss avoided.
-- Net loss = write-off amount - recovered amount.
-- =====================================================================

-- name: policy_simulation
WITH base AS (
    SELECT *
    FROM mart.loan_risk_base
    WHERE has_12m_history
),
rules AS (
    SELECT '1. POS/consumer loans, score < 600' AS rule, loan_id,
           (product_type IN ('POS loan', 'Consumer loan') AND bureau_score < 600) AS declined
    FROM base
    UNION ALL
    SELECT '2. Mass, DTI > 50%, score < 650 (on top of rule 1)', loan_id,
           (bank_segment = 'Mass' AND dti > 0.5 AND bureau_score < 650
            AND NOT (product_type IN ('POS loan', 'Consumer loan') AND bureau_score < 600))
    FROM base
    UNION ALL
    SELECT '3. Rules 1 + 2', loan_id,
           (product_type IN ('POS loan', 'Consumer loan') AND bureau_score < 600)
           OR (bank_segment = 'Mass' AND dti > 0.5 AND bureau_score < 650)
    FROM base
    UNION ALL
    SELECT '4. Mass, DTI > 50% (any score)', loan_id,
           (bank_segment = 'Mass' AND dti > 0.5)
    FROM base
)
SELECT r.rule,
       COUNT(*) FILTER (WHERE r.declined)                                          AS loans_declined,
       ROUND(100.0 * AVG(r.declined::int), 1)                                      AS loans_declined_pct,
       ROUND(100.0 * SUM(b.amount) FILTER (WHERE r.declined) / SUM(b.amount), 1)   AS volume_declined_pct,
       ROUND(100.0 * AVG(b.bad_12m::int) FILTER (WHERE r.declined), 1)            AS bad_rate_declined_pct,
       ROUND(100.0 * COUNT(*) FILTER (WHERE r.declined AND b.bad_12m)
             / COUNT(*) FILTER (WHERE b.bad_12m), 1)                               AS defaults_avoided_pct,
       ROUND(100.0 * AVG(b.bad_12m::int), 2)                                       AS bad_rate_now_pct,
       ROUND(100.0 * AVG(b.bad_12m::int) FILTER (WHERE NOT r.declined), 2)        AS bad_rate_after_pct,
       ROUND(SUM(b.writeoff_amount - b.recovered_amount) FILTER (WHERE r.declined) / 1e6, 1) AS net_loss_avoided_m_rub,
       ROUND(100.0 * SUM(b.writeoff_amount - b.recovered_amount) FILTER (WHERE r.declined)
             / SUM(b.writeoff_amount - b.recovered_amount), 1)                     AS net_loss_avoided_pct
FROM rules r
JOIN base b USING (loan_id)
GROUP BY r.rule
ORDER BY r.rule;
