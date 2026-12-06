-- =====================================================================
-- 04. RFM segmentation
-- Business questions: which clients are the most valuable, which valuable
-- clients are leaving, and whom should the bank retain first?
--
-- RFM metrics (report date 2026-06-30, purchases only, refunds netted out):
--   Recency   = days since the last purchase (lower is better)
--   Frequency = number of purchases in the last 24 months
--   Monetary  = net purchase amount in the last 24 months, RUB
-- Scores 1..5 (5 = best):
--   R uses business thresholds: <=30 days = 5, 31-60 = 4, 61-120 = 3, 121-240 = 2, >240 = 1
--   F and M use quintiles (NTILE(5)) among clients with purchases in the window.
-- Clients with no purchases in the last 24 months get R = F = M = 1 ("Lost").
--
-- Segments (classic R x FM grid):
--   Champions           R 5,   FM >= 4   bought recently, often, a lot
--   Loyal               R 3-4, FM >= 4   high value, slightly less recent
--   Potential Loyalists R 4-5, FM 2-3    recent, medium value: can be grown
--   New / Promising     R 5,   FM = 1    very recent, low value yet
--   Need Attention      R 3,   FM 2-3    average on everything
--   At Risk             R 2,   FM >= 3   valuable but slipping away
--   Can't Lose Them     R 1,   FM >= 4   top value, but no recent activity
--   Hibernating         R 1-2, FM 2 or R 1, FM 3   medium/low value and inactive
--   Lost                everything else: no purchases for 2 years or inactive with the lowest value
--
-- The script builds mart.client_rfm (reused by the dashboards) and then
-- runs the analytical queries.
-- =====================================================================

DROP TABLE IF EXISTS mart.client_rfm CASCADE;

CREATE TABLE mart.client_rfm AS
WITH purchases AS (
    SELECT client_id,
           MAX(txn_datetime) FILTER (WHERE txn_type = 'Purchase')                       AS last_purchase,
           COUNT(*) FILTER (WHERE txn_type = 'Purchase'
                              AND txn_datetime >= DATE '2024-07-01')                    AS frequency_24m,
           SUM(amount) FILTER (WHERE txn_type IN ('Purchase', 'Refund')
                                 AND txn_datetime >= DATE '2024-07-01')                 AS monetary_24m
    FROM core.card_transactions
    GROUP BY client_id
),
base AS (
    -- every client registered at least 3 months before the report date
    SELECT c.client_id,
           DATE '2026-06-30' - COALESCE(p.last_purchase::date, c.registration_date)    AS recency_days,
           COALESCE(p.frequency_24m, 0)                                                AS frequency_24m,
           GREATEST(COALESCE(p.monetary_24m, 0), 0)                                    AS monetary_24m
    FROM core.clients c
    LEFT JOIN purchases p USING (client_id)
    WHERE c.registration_date <= DATE '2026-03-31'
),
active AS (
    -- F and M quintiles are computed only among clients with purchases in the window
    SELECT client_id,
           NTILE(5) OVER (ORDER BY frequency_24m) AS f_score,
           NTILE(5) OVER (ORDER BY monetary_24m)  AS m_score
    FROM base
    WHERE frequency_24m > 0
),
final AS (
    SELECT b.client_id, b.recency_days, b.frequency_24m, b.monetary_24m,
           CASE WHEN b.frequency_24m = 0      THEN 1
                WHEN b.recency_days <= 30     THEN 5
                WHEN b.recency_days <= 60     THEN 4
                WHEN b.recency_days <= 120    THEN 3
                WHEN b.recency_days <= 240    THEN 2
                ELSE 1 END                                  AS r_score,
           COALESCE(a.f_score, 1)                           AS f_score,
           COALESCE(a.m_score, 1)                           AS m_score,
           ROUND((COALESCE(a.f_score, 1) + COALESCE(a.m_score, 1)) / 2.0)::int AS fm_score
    FROM base b
    LEFT JOIN active a USING (client_id)
)
SELECT client_id, recency_days, frequency_24m, ROUND(monetary_24m, 2) AS monetary_24m,
       r_score, f_score, m_score,
       r_score::text || f_score::text || m_score::text AS rfm_code,
       CASE
           WHEN r_score = 5 AND fm_score >= 4             THEN 'Champions'
           WHEN r_score IN (3, 4) AND fm_score >= 4       THEN 'Loyal'
           WHEN r_score IN (4, 5) AND fm_score IN (2, 3)  THEN 'Potential Loyalists'
           WHEN r_score = 5 AND fm_score = 1              THEN 'New / Promising'
           WHEN r_score = 3 AND fm_score IN (2, 3)        THEN 'Need Attention'
           WHEN r_score = 2 AND fm_score >= 3             THEN 'At Risk'
           WHEN r_score = 1 AND fm_score >= 4             THEN 'Can''t Lose Them'
           WHEN r_score IN (1, 2) AND fm_score = 2        THEN 'Hibernating'
           WHEN r_score = 1 AND fm_score = 3              THEN 'Hibernating'
           ELSE 'Lost'
       END AS rfm_segment
FROM final;

ALTER TABLE mart.client_rfm ADD PRIMARY KEY (client_id);
COMMENT ON TABLE mart.client_rfm IS 'RFM scores and segment for every client, as of 2026-06-30';

-- name: rfm_score_thresholds
-- Quintile boundaries: what each score means in days, purchases and rubles.
SELECT 'R' AS metric, r_score AS score, MIN(recency_days) AS min_value, MAX(recency_days) AS max_value, COUNT(*) AS clients
FROM mart.client_rfm GROUP BY r_score
UNION ALL
SELECT 'F', f_score, MIN(frequency_24m), MAX(frequency_24m), COUNT(*)
FROM mart.client_rfm GROUP BY f_score
UNION ALL
SELECT 'M', m_score, MIN(monetary_24m), MAX(monetary_24m), COUNT(*)
FROM mart.client_rfm GROUP BY m_score
ORDER BY metric, score;

-- name: rfm_segments
-- Segment size, share of clients, share of card turnover and average profile.
SELECT rfm_segment,
       COUNT(*)                                                         AS clients,
       ROUND(100.0 * COUNT(*) / SUM(COUNT(*)) OVER (), 1)               AS share_of_clients_pct,
       ROUND(100.0 * SUM(monetary_24m) / SUM(SUM(monetary_24m)) OVER (), 1) AS share_of_turnover_pct,
       ROUND(AVG(recency_days))                                         AS avg_recency_days,
       ROUND(AVG(frequency_24m), 1)                                     AS avg_purchases_24m,
       ROUND(AVG(monetary_24m))                                         AS avg_turnover_24m
FROM mart.client_rfm
GROUP BY rfm_segment
ORDER BY avg_turnover_24m DESC;

-- name: rfm_segment_profile
-- Who is in each segment: income, bank segment, salary / deposit / loan holding.
SELECT r.rfm_segment,
       COUNT(*)                                                          AS clients,
       ROUND(PERCENTILE_CONT(0.5) WITHIN GROUP (ORDER BY c.monthly_income)::numeric) AS median_income,
       ROUND(100.0 * AVG((c.segment <> 'Mass')::int), 1)                  AS affluent_or_premium_pct,
       ROUND(100.0 * AVG(c.is_salary_client::int), 1)                     AS salary_client_pct,
       ROUND(100.0 * AVG(c.has_deposit::int), 1)                          AS has_deposit_pct,
       ROUND(100.0 * AVG((EXISTS (SELECT 1 FROM core.loans l
                                   WHERE l.client_id = c.client_id
                                     AND l.status IN ('Active', 'Delinquent', 'Default (90+)')))::int), 1) AS has_active_loan_pct
FROM mart.client_rfm r
JOIN core.clients c USING (client_id)
GROUP BY r.rfm_segment
ORDER BY median_income DESC;

-- name: rfm_by_channel
-- RFM mix by acquisition channel: share of each segment within a channel (pivot).
SELECT c.acquisition_channel,
       COUNT(*)                                                                            AS clients,
       ROUND(100.0 * AVG((r.rfm_segment = 'Champions')::int), 1)                           AS champions_pct,
       ROUND(100.0 * AVG((r.rfm_segment = 'Loyal')::int), 1)                               AS loyal_pct,
       ROUND(100.0 * AVG((r.rfm_segment IN ('At Risk', 'Can''t Lose Them'))::int), 1)      AS at_risk_pct,
       ROUND(100.0 * AVG((r.rfm_segment IN ('Hibernating', 'Lost'))::int), 1)              AS lost_or_hibernating_pct
FROM mart.client_rfm r
JOIN core.clients c USING (client_id)
GROUP BY c.acquisition_channel
ORDER BY champions_pct DESC;

-- name: rfm_credit_risk
-- Card activity vs credit quality: do inactive clients also repay worse?
-- Default = loan ever reached 90+ days past due.
SELECT r.rfm_segment,
       COUNT(l.loan_id)                                                     AS loans,
       ROUND(100.0 * AVG((l.first_default_mob IS NOT NULL)::int), 1)        AS default_rate_pct
FROM mart.client_rfm r
JOIN core.loans l USING (client_id)
GROUP BY r.rfm_segment
ORDER BY default_rate_pct DESC;

-- name: rfm_retention_targets
-- Retention priority list: valuable clients who are slipping away.
-- Ranked by 24-month turnover inside each segment.
WITH targets AS (
    SELECT r.*, c.segment AS bank_segment, c.acquisition_channel, c.has_deposit, c.is_salary_client,
           ROW_NUMBER() OVER (PARTITION BY r.rfm_segment ORDER BY r.monetary_24m DESC) AS rank_in_segment
    FROM mart.client_rfm r
    JOIN core.clients c USING (client_id)
    WHERE r.rfm_segment IN ('At Risk', 'Can''t Lose Them')
)
SELECT rfm_segment,
       COUNT(*)                                       AS clients,
       ROUND(SUM(monetary_24m) / 1e6, 1)              AS turnover_24m_mln,
       ROUND(AVG(recency_days))                       AS avg_recency_days,
       ROUND(100.0 * AVG((bank_segment <> 'Mass')::int), 1) AS affluent_or_premium_pct,
       ROUND(SUM(monetary_24m) FILTER (WHERE rank_in_segment <= 500) / 1e6, 1) AS top500_turnover_mln
FROM targets
GROUP BY rfm_segment;

-- name: rfm_target_list_top100
-- Top-100 clients to call first: highest turnover among At Risk / Can't Lose Them.
SELECT r.client_id, r.rfm_segment, r.rfm_code, r.recency_days, r.frequency_24m, r.monetary_24m,
       c.segment AS bank_segment, c.acquisition_channel
FROM mart.client_rfm r
JOIN core.clients c USING (client_id)
WHERE r.rfm_segment IN ('At Risk', 'Can''t Lose Them')
ORDER BY r.monetary_24m DESC
LIMIT 100;
