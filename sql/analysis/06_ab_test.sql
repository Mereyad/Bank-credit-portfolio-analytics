-- =====================================================================
-- 06. A/B test of the credit card cross-sell campaign (SQL part)
-- Campaign CC_CROSS_SELL_2026_03: in March 2026 active clients without a
-- credit card were randomly split 50/50. The treatment group received a push
-- notification with a personal rate, the control group received nothing.
-- Primary metric: conversion = opened a credit card within 30 days.
-- Secondary metric: spend on the new card within 30 days per client.
--
-- This file prepares the group summaries. The statistical tests
-- (z-test, confidence intervals, bootstrap, power) are done in Python:
-- src/bankanalytics/ab_test.py
-- =====================================================================

-- name: ab_group_summary
-- Group sizes, conversion and spend per client.
SELECT ab_group,
       COUNT(*)                                            AS clients,
       ROUND(100.0 * COUNT(*) / SUM(COUNT(*)) OVER (), 2)  AS share_pct,
       SUM(converted_30d::int)                             AS conversions,
       ROUND(100.0 * AVG(converted_30d::int), 2)           AS conversion_pct,
       ROUND(AVG(card_spend_30d), 0)                       AS spend_per_client,
       ROUND(AVG(card_spend_30d) FILTER (WHERE converted_30d), 0) AS spend_per_converted,
       ROUND(100.0 * AVG(push_opened::int), 1)             AS push_open_pct
FROM core.ab_campaign
GROUP BY ab_group
ORDER BY ab_group;

-- name: ab_segment_summary
-- The same by client segment: is the effect the same for Mass, Affluent and Premium?
SELECT segment,
       COUNT(*) FILTER (WHERE ab_group = 'control')                                    AS control_clients,
       COUNT(*) FILTER (WHERE ab_group = 'treatment')                                  AS treatment_clients,
       ROUND(100.0 * AVG(converted_30d::int) FILTER (WHERE ab_group = 'control'), 2)   AS control_conversion_pct,
       ROUND(100.0 * AVG(converted_30d::int) FILTER (WHERE ab_group = 'treatment'), 2) AS treatment_conversion_pct,
       ROUND(100.0 * (AVG(converted_30d::int) FILTER (WHERE ab_group = 'treatment')
                    - AVG(converted_30d::int) FILTER (WHERE ab_group = 'control')), 2) AS uplift_pp
FROM core.ab_campaign
GROUP BY segment
ORDER BY COUNT(*) DESC;

-- name: ab_balance_check
-- Randomization check: client characteristics must be similar in both groups.
SELECT a.ab_group,
       ROUND(AVG(DATE_PART('year', AGE(DATE '2026-03-01', c.birth_date)))::numeric, 1) AS avg_age,
       ROUND(PERCENTILE_CONT(0.5) WITHIN GROUP (ORDER BY c.monthly_income)::numeric)    AS median_income,
       ROUND(AVG(c.bureau_score), 1)                                                    AS avg_bureau_score,
       ROUND(100.0 * AVG(c.is_salary_client::int), 1)                                   AS salary_client_pct,
       ROUND(100.0 * AVG(c.has_deposit::int), 1)                                        AS has_deposit_pct,
       ROUND(100.0 * AVG((a.segment = 'Mass')::int), 1)                                 AS mass_pct
FROM core.ab_campaign a
JOIN core.clients c USING (client_id)
GROUP BY a.ab_group
ORDER BY a.ab_group;
