-- =====================================================================
-- 05. Cleaning: move data from RAW to CORE
-- Every data quality issue is fixed by a separate, documented step.
-- =====================================================================

-- ---------- 1. Region and federal district dictionary ----------------
INSERT INTO core.dim_region (region_name, federal_district) VALUES
    ('Moscow', 'Central'), ('Moscow Oblast', 'Central'), ('Voronezh Oblast', 'Central'),
    ('Saint Petersburg', 'Northwestern'),
    ('Krasnodar Krai', 'Southern'), ('Rostov Oblast', 'Southern'),
    ('Republic of Dagestan', 'North Caucasian'),
    ('Republic of Tatarstan', 'Volga'), ('Nizhny Novgorod Oblast', 'Volga'),
    ('Samara Oblast', 'Volga'), ('Republic of Bashkortostan', 'Volga'), ('Perm Krai', 'Volga'),
    ('Sverdlovsk Oblast', 'Ural'), ('Chelyabinsk Oblast', 'Ural'),
    ('Novosibirsk Oblast', 'Siberian'), ('Krasnoyarsk Krai', 'Siberian'),
    ('Irkutsk Oblast', 'Siberian'), ('Omsk Oblast', 'Siberian'),
    ('Primorsky Krai', 'Far Eastern'), ('Khabarovsk Krai', 'Far Eastern');

-- Spellings found while profiling the raw data -> canonical name
CREATE TEMP TABLE region_alias (alias TEXT PRIMARY KEY, region_name TEXT NOT NULL);
INSERT INTO region_alias VALUES
    ('moscow', 'Moscow'), ('moscow city', 'Moscow'),
    ('spb', 'Saint Petersburg'), ('st. petersburg', 'Saint Petersburg'),
    ('tatarstan', 'Republic of Tatarstan'), ('bashkortostan', 'Republic of Bashkortostan');

-- ---------- 2. Calendar 2019-2027 ------------------------------------
INSERT INTO core.dim_calendar
SELECT d::date,
       EXTRACT(YEAR FROM d), EXTRACT(QUARTER FROM d), EXTRACT(MONTH FROM d),
       date_trunc('month', d)::date,
       (date_trunc('month', d) + INTERVAL '1 month - 1 day')::date,
       to_char(d, 'YYYY-MM'),
       EXTRACT(ISODOW FROM d),
       EXTRACT(ISODOW FROM d) IN (6, 7)
FROM generate_series(DATE '2019-01-01', DATE '2027-12-31', INTERVAL '1 day') AS d;

-- ---------- 3. Clients -------------------------------------------------
-- Issues: duplicate rows, different region spellings, missing education,
-- missing income and income entered x100 (typo).
-- The client's latest application is used as a second source of income.
INSERT INTO core.clients
WITH dedup AS (                       -- (a) remove duplicates: keep one row per client_id
    SELECT *,
           ROW_NUMBER() OVER (PARTITION BY client_id ORDER BY registration_date) AS rn
    FROM raw.clients
),
last_app_income AS (                  -- (b) income from the latest application
    SELECT DISTINCT ON (client_id) client_id, monthly_income AS app_income
    FROM raw.applications
    ORDER BY client_id, application_date DESC
)
SELECT
    c.client_id,
    c.registration_date,
    c.birth_date,
    c.gender,
    r.region_id,                                                        -- (c) region via the dictionary
    COALESCE(c.education, 'Not specified'),                             -- (d) missing -> explicit category
    c.marital_status,
    c.dependents,
    c.employment_type,
    c.industry,
    c.work_experience_months,
    CASE                                                                -- (e) income fix
        WHEN c.monthly_income IS NULL THEN a.app_income
        WHEN a.app_income IS NOT NULL AND c.monthly_income / a.app_income BETWEEN 90 AND 110
            THEN a.app_income
        WHEN c.monthly_income > 5000000 THEN c.monthly_income / 100
        ELSE c.monthly_income
    END,
    CASE
        WHEN c.monthly_income IS NULL AND a.app_income IS NOT NULL THEN 'Application (missing in profile)'
        WHEN c.monthly_income IS NULL THEN 'No data'
        WHEN (a.app_income IS NOT NULL AND c.monthly_income / a.app_income BETWEEN 90 AND 110)
             OR c.monthly_income > 5000000 THEN 'Fixed x100 typo'
        ELSE 'Profile'
    END,
    c.segment,
    c.acquisition_channel,
    c.is_salary_client,
    c.has_deposit,
    c.deposit_balance,
    c.bureau_score
FROM dedup c
JOIN core.dim_region r
  ON r.region_name = COALESCE(
         (SELECT ra.region_name FROM region_alias ra WHERE ra.alias = lower(trim(c.region))),
         trim(c.region))
LEFT JOIN last_app_income a USING (client_id)
WHERE c.rn = 1;

-- ---------- 4. Applications, loans, snapshots: copied as is ------------
INSERT INTO core.applications
SELECT application_id, client_id, application_date, product_type, requested_amount, term_months,
       interest_rate, channel, age_at_application, monthly_income, existing_debt_payment, dti,
       bureau_score, bki_delinquencies_24m, bki_inquiries_6m, n_prev_loans_bank,
       decision, reject_reason, is_issued
FROM raw.applications;

INSERT INTO core.loans
SELECT loan_id, application_id, client_id, product_type, issue_date, amount, credit_limit, term_months,
       interest_rate, monthly_payment, is_secured, status, close_date, first_default_mob,
       max_dpd_bucket_ever, COALESCE(writeoff_amount, 0), COALESCE(recovered_amount, 0)
FROM raw.loans;

INSERT INTO core.loan_snapshots (loan_id, report_month, mob, dpd, outstanding_principal, overdue_amount,
                                 scheduled_payment, actual_payment, is_written_off)
SELECT loan_id, report_month, mob, dpd, outstanding_principal, overdue_amount,
       scheduled_payment, actual_payment, is_written_off
FROM raw.loan_monthly_snapshots;

-- ---------- 5. Transactions: remove duplicates from a repeated load ----
INSERT INTO core.card_transactions (txn_id, client_id, txn_datetime, amount, mcc_category, channel, txn_type)
SELECT DISTINCT ON (txn_id) txn_id, client_id, txn_datetime, amount, mcc_category, channel, txn_type
FROM raw.card_transactions
ORDER BY txn_id;

-- ---------- 6. A/B test ------------------------------------------------
INSERT INTO core.ab_campaign
SELECT client_id, campaign_id, assignment_date, "group", segment, push_opened, converted_30d, card_spend_30d
FROM raw.campaign_ab_test;

-- Refresh planner statistics after the bulk load
ANALYZE;
