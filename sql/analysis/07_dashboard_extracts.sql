-- =====================================================================
-- 07. Flat extracts for the dashboards (Streamlit and Power BI)
-- Each view is exported to dashboard/data/<name>.csv by
-- `python -m bankanalytics.export_dashboard_data`.
-- One row = one loan / client / month, so Streamlit and Power BI can filter and aggregate them.
-- =====================================================================

-- ---------- Loans: one row per loan with its status at the report date ----
CREATE OR REPLACE VIEW mart.v_dash_loans AS
SELECT b.loan_id, b.client_id, b.product_type, b.issue_date, b.issue_year, b.amount, b.interest_rate, b.status,
       b.bank_segment, b.region, b.federal_district, b.acquisition_channel, b.employment_type,
       b.score_band, b.dti_band, b.income_band, b.age_band, b.rfm_segment,
       b.has_12m_history, b.bad_12m, b.ever_default,
       b.writeoff_amount, b.recovered_amount,
       COALESCE(s.outstanding_principal, 0)       AS balance_now,
       COALESCE(s.dpd_bucket, 'Closed')           AS dpd_bucket_now,
       COALESCE(s.dpd > 90, FALSE)                AS is_npl_now
FROM mart.loan_risk_base b
LEFT JOIN core.loan_snapshots s
       ON s.loan_id = b.loan_id AND s.report_month = DATE '2026-06-30' AND s.outstanding_principal > 0;

-- ---------- Clients: one row per client with RFM and activity ------------
CREATE OR REPLACE VIEW mart.v_dash_clients AS
SELECT c.client_id,
       date_trunc('month', c.registration_date)::date                      AS registration_month,
       EXTRACT(YEAR FROM c.registration_date)::int                         AS registration_year,
       DATE_PART('year', AGE(DATE '2026-06-30', c.birth_date))::int        AS age,
       c.gender, c.segment AS bank_segment, r.region_name AS region, r.federal_district,
       c.acquisition_channel, c.is_salary_client, c.has_deposit, c.monthly_income, c.bureau_score,
       rfm.rfm_segment, rfm.r_score, rfm.f_score, rfm.m_score,
       rfm.recency_days, rfm.frequency_24m, rfm.monetary_24m,
       COALESCE(rfm.recency_days <= 90, FALSE)                             AS is_active_90d,
       (SELECT COUNT(*) FROM core.loans l WHERE l.client_id = c.client_id) AS n_loans
FROM core.clients c
JOIN core.dim_region r USING (region_id)
LEFT JOIN mart.client_rfm rfm USING (client_id);

-- ---------- Portfolio by month and product -----------------------------
CREATE OR REPLACE VIEW mart.v_dash_portfolio_monthly AS
SELECT s.report_month, l.product_type,
       COUNT(*) FILTER (WHERE s.outstanding_principal > 0)                   AS active_loans,
       ROUND(SUM(s.outstanding_principal), 2)                                AS balance,
       ROUND(COALESCE(SUM(s.outstanding_principal) FILTER (WHERE s.dpd > 30), 0), 2) AS balance_30plus,
       ROUND(COALESCE(SUM(s.outstanding_principal) FILTER (WHERE s.dpd > 90), 0), 2) AS balance_90plus
FROM core.loan_snapshots s
JOIN core.loans l USING (loan_id)
GROUP BY s.report_month, l.product_type;

-- ---------- Card activity by month and segment --------------------------
CREATE OR REPLACE VIEW mart.v_dash_activity_monthly AS
SELECT a.activity_month, c.segment AS bank_segment,
       COUNT(*)                         AS active_clients,
       ROUND(SUM(a.purchase_amount), 2) AS purchase_turnover
FROM mart.client_monthly_activity a
JOIN core.clients c USING (client_id)
GROUP BY a.activity_month, c.segment;
