-- =====================================================================
-- 03. Профилирование сырых данных: ищем проблемы ДО очистки
-- Именно по результатам этих запросов составлены правила очистки в файле 05.
-- =====================================================================

-- 1. Дубли клиентов: один client_id встречается несколько раз
SELECT 'Дубли client_id' AS problem,
       COUNT(*) - COUNT(DISTINCT client_id) AS rows_affected
FROM raw.clients
UNION ALL
-- 2. Пропуски дохода и образования
SELECT 'Пропуск monthly_income', COUNT(*) FILTER (WHERE monthly_income IS NULL) FROM raw.clients
UNION ALL
SELECT 'Пропуск education', COUNT(*) FILTER (WHERE education IS NULL) FROM raw.clients
UNION ALL
-- 3. Подозрительно высокий доход (возможная опечатка)
SELECT 'Доход > 5 млн руб./мес.', COUNT(*) FILTER (WHERE monthly_income > 5000000) FROM raw.clients
UNION ALL
-- 4. Дубли транзакций
SELECT 'Дубли txn_id', COUNT(*) - COUNT(DISTINCT txn_id) FROM raw.card_transactions;

-- 5. Все варианты написания регионов: видно «москва», «г. Москва», «СПб» и т.д.
SELECT region, COUNT(*) AS clients
FROM raw.clients
GROUP BY region
ORDER BY lower(trim(region)), clients DESC;

-- 6. Распределение дохода: перцентили показывают масштаб выбросов
SELECT percentile_cont(0.50) WITHIN GROUP (ORDER BY monthly_income) AS p50,
       percentile_cont(0.99) WITHIN GROUP (ORDER BY monthly_income) AS p99,
       percentile_cont(0.999) WITHIN GROUP (ORDER BY monthly_income) AS p999,
       MAX(monthly_income) AS max_income
FROM raw.clients;
