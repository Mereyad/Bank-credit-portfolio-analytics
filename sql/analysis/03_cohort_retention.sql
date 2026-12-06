-- =====================================================================
-- 03. Cohort analysis and retention
-- Business questions: what share of clients stays active 1, 3, 6, 12 months
-- after joining? Is retention different by acquisition channel and segment?
-- Did it change over time?
--
-- Definitions
--   cohort        = month of registration (registration_date)
--   active client = made at least one card transaction in that month
--   month_number  = months since registration (0 = registration month)
--   retention     = active clients in month N / cohort size
-- Only fully observed months are counted (report date: 2026-06-30).
--
-- The script builds two reusable tables in the `mart` schema
-- (used later by the dashboards) and then runs the analytical queries.
-- =====================================================================

-- ---------- mart.client_monthly_activity -----------------------------
-- One row per client per month with at least one transaction.
DROP TABLE IF EXISTS mart.cohort_retention CASCADE;
DROP TABLE IF EXISTS mart.client_monthly_activity CASCADE;

CREATE TABLE mart.client_monthly_activity AS
SELECT t.client_id,
       date_trunc('month', t.txn_datetime)::date                           AS activity_month,
       COUNT(*)                                                            AS n_txn,
       SUM(t.amount) FILTER (WHERE t.txn_type = 'Purchase')                 AS purchase_amount
FROM core.card_transactions t
GROUP BY t.client_id, date_trunc('month', t.txn_datetime)::date;

ALTER TABLE mart.client_monthly_activity ADD PRIMARY KEY (client_id, activity_month);

-- ---------- mart.cohort_retention -------------------------------------
-- cohort_month x month_number -> active clients and retention rate.
CREATE TABLE mart.cohort_retention AS
WITH cohorts AS (
    SELECT client_id,
           date_trunc('month', registration_date)::date AS cohort_month,
           acquisition_channel,
           segment
    FROM core.clients
),
cohort_size AS (
    SELECT cohort_month, COUNT(*) AS cohort_clients
    FROM cohorts
    GROUP BY cohort_month
),
activity AS (
    SELECT c.cohort_month,
           (EXTRACT(YEAR FROM AGE(a.activity_month, c.cohort_month)) * 12
            + EXTRACT(MONTH FROM AGE(a.activity_month, c.cohort_month)))::int AS month_number,
           COUNT(DISTINCT a.client_id)                                         AS active_clients
    FROM cohorts c
    JOIN mart.client_monthly_activity a USING (client_id)
    WHERE a.activity_month < DATE '2026-06-01' + INTERVAL '1 month'
    GROUP BY 1, 2
)
SELECT a.cohort_month,
       a.month_number,
       s.cohort_clients,
       a.active_clients,
       ROUND(a.active_clients::numeric / s.cohort_clients, 4) AS retention_rate
FROM activity a
JOIN cohort_size s USING (cohort_month);

ALTER TABLE mart.cohort_retention ADD PRIMARY KEY (cohort_month, month_number);
COMMENT ON TABLE mart.cohort_retention IS 'Monthly cohort retention: share of cohort with a card transaction N months after registration';

-- name: cohort_retention_matrix
-- Classic retention triangle for cohorts of 2024-2025: rows = cohort, columns = month 0..12.
-- Pivot with conditional aggregation (MAX ... FILTER).
SELECT to_char(cohort_month, 'YYYY-MM') AS cohort,
       MAX(cohort_clients)              AS clients,
       MAX(retention_rate) FILTER (WHERE month_number = 0)  AS m0,
       MAX(retention_rate) FILTER (WHERE month_number = 1)  AS m1,
       MAX(retention_rate) FILTER (WHERE month_number = 2)  AS m2,
       MAX(retention_rate) FILTER (WHERE month_number = 3)  AS m3,
       MAX(retention_rate) FILTER (WHERE month_number = 4)  AS m4,
       MAX(retention_rate) FILTER (WHERE month_number = 5)  AS m5,
       MAX(retention_rate) FILTER (WHERE month_number = 6)  AS m6,
       MAX(retention_rate) FILTER (WHERE month_number = 7)  AS m7,
       MAX(retention_rate) FILTER (WHERE month_number = 8)  AS m8,
       MAX(retention_rate) FILTER (WHERE month_number = 9)  AS m9,
       MAX(retention_rate) FILTER (WHERE month_number = 10) AS m10,
       MAX(retention_rate) FILTER (WHERE month_number = 11) AS m11,
       MAX(retention_rate) FILTER (WHERE month_number = 12) AS m12
FROM mart.cohort_retention
WHERE cohort_month BETWEEN DATE '2024-01-01' AND DATE '2025-12-01'
GROUP BY cohort_month
ORDER BY cohort_month;

-- name: retention_by_cohort_year
-- Retention at months 1, 3, 6, 12, 24 by cohort year (weighted by cohort size).
-- Only cohorts that are old enough to have reached the month are included.
SELECT EXTRACT(YEAR FROM cohort_month)::int AS cohort_year,
       ROUND(100.0 * SUM(active_clients) FILTER (WHERE month_number = 1)
             / SUM(cohort_clients) FILTER (WHERE month_number = 1), 1)  AS m1_pct,
       ROUND(100.0 * SUM(active_clients) FILTER (WHERE month_number = 3)
             / SUM(cohort_clients) FILTER (WHERE month_number = 3), 1)  AS m3_pct,
       ROUND(100.0 * SUM(active_clients) FILTER (WHERE month_number = 6)
             / SUM(cohort_clients) FILTER (WHERE month_number = 6), 1)  AS m6_pct,
       ROUND(100.0 * SUM(active_clients) FILTER (WHERE month_number = 12)
             / SUM(cohort_clients) FILTER (WHERE month_number = 12), 1) AS m12_pct,
       ROUND(100.0 * SUM(active_clients) FILTER (WHERE month_number = 24)
             / SUM(cohort_clients) FILTER (WHERE month_number = 24), 1) AS m24_pct
FROM mart.cohort_retention
GROUP BY 1
ORDER BY 1;

-- name: retention_by_channel
-- Does the acquisition channel affect retention?
-- Retention is computed per client: active in month N or not, for clients
-- whose month N is already observed (registered at least N months before June 2026).
WITH base AS (
    SELECT c.client_id, c.acquisition_channel, c.is_salary_client,
           date_trunc('month', c.registration_date)::date AS cohort_month
    FROM core.clients c
),
flags AS (
    SELECT b.*,
           EXISTS (SELECT 1 FROM mart.client_monthly_activity a
                    WHERE a.client_id = b.client_id
                      AND a.activity_month = b.cohort_month + INTERVAL '3 months')  AS active_m3,
           EXISTS (SELECT 1 FROM mart.client_monthly_activity a
                    WHERE a.client_id = b.client_id
                      AND a.activity_month = b.cohort_month + INTERVAL '6 months')  AS active_m6,
           EXISTS (SELECT 1 FROM mart.client_monthly_activity a
                    WHERE a.client_id = b.client_id
                      AND a.activity_month = b.cohort_month + INTERVAL '12 months') AS active_m12
    FROM base b
)
SELECT acquisition_channel,
       COUNT(*)                                                                         AS clients,
       ROUND(100.0 * AVG(active_m3::int)  FILTER (WHERE cohort_month <= DATE '2026-03-01'), 1) AS m3_pct,
       ROUND(100.0 * AVG(active_m6::int)  FILTER (WHERE cohort_month <= DATE '2025-12-01'), 1) AS m6_pct,
       ROUND(100.0 * AVG(active_m12::int) FILTER (WHERE cohort_month <= DATE '2025-06-01'), 1) AS m12_pct
FROM flags
GROUP BY acquisition_channel
ORDER BY m12_pct DESC;

-- name: retention_by_segment_and_product
-- Retention at month 12 by segment and by product holding:
-- clients with a deposit / salary project / loan vs. card-only clients.
WITH base AS (
    SELECT c.client_id, c.segment, c.has_deposit, c.is_salary_client,
           EXISTS (SELECT 1 FROM core.loans l WHERE l.client_id = c.client_id) AS has_loan,
           date_trunc('month', c.registration_date)::date AS cohort_month
    FROM core.clients c
    WHERE c.registration_date < DATE '2025-06-01'
),
flags AS (
    SELECT b.*,
           EXISTS (SELECT 1 FROM mart.client_monthly_activity a
                    WHERE a.client_id = b.client_id
                      AND a.activity_month = b.cohort_month + INTERVAL '12 months') AS active_m12
    FROM base b
)
SELECT segment,
       CASE WHEN is_salary_client THEN 'Salary client'
            WHEN has_deposit      THEN 'Has deposit'
            WHEN has_loan         THEN 'Has loan only'
            ELSE 'Card only' END                     AS relationship,
       COUNT(*)                                      AS clients,
       ROUND(100.0 * AVG(active_m12::int), 1)        AS m12_retention_pct
FROM flags
GROUP BY 1, 2
ORDER BY segment, m12_retention_pct DESC;

-- name: churn_by_registration_year
-- Churn status at the report date: a client is "churned" if there were no
-- card transactions in the last 90 days (since 2026-04-01).
SELECT EXTRACT(YEAR FROM c.registration_date)::int                    AS registration_year,
       COUNT(*)                                                        AS clients,
       ROUND(100.0 * AVG((NOT EXISTS (
           SELECT 1 FROM mart.client_monthly_activity a
            WHERE a.client_id = c.client_id
              AND a.activity_month >= DATE '2026-04-01'))::int), 1)    AS churned_pct
FROM core.clients c
WHERE c.registration_date < DATE '2026-04-01'
GROUP BY 1
ORDER BY 1;
