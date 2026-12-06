-- =====================================================================
-- 03. Raw data profiling: find the issues BEFORE cleaning
-- The cleaning rules in file 05 are based on the results of these queries.
-- =====================================================================

-- 1. Duplicate clients: the same client_id appears several times
SELECT 'Duplicate client_id' AS problem,
       COUNT(*) - COUNT(DISTINCT client_id) AS rows_affected
FROM raw.clients
UNION ALL
-- 2. Missing income and education
SELECT 'Missing monthly_income', COUNT(*) FILTER (WHERE monthly_income IS NULL) FROM raw.clients
UNION ALL
SELECT 'Missing education', COUNT(*) FILTER (WHERE education IS NULL) FROM raw.clients
UNION ALL
-- 3. Suspiciously high income (possible typo)
SELECT 'Income > 5M RUB per month', COUNT(*) FILTER (WHERE monthly_income > 5000000) FROM raw.clients
UNION ALL
-- 4. Duplicate transactions
SELECT 'Duplicate txn_id', COUNT(*) - COUNT(DISTINCT txn_id) FROM raw.card_transactions;

-- 5. All spellings of region names: "moscow", "Moscow City", "SPb", etc.
SELECT region, COUNT(*) AS clients
FROM raw.clients
GROUP BY region
ORDER BY lower(trim(region)), clients DESC;

-- 6. Income distribution: percentiles show the scale of the outliers
SELECT percentile_cont(0.50) WITHIN GROUP (ORDER BY monthly_income) AS p50,
       percentile_cont(0.99) WITHIN GROUP (ORDER BY monthly_income) AS p99,
       percentile_cont(0.999) WITHIN GROUP (ORDER BY monthly_income) AS p999,
       MAX(monthly_income) AS max_income
FROM raw.clients;
