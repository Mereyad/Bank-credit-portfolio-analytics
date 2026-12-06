-- =====================================================================
-- 05. Проверки качества данных после загрузки
-- Каждый запрос возвращает: название проверки, число проблемных строк, статус.
-- Ожидаем, что все проверки в статусе OK.
-- =====================================================================
WITH checks AS (
    -- 1. Доход в анкете и в последней заявке не расходится на порядки (опечатки исправлены)
    SELECT 1 AS n, 'Доход анкеты и заявки расходится > 10 раз' AS check_name,
           (SELECT COUNT(*) FROM core.clients c
              JOIN LATERAL (SELECT a.monthly_income FROM core.applications a
                             WHERE a.client_id = c.client_id
                             ORDER BY a.application_date DESC LIMIT 1) a ON TRUE
             WHERE c.monthly_income / a.monthly_income NOT BETWEEN 0.1 AND 10) AS bad_rows
    UNION ALL
    SELECT 2, 'Дубли транзакций удалены',
           (SELECT COUNT(DISTINCT txn_id) FROM raw.card_transactions) - (SELECT COUNT(*) FROM core.card_transactions)
    -- 2. Все регионы сопоставлены со справочником (нет потерянных клиентов)
    UNION ALL
    SELECT 3, 'Все клиенты попали в CORE (регионы распознаны)',
           (SELECT COUNT(DISTINCT client_id) FROM raw.clients) - (SELECT COUNT(*) FROM core.clients)
    -- 3. Выбросы дохода исправлены
    UNION ALL
    SELECT 4, 'Нет доходов > 5 млн руб./мес.',
           (SELECT COUNT(*) FROM core.clients WHERE monthly_income > 5000000)
    -- 4. Логика дат
    UNION ALL
    SELECT 5, 'Заявка не раньше регистрации клиента',
           (SELECT COUNT(*) FROM core.applications a JOIN core.clients c USING (client_id)
             WHERE a.application_date < c.registration_date)
    UNION ALL
    SELECT 6, 'Кредит выдан не раньше заявки',
           (SELECT COUNT(*) FROM core.loans l JOIN core.applications a USING (application_id)
             WHERE l.issue_date < a.application_date)
    -- 5. Согласованность заявок и кредитов
    UNION ALL
    SELECT 7, 'Каждой выданной заявке соответствует кредит',
           (SELECT COUNT(*) FROM core.applications a LEFT JOIN core.loans l USING (application_id)
             WHERE a.is_issued AND l.loan_id IS NULL)
    UNION ALL
    SELECT 8, 'Клиент кредита совпадает с клиентом заявки',
           (SELECT COUNT(*) FROM core.loans l JOIN core.applications a USING (application_id)
             WHERE l.client_id <> a.client_id)
    -- 6. Срезы: у каждого кредита непрерывная история без пропусков месяцев
    UNION ALL
    SELECT 9, 'Нет пропущенных месяцев в истории кредита',
           (SELECT COUNT(*) FROM (
                SELECT loan_id, COUNT(*) AS n_rows, MAX(mob) - MIN(mob) + 1 AS n_expected
                FROM core.loan_snapshots GROUP BY loan_id) t
             WHERE n_rows <> n_expected)
    UNION ALL
    SELECT 10, 'Дефолтные кредиты имеют DPD > 90 в истории',
           (SELECT COUNT(*) FROM core.loans l
             WHERE l.first_default_mob IS NOT NULL
               AND NOT EXISTS (SELECT 1 FROM core.loan_snapshots s WHERE s.loan_id = l.loan_id AND s.dpd > 90))
    -- 7. A/B-тест: группы сбалансированы (Sample Ratio Mismatch).
    -- Доля treatment не должна отклоняться от 50% больше чем на 3 стандартные ошибки.
    UNION ALL
    SELECT 11, 'Дисбаланс групп A/B (SRM)',
           (SELECT CASE WHEN ABS(AVG((ab_group = 'treatment')::int) - 0.5) > 3 * SQRT(0.25 / COUNT(*))
                        THEN 1 ELSE 0 END
              FROM core.ab_campaign)
)
SELECT n, check_name, bad_rows, CASE WHEN bad_rows = 0 THEN 'OK' ELSE 'ОШИБКА' END AS status
FROM checks
ORDER BY n;

-- Сводка: сколько строк в каждой таблице RAW и CORE
SELECT 'clients' AS table_name, (SELECT COUNT(*) FROM raw.clients) AS raw_rows, (SELECT COUNT(*) FROM core.clients) AS core_rows
UNION ALL SELECT 'applications', (SELECT COUNT(*) FROM raw.applications), (SELECT COUNT(*) FROM core.applications)
UNION ALL SELECT 'loans', (SELECT COUNT(*) FROM raw.loans), (SELECT COUNT(*) FROM core.loans)
UNION ALL SELECT 'loan_snapshots', (SELECT COUNT(*) FROM raw.loan_monthly_snapshots), (SELECT COUNT(*) FROM core.loan_snapshots)
UNION ALL SELECT 'card_transactions', (SELECT COUNT(*) FROM raw.card_transactions), (SELECT COUNT(*) FROM core.card_transactions)
UNION ALL SELECT 'ab_campaign', (SELECT COUNT(*) FROM raw.campaign_ab_test), (SELECT COUNT(*) FROM core.ab_campaign);

-- Как была заполнена колонка дохода
SELECT income_source, COUNT(*) AS clients
FROM core.clients
GROUP BY income_source
ORDER BY clients DESC;
