-- =====================================================================
-- 04. Очистка: перенос данных из RAW в CORE
-- Каждая проблема качества данных решается отдельным, задокументированным шагом.
-- =====================================================================

-- ---------- 1. Справочник регионов и федеральных округов --------------
INSERT INTO core.dim_region (region_name, federal_district) VALUES
    ('Москва', 'Центральный'), ('Московская область', 'Центральный'), ('Воронежская область', 'Центральный'),
    ('Санкт-Петербург', 'Северо-Западный'),
    ('Краснодарский край', 'Южный'), ('Ростовская область', 'Южный'),
    ('Республика Дагестан', 'Северо-Кавказский'),
    ('Республика Татарстан', 'Приволжский'), ('Нижегородская область', 'Приволжский'),
    ('Самарская область', 'Приволжский'), ('Республика Башкортостан', 'Приволжский'), ('Пермский край', 'Приволжский'),
    ('Свердловская область', 'Уральский'), ('Челябинская область', 'Уральский'),
    ('Новосибирская область', 'Сибирский'), ('Красноярский край', 'Сибирский'),
    ('Иркутская область', 'Сибирский'), ('Омская область', 'Сибирский'),
    ('Приморский край', 'Дальневосточный'), ('Хабаровский край', 'Дальневосточный');

-- Варианты написания, найденные при профилировании сырых данных → эталонное название
CREATE TEMP TABLE region_alias (alias TEXT PRIMARY KEY, region_name TEXT NOT NULL);
INSERT INTO region_alias VALUES
    ('москва', 'Москва'), ('г. москва', 'Москва'),
    ('спб', 'Санкт-Петербург'), ('г. санкт-петербург', 'Санкт-Петербург'),
    ('татарстан', 'Республика Татарстан'), ('башкортостан', 'Республика Башкортостан');

-- ---------- 2. Календарь 2019–2027 ------------------------------------
INSERT INTO core.dim_calendar
SELECT d::date,
       EXTRACT(YEAR FROM d), EXTRACT(QUARTER FROM d), EXTRACT(MONTH FROM d),
       date_trunc('month', d)::date,
       (date_trunc('month', d) + INTERVAL '1 month - 1 day')::date,
       to_char(d, 'YYYY-MM'),
       EXTRACT(ISODOW FROM d),
       EXTRACT(ISODOW FROM d) IN (6, 7)
FROM generate_series(DATE '2019-01-01', DATE '2027-12-31', INTERVAL '1 day') AS d;

-- ---------- 3. Клиенты -------------------------------------------------
-- Проблемы: дубли строк, разное написание регионов, пропуски образования,
-- пропуски дохода и доход, введённый ×100 (опечатка).
-- Для дохода используем последнюю заявку клиента как второй источник.
INSERT INTO core.clients
WITH dedup AS (                       -- (а) убираем полные дубли: оставляем одну строку на client_id
    SELECT *,
           ROW_NUMBER() OVER (PARTITION BY client_id ORDER BY registration_date) AS rn
    FROM raw.clients
),
last_app_income AS (                  -- (б) доход из последней заявки клиента
    SELECT DISTINCT ON (client_id) client_id, monthly_income AS app_income
    FROM raw.applications
    ORDER BY client_id, application_date DESC
)
SELECT
    c.client_id,
    c.registration_date,
    c.birth_date,
    c.gender,
    r.region_id,                                                        -- (в) регион через справочник
    COALESCE(c.education, 'Не указано'),                                -- (г) пропуск → явная категория
    c.marital_status,
    c.dependents,
    c.employment_type,
    c.industry,
    c.work_experience_months,
    CASE                                                                -- (д) исправление дохода
        WHEN c.monthly_income IS NULL THEN a.app_income
        WHEN a.app_income IS NOT NULL AND c.monthly_income / a.app_income BETWEEN 90 AND 110
            THEN a.app_income
        WHEN c.monthly_income > 5000000 THEN c.monthly_income / 100
        ELSE c.monthly_income
    END,
    CASE
        WHEN c.monthly_income IS NULL AND a.app_income IS NOT NULL THEN 'Заявка (пропуск в анкете)'
        WHEN c.monthly_income IS NULL THEN 'Нет данных'
        WHEN (a.app_income IS NOT NULL AND c.monthly_income / a.app_income BETWEEN 90 AND 110)
             OR c.monthly_income > 5000000 THEN 'Исправлена опечатка ×100'
        ELSE 'Анкета'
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

-- ---------- 4. Заявки, кредиты, срезы: переносим как есть ---------------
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

-- ---------- 5. Транзакции: удаляем дубли повторной загрузки ------------
INSERT INTO core.card_transactions (txn_id, client_id, txn_datetime, amount, mcc_category, channel, txn_type)
SELECT DISTINCT ON (txn_id) txn_id, client_id, txn_datetime, amount, mcc_category, channel, txn_type
FROM raw.card_transactions
ORDER BY txn_id;

-- ---------- 6. A/B-тест ------------------------------------------------
INSERT INTO core.ab_campaign
SELECT client_id, campaign_id, assignment_date, "group", segment, push_opened, converted_30d, card_spend_30d
FROM raw.campaign_ab_test;

-- Обновляем статистику планировщика после массовой загрузки
ANALYZE;
