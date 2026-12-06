-- =====================================================================
-- 05. Delinquency and credit portfolio quality
-- Business questions: how good is the portfolio, where is delinquency
-- highest (segment, region, product, channel, loan amount), how does risk
-- depend on income, debt burden and bureau score, and which borrower groups
-- produce disproportionately many defaults?
--
-- Two views of risk are used:
--   1. Portfolio view (stock): balances by days past due (DPD) at the report
--      date 2026-06-30, and the NPL ratio = 90+ DPD balance / total balance.
--   2. Origination view (flow): the "bad rate" = share of loans that reached
--      90+ DPD within the first 12 months on book (bad_12m). Only loans issued
--      on or before 2025-06-30 are used, so every loan has 12 months of history.
--      This removes the bias where older loans simply had more time to default.
--
-- The script builds two marts (reused by the dashboards):
--   mart.loan_risk_base  one row per loan with borrower attributes and bad_12m
--   mart.vintage_curves  cumulative 90+ default rate by issue quarter and month on book
-- =====================================================================

DROP TABLE IF EXISTS mart.vintage_curves CASCADE;
DROP TABLE IF EXISTS mart.loan_risk_base CASCADE;

-- ---------- mart.loan_risk_base ---------------------------------------
CREATE TABLE mart.loan_risk_base AS
SELECT l.loan_id,
       l.client_id,
       l.product_type,
       l.issue_date,
       date_trunc('quarter', l.issue_date)::date                    AS issue_quarter,
       EXTRACT(YEAR FROM l.issue_date)::int                         AS issue_year,
       l.amount,
       l.interest_rate,
       l.status,
       c.segment                                                    AS bank_segment,
       r.region_name                                                AS region,
       r.federal_district,
       c.acquisition_channel,
       c.employment_type,
       c.is_salary_client,
       a.monthly_income,
       a.dti,
       a.bureau_score,
       a.age_at_application,
       a.bki_delinquencies_24m,
       rfm.rfm_segment,
       -- bands used in the analysis
       CASE WHEN a.bureau_score < 550 THEN '1. <550'
            WHEN a.bureau_score < 600 THEN '2. 550-599'
            WHEN a.bureau_score < 650 THEN '3. 600-649'
            WHEN a.bureau_score < 700 THEN '4. 650-699'
            WHEN a.bureau_score < 750 THEN '5. 700-749'
            ELSE '6. 750+' END                                      AS score_band,
       CASE WHEN a.dti < 0.2 THEN '1. <20%'
            WHEN a.dti < 0.35 THEN '2. 20-35%'
            WHEN a.dti < 0.5 THEN '3. 35-50%'
            WHEN a.dti < 0.65 THEN '4. 50-65%'
            ELSE '5. 65%+' END                                      AS dti_band,
       CASE WHEN a.monthly_income < 40000 THEN '1. <40K'
            WHEN a.monthly_income < 70000 THEN '2. 40-70K'
            WHEN a.monthly_income < 110000 THEN '3. 70-110K'
            WHEN a.monthly_income < 250000 THEN '4. 110-250K'
            ELSE '5. 250K+' END                                     AS income_band,
       CASE WHEN a.age_at_application < 25 THEN '1. 18-24'
            WHEN a.age_at_application < 35 THEN '2. 25-34'
            WHEN a.age_at_application < 45 THEN '3. 35-44'
            WHEN a.age_at_application < 55 THEN '4. 45-54'
            WHEN a.age_at_application < 65 THEN '5. 55-64'
            ELSE '6. 65+' END                                       AS age_band,
       -- amount quintile inside the product (a 300K loan is large for POS, small for a mortgage)
       NTILE(5) OVER (PARTITION BY l.product_type ORDER BY l.amount) AS amount_quintile_in_product,
       l.first_default_mob IS NOT NULL                              AS ever_default,
       l.issue_date <= DATE '2025-06-30'                            AS has_12m_history,
       COALESCE(l.first_default_mob <= 12, FALSE)                   AS bad_12m,
       l.writeoff_amount,
       l.recovered_amount
FROM core.loans l
JOIN core.applications a USING (application_id)
JOIN core.clients c ON c.client_id = l.client_id
JOIN core.dim_region r ON r.region_id = c.region_id
LEFT JOIN mart.client_rfm rfm ON rfm.client_id = l.client_id;

ALTER TABLE mart.loan_risk_base ADD PRIMARY KEY (loan_id);
COMMENT ON TABLE mart.loan_risk_base IS 'One row per loan: borrower attributes, risk bands and the bad_12m flag (90+ DPD within 12 months)';

-- ---------- mart.vintage_curves ---------------------------------------
-- Share of loans of each issue quarter that have reached 90+ DPD by month on book N.
CREATE TABLE mart.vintage_curves AS
WITH vintages AS (
    SELECT issue_quarter, COUNT(*) AS loans
    FROM mart.loan_risk_base
    GROUP BY issue_quarter
),
first_default AS (
    SELECT b.issue_quarter, l.first_default_mob AS mob, COUNT(*) AS new_defaults
    FROM mart.loan_risk_base b
    JOIN core.loans l USING (loan_id)
    WHERE l.first_default_mob IS NOT NULL
    GROUP BY 1, 2
),
observed AS (
    -- months on book that every loan of the vintage could have reached by the report date
    SELECT v.issue_quarter, v.loans, mob
    FROM vintages v
    CROSS JOIN generate_series(1, 36) AS mob
    WHERE (v.issue_quarter + INTERVAL '3 months' - INTERVAL '1 day')
          + (mob || ' months')::interval <= DATE '2026-06-30'
)
SELECT o.issue_quarter,
       o.mob,
       o.loans,
       SUM(COALESCE(f.new_defaults, 0)) OVER (PARTITION BY o.issue_quarter ORDER BY o.mob) AS cumulative_defaults,
       ROUND(SUM(COALESCE(f.new_defaults, 0)) OVER (PARTITION BY o.issue_quarter ORDER BY o.mob)::numeric
             / o.loans, 4)                                                                  AS cumulative_default_rate
FROM observed o
LEFT JOIN first_default f USING (issue_quarter, mob);

ALTER TABLE mart.vintage_curves ADD PRIMARY KEY (issue_quarter, mob);

-- name: portfolio_dpd_structure
-- Portfolio at the report date: outstanding balance by product and DPD bucket, NPL ratio.
-- ROLLUP adds a "Total" row.
WITH snap AS (
    SELECT l.product_type, s.dpd_bucket, s.outstanding_principal
    FROM core.loan_snapshots s
    JOIN core.loans l USING (loan_id)
    WHERE s.report_month = DATE '2026-06-30'
      AND s.outstanding_principal > 0
)
SELECT COALESCE(product_type, 'Total')                                                      AS product_type,
       COUNT(*)                                                                             AS active_loans,
       ROUND(SUM(outstanding_principal) / 1e6, 1)                                           AS balance_mln,
       ROUND(100.0 * SUM(outstanding_principal) / (SELECT SUM(outstanding_principal) FROM snap), 1) AS share_of_portfolio_pct,
       ROUND(100.0 * COALESCE(SUM(outstanding_principal) FILTER (WHERE dpd_bucket = '0'), 0)     / SUM(outstanding_principal), 1) AS current_pct,
       ROUND(100.0 * COALESCE(SUM(outstanding_principal) FILTER (WHERE dpd_bucket = '1-30'), 0)  / SUM(outstanding_principal), 1) AS dpd_1_30_pct,
       ROUND(100.0 * COALESCE(SUM(outstanding_principal) FILTER (WHERE dpd_bucket = '31-60'), 0) / SUM(outstanding_principal), 1) AS dpd_31_60_pct,
       ROUND(100.0 * COALESCE(SUM(outstanding_principal) FILTER (WHERE dpd_bucket = '61-90'), 0) / SUM(outstanding_principal), 1) AS dpd_61_90_pct,
       ROUND(100.0 * COALESCE(SUM(outstanding_principal) FILTER (WHERE dpd_bucket = '90+'), 0)   / SUM(outstanding_principal), 1) AS npl_90_pct
FROM snap
GROUP BY ROLLUP (product_type)
ORDER BY product_type = 'Total', npl_90_pct DESC;

-- name: npl_trend
-- NPL ratio over time (end of each quarter), total and for the riskiest products.
SELECT s.report_month,
       ROUND(SUM(s.outstanding_principal) / 1e6, 1)                                         AS portfolio_mln,
       ROUND(100.0 * SUM(s.outstanding_principal) FILTER (WHERE s.dpd > 90)
             / SUM(s.outstanding_principal), 2)                                             AS npl_pct,
       ROUND(100.0 * SUM(s.outstanding_principal) FILTER (WHERE s.dpd > 30)
             / SUM(s.outstanding_principal), 2)                                             AS dpd30_plus_pct,
       ROUND(100.0 * SUM(s.outstanding_principal) FILTER (WHERE s.dpd > 90 AND l.product_type = 'POS loan')
             / NULLIF(SUM(s.outstanding_principal) FILTER (WHERE l.product_type = 'POS loan'), 0), 2) AS npl_pos_pct,
       ROUND(100.0 * SUM(s.outstanding_principal) FILTER (WHERE s.dpd > 90 AND l.product_type = 'Consumer loan')
             / NULLIF(SUM(s.outstanding_principal) FILTER (WHERE l.product_type = 'Consumer loan'), 0), 2) AS npl_consumer_pct
FROM core.loan_snapshots s
JOIN core.loans l USING (loan_id)
WHERE EXTRACT(MONTH FROM s.report_month) IN (3, 6, 9, 12)
  AND s.report_month >= DATE '2019-12-31'
GROUP BY s.report_month
ORDER BY s.report_month;

-- name: roll_rates
-- Roll-rate matrix: where do loans in each DPD bucket move next month?
-- LEAD() takes the same loan's state one month later. Transitions from the last 12 months.
WITH transitions AS (
    SELECT loan_id, report_month, dpd_bucket, is_written_off,
           LEAD(dpd_bucket)     OVER w AS next_bucket,
           LEAD(is_written_off) OVER w AS next_written_off
    FROM core.loan_snapshots
    WINDOW w AS (PARTITION BY loan_id ORDER BY report_month)
),
recent AS (
    SELECT dpd_bucket,
           CASE WHEN next_written_off   THEN 'Written off'
                WHEN next_bucket IS NULL THEN 'Closed'
                ELSE next_bucket END AS next_state
    FROM transitions
    WHERE report_month BETWEEN DATE '2025-06-30' AND DATE '2026-05-31'
      AND NOT is_written_off
)
SELECT dpd_bucket                                                                     AS from_bucket,
       COUNT(*)                                                                       AS loan_months,
       ROUND(100.0 * AVG((next_state = '0')::int), 1)                                 AS to_current_pct,
       ROUND(100.0 * AVG((next_state = '1-30')::int), 1)                              AS to_1_30_pct,
       ROUND(100.0 * AVG((next_state = '31-60')::int), 1)                             AS to_31_60_pct,
       ROUND(100.0 * AVG((next_state = '61-90')::int), 1)                             AS to_61_90_pct,
       ROUND(100.0 * AVG((next_state = '90+')::int), 1)                               AS to_90_plus_pct,
       ROUND(100.0 * AVG((next_state = 'Written off')::int), 1)                       AS to_written_off_pct,
       ROUND(100.0 * AVG((next_state = 'Closed')::int), 1)                            AS to_closed_pct
FROM recent
GROUP BY dpd_bucket
ORDER BY CASE dpd_bucket WHEN '0' THEN 0 WHEN '1-30' THEN 1 WHEN '31-60' THEN 2 WHEN '61-90' THEN 3 ELSE 4 END;

-- name: vintage_by_year
-- Vintage analysis: cumulative 90+ default rate at 6, 12, 18 and 24 months on book,
-- by issue year (averaged over the quarters of the year, weighted by loans).
SELECT EXTRACT(YEAR FROM issue_quarter)::int                                                   AS issue_year,
       SUM(loans) FILTER (WHERE mob = 6)                                                       AS loans,
       ROUND(100.0 * SUM(cumulative_defaults) FILTER (WHERE mob = 6)  / SUM(loans) FILTER (WHERE mob = 6), 2)  AS mob6_pct,
       ROUND(100.0 * SUM(cumulative_defaults) FILTER (WHERE mob = 12) / SUM(loans) FILTER (WHERE mob = 12), 2) AS mob12_pct,
       ROUND(100.0 * SUM(cumulative_defaults) FILTER (WHERE mob = 18) / SUM(loans) FILTER (WHERE mob = 18), 2) AS mob18_pct,
       ROUND(100.0 * SUM(cumulative_defaults) FILTER (WHERE mob = 24) / SUM(loans) FILTER (WHERE mob = 24), 2) AS mob24_pct
FROM mart.vintage_curves
GROUP BY 1
HAVING SUM(loans) FILTER (WHERE mob = 6) IS NOT NULL     -- 2026 loans have not reached 6 months yet
ORDER BY 1;

-- name: vintage_curves_by_year
-- Data for the vintage chart: cumulative default rate by issue year and month on book (up to 24).
-- A month is shown only if every quarter of that year has already reached it.
WITH max_mob AS (
    SELECT EXTRACT(YEAR FROM issue_quarter)::int AS issue_year, MIN(max_mob) AS observed_mob
    FROM (SELECT issue_quarter, MAX(mob) AS max_mob FROM mart.vintage_curves GROUP BY issue_quarter) q
    GROUP BY 1
)
SELECT EXTRACT(YEAR FROM v.issue_quarter)::int                       AS issue_year,
       v.mob,
       ROUND(100.0 * SUM(v.cumulative_defaults) / SUM(v.loans), 2)   AS cumulative_default_pct
FROM mart.vintage_curves v
JOIN max_mob m ON m.issue_year = EXTRACT(YEAR FROM v.issue_quarter)::int
WHERE v.mob <= LEAST(24, m.observed_mob)
  AND m.observed_mob >= 6                     -- skip years with less than 6 months of history
GROUP BY 1, 2
ORDER BY 1, 2;

-- name: bad_rate_by_product
-- 12-month bad rate by product, with the average rate and loan size.
SELECT product_type,
       COUNT(*)                                            AS loans,
       ROUND(AVG(amount))                                  AS avg_amount,
       ROUND(AVG(interest_rate), 1)                        AS avg_rate_pct,
       ROUND(100.0 * AVG(bad_12m::int), 2)                 AS bad_rate_12m_pct
FROM mart.loan_risk_base
WHERE has_12m_history
GROUP BY product_type
ORDER BY bad_rate_12m_pct DESC;

-- name: bad_rate_by_segment_channel
-- Bad rate by bank segment and acquisition channel (pivot), plus the total.
SELECT COALESCE(acquisition_channel, 'All channels')                                        AS acquisition_channel,
       COUNT(*)                                                                             AS loans,
       ROUND(100.0 * AVG(bad_12m::int) FILTER (WHERE bank_segment = 'Mass'), 2)             AS mass_pct,
       ROUND(100.0 * AVG(bad_12m::int) FILTER (WHERE bank_segment = 'Affluent'), 2)         AS affluent_pct,
       ROUND(100.0 * AVG(bad_12m::int) FILTER (WHERE bank_segment = 'Premium'), 2)          AS premium_pct,
       ROUND(100.0 * AVG(bad_12m::int), 2)                                                  AS total_pct
FROM mart.loan_risk_base
WHERE has_12m_history
GROUP BY ROLLUP (acquisition_channel)
ORDER BY acquisition_channel NULLS LAST;

-- name: bad_rate_by_region
-- Bad rate by region with a ranking (DENSE_RANK) and a comparison to the bank average.
WITH by_region AS (
    SELECT federal_district, region,
           COUNT(*)                         AS loans,
           ROUND(SUM(amount) / 1e6, 1)      AS issued_mln,
           AVG(bad_12m::int)                AS bad_rate
    FROM mart.loan_risk_base
    WHERE has_12m_history
    GROUP BY federal_district, region
)
SELECT DENSE_RANK() OVER (ORDER BY bad_rate DESC)                         AS risk_rank,
       federal_district, region, loans, issued_mln,
       ROUND(100.0 * bad_rate, 2)                                         AS bad_rate_12m_pct,
       ROUND(bad_rate / (SELECT AVG(bad_12m::int) FROM mart.loan_risk_base WHERE has_12m_history), 2) AS vs_bank_average
FROM by_region
ORDER BY risk_rank;

-- name: bad_rate_by_amount
-- Does risk grow with the loan amount? Quintiles of amount inside each product
-- (1 = smallest 20% of loans of that product, 5 = largest 20%).
SELECT product_type,
       amount_quintile_in_product                                       AS amount_quintile,
       ROUND(MIN(amount))                                               AS min_amount,
       ROUND(MAX(amount))                                               AS max_amount,
       COUNT(*)                                                         AS loans,
       ROUND(100.0 * AVG(bad_12m::int), 2)                              AS bad_rate_12m_pct
FROM mart.loan_risk_base
WHERE has_12m_history
GROUP BY product_type, amount_quintile_in_product
ORDER BY product_type, amount_quintile;

-- name: bad_rate_by_risk_factors
-- Bad rate across borrower risk factors in one long table:
-- bureau score, debt-to-income, income, age, past delinquencies, employment, RFM segment.
SELECT 'Bureau score' AS factor, score_band AS band, COUNT(*) AS loans, ROUND(100.0 * AVG(bad_12m::int), 2) AS bad_rate_12m_pct
FROM mart.loan_risk_base WHERE has_12m_history GROUP BY score_band
UNION ALL
SELECT 'Debt-to-income', dti_band, COUNT(*), ROUND(100.0 * AVG(bad_12m::int), 2)
FROM mart.loan_risk_base WHERE has_12m_history GROUP BY dti_band
UNION ALL
SELECT 'Monthly income', income_band, COUNT(*), ROUND(100.0 * AVG(bad_12m::int), 2)
FROM mart.loan_risk_base WHERE has_12m_history GROUP BY income_band
UNION ALL
SELECT 'Age', age_band, COUNT(*), ROUND(100.0 * AVG(bad_12m::int), 2)
FROM mart.loan_risk_base WHERE has_12m_history GROUP BY age_band
UNION ALL
SELECT 'Bureau delinquencies (24m)', LEAST(bki_delinquencies_24m, 3)::text || CASE WHEN bki_delinquencies_24m >= 3 THEN '+' ELSE '' END,
       COUNT(*), ROUND(100.0 * AVG(bad_12m::int), 2)
FROM mart.loan_risk_base WHERE has_12m_history GROUP BY 2
UNION ALL
SELECT 'Employment', employment_type, COUNT(*), ROUND(100.0 * AVG(bad_12m::int), 2)
FROM mart.loan_risk_base WHERE has_12m_history GROUP BY employment_type
UNION ALL
SELECT 'RFM segment', rfm_segment, COUNT(*), ROUND(100.0 * AVG(bad_12m::int), 2)
FROM mart.loan_risk_base WHERE has_12m_history AND rfm_segment IS NOT NULL GROUP BY rfm_segment
ORDER BY factor, band;

-- name: default_concentration
-- Which borrower groups produce disproportionately many defaults?
-- Lift = share of all bad loans / share of all loans (1.0 = average, 2.0 = twice as risky).
-- Groups = product x score band x DTI band, at least 200 loans.
WITH groups AS (
    SELECT product_type, score_band, dti_band,
           COUNT(*)                   AS loans,
           SUM(bad_12m::int)          AS bad_loans
    FROM mart.loan_risk_base
    WHERE has_12m_history
    GROUP BY product_type, score_band, dti_band
    HAVING COUNT(*) >= 200
)
SELECT product_type, score_band, dti_band, loans, bad_loans,
       ROUND(100.0 * bad_loans / loans, 2)                                          AS bad_rate_12m_pct,
       ROUND(100.0 * loans / SUM(loans) OVER (), 2)                                 AS share_of_loans_pct,
       ROUND(100.0 * bad_loans / SUM(bad_loans) OVER (), 2)                         AS share_of_bad_pct,
       ROUND((1.0 * bad_loans / SUM(bad_loans) OVER ()) / (1.0 * loans / SUM(loans) OVER ()), 2) AS lift
FROM groups
ORDER BY lift DESC
LIMIT 15;

-- name: losses_by_product
-- Credit losses: written-off amount, recoveries and net loss rate by product (all loans since 2019).
SELECT COALESCE(product_type, 'Total') AS product_type,
       COUNT(*) FILTER (WHERE writeoff_amount > 0)                                   AS written_off_loans,
       ROUND(SUM(amount) / 1e6, 1)                                                   AS issued_mln,
       ROUND(SUM(writeoff_amount) / 1e6, 1)                                          AS written_off_mln,
       ROUND(SUM(recovered_amount) / 1e6, 1)                                         AS recovered_mln,
       ROUND(100.0 * SUM(recovered_amount) / NULLIF(SUM(writeoff_amount), 0), 1)     AS recovery_rate_pct,
       ROUND(100.0 * (SUM(writeoff_amount) - SUM(recovered_amount)) / SUM(amount), 2) AS net_loss_rate_pct
FROM mart.loan_risk_base
GROUP BY ROLLUP (product_type)
ORDER BY product_type IS NULL, net_loss_rate_pct DESC;
