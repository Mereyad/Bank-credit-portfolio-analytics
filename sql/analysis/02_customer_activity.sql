-- =====================================================================
-- 02. Card activity and customer value
-- Business questions: how active are clients, which clients bring the most
-- card turnover, what do different segments spend on?
-- Techniques: window functions LAG, AVG OVER (moving average), RANK,
-- ROW_NUMBER, NTILE, cumulative SUM for a Pareto curve.
-- =====================================================================

-- name: monthly_active_clients
-- Monthly active clients (MAU), turnover, month-over-month change and 3-month moving average.
WITH monthly AS (
    SELECT date_trunc('month', txn_datetime)::date                AS month,
           COUNT(DISTINCT client_id)                              AS active_clients,
           SUM(amount) FILTER (WHERE txn_type = 'Purchase')        AS purchase_turnover
    FROM core.card_transactions
    GROUP BY 1
)
SELECT month,
       active_clients,
       ROUND(purchase_turnover / 1e6, 2)                                       AS purchase_turnover_mln,
       ROUND(100.0 * (active_clients - LAG(active_clients) OVER w)
             / LAG(active_clients) OVER w, 1)                                  AS mau_mom_pct,
       ROUND(AVG(active_clients) OVER (w ROWS BETWEEN 2 PRECEDING AND CURRENT ROW), 0) AS mau_3m_avg
FROM monthly
WINDOW w AS (ORDER BY month)
ORDER BY month;

-- name: top_categories_by_segment
-- Top-3 spending categories in each segment (RANK inside a partition).
WITH spend AS (
    SELECT c.segment, t.mcc_category, SUM(t.amount) AS turnover
    FROM core.card_transactions t
    JOIN core.clients c USING (client_id)
    WHERE t.txn_type = 'Purchase'
    GROUP BY c.segment, t.mcc_category
),
ranked AS (
    SELECT *,
           RANK() OVER (PARTITION BY segment ORDER BY turnover DESC)                 AS rnk,
           ROUND(100.0 * turnover / SUM(turnover) OVER (PARTITION BY segment), 1)    AS share_pct
    FROM spend
)
SELECT segment, rnk, mcc_category, ROUND(turnover / 1e6, 1) AS turnover_mln, share_pct
FROM ranked
WHERE rnk <= 3
ORDER BY segment, rnk;

-- name: pareto_turnover
-- Pareto check: what share of card turnover comes from the top 10% / 20% of clients?
-- NTILE(10) splits clients into deciles by turnover over the last 12 months.
WITH client_turnover AS (
    SELECT client_id, SUM(amount) AS turnover
    FROM core.card_transactions
    WHERE txn_type = 'Purchase'
      AND txn_datetime >= DATE '2025-07-01'
    GROUP BY client_id
),
deciles AS (
    SELECT client_id, turnover, NTILE(10) OVER (ORDER BY turnover DESC) AS decile
    FROM client_turnover
)
SELECT decile,
       COUNT(*)                                                                   AS clients,
       ROUND(SUM(turnover) / 1e6, 1)                                              AS turnover_mln,
       ROUND(100.0 * SUM(turnover) / SUM(SUM(turnover)) OVER (), 1)               AS share_pct,
       ROUND(100.0 * SUM(SUM(turnover)) OVER (ORDER BY decile)
             / SUM(SUM(turnover)) OVER (), 1)                                     AS cumulative_share_pct
FROM deciles
GROUP BY decile
ORDER BY decile;

-- name: client_last_activity
-- Days since last card transaction at the report date (2026-06-30), by segment.
-- ROW_NUMBER picks each client's latest transaction.
WITH last_txn AS (
    SELECT client_id, txn_datetime,
           ROW_NUMBER() OVER (PARTITION BY client_id ORDER BY txn_datetime DESC) AS rn
    FROM core.card_transactions
)
SELECT c.segment,
       COUNT(*)                                                                    AS clients,
       ROUND(100.0 * AVG((DATE '2026-06-30' - l.txn_datetime::date <= 30)::int), 1)  AS active_30d_pct,
       ROUND(100.0 * AVG((DATE '2026-06-30' - l.txn_datetime::date > 90)::int), 1)   AS inactive_90d_pct,
       PERCENTILE_CONT(0.5) WITHIN GROUP (ORDER BY DATE '2026-06-30' - l.txn_datetime::date) AS median_days_since_last
FROM core.clients c
JOIN last_txn l ON l.client_id = c.client_id AND l.rn = 1
GROUP BY c.segment
ORDER BY active_30d_pct DESC;

-- name: repeat_borrowing
-- Repeat borrowing: how soon after the first loan do clients take the next one?
-- LEAD finds the next loan of the same client.
WITH ordered AS (
    SELECT client_id, loan_id, product_type, issue_date,
           ROW_NUMBER() OVER (PARTITION BY client_id ORDER BY issue_date, loan_id) AS loan_no,
           LEAD(issue_date) OVER (PARTITION BY client_id ORDER BY issue_date, loan_id) AS next_issue_date
    FROM core.loans
)
SELECT product_type                                                     AS first_product,
       COUNT(*)                                                         AS first_loans,
       ROUND(100.0 * AVG((next_issue_date IS NOT NULL)::int), 1)        AS took_another_loan_pct,
       ROUND(100.0 * AVG(COALESCE(next_issue_date - issue_date <= 365, FALSE)::int), 1) AS another_within_12m_pct,
       PERCENTILE_CONT(0.5) WITHIN GROUP (ORDER BY next_issue_date - issue_date) AS median_days_to_next
FROM ordered
WHERE loan_no = 1
  AND issue_date <= DATE '2025-06-30'        -- at least 12 months of history
GROUP BY product_type
ORDER BY took_another_loan_pct DESC;
