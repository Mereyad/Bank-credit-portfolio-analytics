-- =====================================================================
-- 06. Data quality checks after loading
-- Each check returns: check name, number of problem rows, status.
-- All checks are expected to be OK.
-- =====================================================================
WITH checks AS (
    -- 1. Profile income and latest application income do not differ by orders of magnitude (typos fixed)
    SELECT 1 AS n, 'Profile vs application income differs > 10x' AS check_name,
           (SELECT COUNT(*) FROM core.clients c
              JOIN LATERAL (SELECT a.monthly_income FROM core.applications a
                             WHERE a.client_id = c.client_id
                             ORDER BY a.application_date DESC LIMIT 1) a ON TRUE
             WHERE c.monthly_income / a.monthly_income NOT BETWEEN 0.1 AND 10) AS bad_rows
    UNION ALL
    SELECT 2, 'Duplicate transactions removed',
           (SELECT COUNT(DISTINCT txn_id) FROM raw.card_transactions) - (SELECT COUNT(*) FROM core.card_transactions)
    -- 2. All regions matched to the dictionary (no clients lost)
    UNION ALL
    SELECT 3, 'All clients reached CORE (regions matched)',
           (SELECT COUNT(DISTINCT client_id) FROM raw.clients) - (SELECT COUNT(*) FROM core.clients)
    -- 3. Income outliers fixed
    UNION ALL
    SELECT 4, 'No income > 5M RUB per month',
           (SELECT COUNT(*) FROM core.clients WHERE monthly_income > 5000000)
    -- 4. Date logic
    UNION ALL
    SELECT 5, 'Application not before client registration',
           (SELECT COUNT(*) FROM core.applications a JOIN core.clients c USING (client_id)
             WHERE a.application_date < c.registration_date)
    UNION ALL
    SELECT 6, 'Loan not issued before application',
           (SELECT COUNT(*) FROM core.loans l JOIN core.applications a USING (application_id)
             WHERE l.issue_date < a.application_date)
    -- 5. Applications and loans are consistent
    UNION ALL
    SELECT 7, 'Every issued application has a loan',
           (SELECT COUNT(*) FROM core.applications a LEFT JOIN core.loans l USING (application_id)
             WHERE a.is_issued AND l.loan_id IS NULL)
    UNION ALL
    SELECT 8, 'Loan client matches application client',
           (SELECT COUNT(*) FROM core.loans l JOIN core.applications a USING (application_id)
             WHERE l.client_id <> a.client_id)
    -- 6. Snapshots: every loan has a continuous monthly history
    UNION ALL
    SELECT 9, 'No missing months in loan history',
           (SELECT COUNT(*) FROM (
                SELECT loan_id, COUNT(*) AS n_rows, MAX(mob) - MIN(mob) + 1 AS n_expected
                FROM core.loan_snapshots GROUP BY loan_id) t
             WHERE n_rows <> n_expected)
    UNION ALL
    SELECT 10, 'Defaulted loans have DPD > 90 in history',
           (SELECT COUNT(*) FROM core.loans l
             WHERE l.first_default_mob IS NOT NULL
               AND NOT EXISTS (SELECT 1 FROM core.loan_snapshots s WHERE s.loan_id = l.loan_id AND s.dpd > 90))
    -- 7. A/B test: groups are balanced (Sample Ratio Mismatch).
    -- The treatment share must not deviate from 50% by more than 3 standard errors.
    UNION ALL
    SELECT 11, 'A/B group imbalance (SRM)',
           (SELECT CASE WHEN ABS(AVG((ab_group = 'treatment')::int) - 0.5) > 3 * SQRT(0.25 / COUNT(*))
                        THEN 1 ELSE 0 END
              FROM core.ab_campaign)
)
SELECT n, check_name, bad_rows, CASE WHEN bad_rows = 0 THEN 'OK' ELSE 'FAILED' END AS status
FROM checks
ORDER BY n;

-- Summary: row counts in RAW and CORE
SELECT 'clients' AS table_name, (SELECT COUNT(*) FROM raw.clients) AS raw_rows, (SELECT COUNT(*) FROM core.clients) AS core_rows
UNION ALL SELECT 'applications', (SELECT COUNT(*) FROM raw.applications), (SELECT COUNT(*) FROM core.applications)
UNION ALL SELECT 'loans', (SELECT COUNT(*) FROM raw.loans), (SELECT COUNT(*) FROM core.loans)
UNION ALL SELECT 'loan_snapshots', (SELECT COUNT(*) FROM raw.loan_monthly_snapshots), (SELECT COUNT(*) FROM core.loan_snapshots)
UNION ALL SELECT 'card_transactions', (SELECT COUNT(*) FROM raw.card_transactions), (SELECT COUNT(*) FROM core.card_transactions)
UNION ALL SELECT 'ab_campaign', (SELECT COUNT(*) FROM raw.campaign_ab_test), (SELECT COUNT(*) FROM core.ab_campaign);

-- How the income column was filled
SELECT income_source, COUNT(*) AS clients
FROM core.clients
GROUP BY income_source
ORDER BY clients DESC;
