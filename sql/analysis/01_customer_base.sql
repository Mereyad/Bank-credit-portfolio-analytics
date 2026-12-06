-- =====================================================================
-- 01. Customer base overview
-- Business questions: who are our clients, how is the base growing,
-- which acquisition channels bring the most clients and borrowers?
-- Techniques: JOIN, LEFT JOIN, GROUP BY, CASE, FILTER, window SUM / share of total.
-- Each query starts with "-- name: <id>" and the runner saves its result to
-- reports/sql_results/<id>.csv.
-- =====================================================================

-- name: base_by_segment
-- Client profile by segment: size, share of base, age, income, deposits, credit penetration.
WITH client_loans AS (
    SELECT client_id, COUNT(*) AS n_loans
    FROM core.loans
    GROUP BY client_id
)
SELECT c.segment,
       COUNT(*)                                                    AS clients,
       ROUND(100.0 * COUNT(*) / SUM(COUNT(*)) OVER (), 1)          AS share_of_base_pct,
       ROUND(AVG(DATE_PART('year', AGE(DATE '2026-06-30', c.birth_date)))::numeric, 1) AS avg_age,
       ROUND(PERCENTILE_CONT(0.5) WITHIN GROUP (ORDER BY c.monthly_income)::numeric, 0) AS median_income,
       ROUND(100.0 * AVG(c.has_deposit::int), 1)                   AS with_deposit_pct,
       ROUND(100.0 * COUNT(cl.client_id) / COUNT(*), 1)            AS borrowers_pct,
       ROUND(AVG(COALESCE(cl.n_loans, 0)), 2)                      AS avg_loans_per_client
FROM core.clients c
LEFT JOIN client_loans cl USING (client_id)
GROUP BY c.segment
ORDER BY median_income;

-- name: base_by_federal_district
-- Geography: clients, income and loan portfolio by federal district (JOIN to the region dictionary).
SELECT r.federal_district,
       COUNT(DISTINCT c.client_id)                                  AS clients,
       ROUND(100.0 * COUNT(DISTINCT c.client_id)
             / SUM(COUNT(DISTINCT c.client_id)) OVER (), 1)          AS share_of_base_pct,
       ROUND(PERCENTILE_CONT(0.5) WITHIN GROUP (ORDER BY c.monthly_income)::numeric, 0) AS median_income,
       COUNT(l.loan_id)                                             AS loans_issued,
       ROUND(SUM(l.amount) / 1e6, 1)                                AS issued_amount_mln_rub
FROM core.clients c
JOIN core.dim_region r USING (region_id)
LEFT JOIN core.loans l USING (client_id)
GROUP BY r.federal_district
ORDER BY clients DESC;

-- name: base_growth_by_year
-- Base growth: new clients per year, running total and year-over-year growth (LAG).
WITH yearly AS (
    SELECT EXTRACT(YEAR FROM registration_date)::int AS year,
           COUNT(*)                                   AS new_clients
    FROM core.clients
    GROUP BY 1
)
SELECT year,
       new_clients,
       SUM(new_clients) OVER (ORDER BY year)                         AS total_clients,
       ROUND(100.0 * (new_clients - LAG(new_clients) OVER (ORDER BY year))
             / LAG(new_clients) OVER (ORDER BY year), 1)             AS yoy_growth_pct,
       year = 2026                                               AS partial_year   -- 2026: January-June only
FROM yearly
ORDER BY year;

-- name: channel_funnel
-- Acquisition channel funnel: client -> applied -> approved -> got a loan.
-- Shows which channels bring clients that actually borrow.
SELECT c.acquisition_channel,
       COUNT(DISTINCT c.client_id)                                          AS clients,
       COUNT(DISTINCT a.client_id)                                          AS applied,
       COUNT(DISTINCT a.client_id) FILTER (WHERE a.decision = 'Approved')   AS approved,
       COUNT(DISTINCT a.client_id) FILTER (WHERE a.is_issued)               AS borrowers,
       ROUND(100.0 * COUNT(DISTINCT a.client_id) / COUNT(DISTINCT c.client_id), 1) AS apply_rate_pct,
       ROUND(100.0 * COUNT(*) FILTER (WHERE a.decision = 'Approved')
             / NULLIF(COUNT(a.application_id), 0), 1)                       AS approval_rate_pct,
       ROUND(100.0 * COUNT(DISTINCT a.client_id) FILTER (WHERE a.is_issued)
             / COUNT(DISTINCT c.client_id), 1)                              AS client_to_borrower_pct
FROM core.clients c
LEFT JOIN core.applications a USING (client_id)
GROUP BY c.acquisition_channel
ORDER BY client_to_borrower_pct DESC;

-- name: approval_by_product_year
-- Credit policy over time: approval rate by product and year.
-- Expected: tightening after the 2022 shock.
SELECT product_type,
       EXTRACT(YEAR FROM application_date)::int                     AS year,
       COUNT(*)                                                     AS applications,
       ROUND(100.0 * AVG((decision = 'Approved')::int), 1)          AS approval_rate_pct,
       ROUND(AVG(interest_rate), 1)                                 AS avg_rate_pct
FROM core.applications
GROUP BY product_type, year
ORDER BY product_type, year;

-- name: reject_reasons
-- Top reasons for rejection and their share within each product (window share of partition).
SELECT product_type,
       reject_reason,
       COUNT(*)                                                     AS rejections,
       ROUND(100.0 * COUNT(*) / SUM(COUNT(*)) OVER (PARTITION BY product_type), 1) AS share_in_product_pct
FROM core.applications
WHERE decision = 'Rejected'
GROUP BY product_type, reject_reason
ORDER BY product_type, rejections DESC;
