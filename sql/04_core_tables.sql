-- =====================================================================
-- 03. Слой CORE: очищенные таблицы с типами, ключами и ограничениями
-- PRIMARY KEY  — уникальный идентификатор строки
-- FOREIGN KEY  — связь между таблицами (нельзя сослаться на несуществующую запись)
-- CHECK        — бизнес-правила (сумма > 0, балл БКИ от 300 до 850 и т.д.)
-- INDEX        — ускоряют JOIN и фильтры по датам
-- =====================================================================
DROP TABLE IF EXISTS core.ab_campaign, core.card_transactions, core.loan_snapshots,
    core.loans, core.applications, core.clients, core.dim_region, core.dim_calendar CASCADE;

-- ---------- Справочник регионов -------------------------------------
CREATE TABLE core.dim_region (
    region_id         SMALLSERIAL PRIMARY KEY,
    region_name       TEXT NOT NULL UNIQUE,
    federal_district  TEXT NOT NULL
);

-- ---------- Календарь (нужен для дашбордов и когорт) -----------------
CREATE TABLE core.dim_calendar (
    date_day      DATE PRIMARY KEY,
    year          SMALLINT NOT NULL,
    quarter       SMALLINT NOT NULL,
    month         SMALLINT NOT NULL,
    month_start   DATE NOT NULL,
    month_end     DATE NOT NULL,
    year_month    CHAR(7) NOT NULL,       -- '2026-06'
    weekday       SMALLINT NOT NULL,      -- 1 = понедельник
    is_weekend    BOOLEAN NOT NULL
);

-- ---------- Клиенты --------------------------------------------------
CREATE TABLE core.clients (
    client_id               BIGINT PRIMARY KEY,
    registration_date       DATE NOT NULL,
    birth_date              DATE NOT NULL,
    gender                  CHAR(1) NOT NULL CHECK (gender IN ('М', 'Ж')),
    region_id               SMALLINT NOT NULL REFERENCES core.dim_region (region_id),
    education               TEXT NOT NULL,
    marital_status          TEXT NOT NULL,
    dependents              SMALLINT NOT NULL CHECK (dependents >= 0),
    employment_type         TEXT NOT NULL,
    industry                TEXT,
    work_experience_months  INTEGER CHECK (work_experience_months >= 0),
    monthly_income          NUMERIC(12, 2) CHECK (monthly_income > 0),
    income_source           TEXT NOT NULL,   -- откуда взят доход: анкета / заявка / исправлена опечатка / нет данных
    segment                 TEXT NOT NULL CHECK (segment IN ('Mass', 'Affluent', 'Premium')),
    acquisition_channel     TEXT NOT NULL,
    is_salary_client        BOOLEAN NOT NULL,
    has_deposit             BOOLEAN NOT NULL,
    deposit_balance         NUMERIC(14, 2) NOT NULL CHECK (deposit_balance >= 0),
    bureau_score            SMALLINT NOT NULL CHECK (bureau_score BETWEEN 300 AND 850),
    CHECK (birth_date < registration_date)
);

-- ---------- Кредитные заявки -----------------------------------------
CREATE TABLE core.applications (
    application_id          BIGINT PRIMARY KEY,
    client_id               BIGINT NOT NULL REFERENCES core.clients (client_id),
    application_date        DATE NOT NULL,
    product_type            TEXT NOT NULL,
    requested_amount        NUMERIC(14, 2) NOT NULL CHECK (requested_amount > 0),
    term_months             SMALLINT CHECK (term_months > 0),
    interest_rate           NUMERIC(5, 2) NOT NULL CHECK (interest_rate BETWEEN 0 AND 100),
    channel                 TEXT NOT NULL,
    age_at_application      NUMERIC(4, 1) NOT NULL CHECK (age_at_application >= 18),
    monthly_income          NUMERIC(12, 2) NOT NULL CHECK (monthly_income > 0),
    existing_debt_payment   NUMERIC(12, 2) NOT NULL CHECK (existing_debt_payment >= 0),
    dti                     NUMERIC(6, 4) NOT NULL CHECK (dti >= 0),
    bureau_score            SMALLINT NOT NULL CHECK (bureau_score BETWEEN 300 AND 850),
    bki_delinquencies_24m   SMALLINT NOT NULL CHECK (bki_delinquencies_24m >= 0),
    bki_inquiries_6m        SMALLINT NOT NULL CHECK (bki_inquiries_6m >= 0),
    n_prev_loans_bank       SMALLINT NOT NULL CHECK (n_prev_loans_bank >= 0),
    decision                TEXT NOT NULL CHECK (decision IN ('Одобрено', 'Отказ')),
    reject_reason           TEXT,
    is_issued               BOOLEAN NOT NULL,
    CHECK (decision = 'Отказ' OR reject_reason IS NULL),
    CHECK (NOT is_issued OR decision = 'Одобрено')
);
CREATE INDEX ix_applications_client ON core.applications (client_id);
CREATE INDEX ix_applications_date   ON core.applications (application_date);

-- ---------- Кредиты --------------------------------------------------
CREATE TABLE core.loans (
    loan_id                 BIGINT PRIMARY KEY,
    application_id          BIGINT NOT NULL UNIQUE REFERENCES core.applications (application_id),
    client_id               BIGINT NOT NULL REFERENCES core.clients (client_id),
    product_type            TEXT NOT NULL,
    issue_date              DATE NOT NULL,
    amount                  NUMERIC(14, 2) NOT NULL CHECK (amount > 0),
    credit_limit            NUMERIC(14, 2),
    term_months             SMALLINT,
    interest_rate           NUMERIC(5, 2) NOT NULL,
    monthly_payment         NUMERIC(14, 2),
    is_secured              BOOLEAN NOT NULL,
    status                  TEXT NOT NULL,
    close_date              DATE,
    first_default_mob       SMALLINT,
    max_dpd_bucket_ever     TEXT NOT NULL CHECK (max_dpd_bucket_ever IN ('0', '1-30', '31-60', '61-90', '90+')),
    writeoff_amount         NUMERIC(14, 2) NOT NULL DEFAULT 0,
    recovered_amount        NUMERIC(14, 2) NOT NULL DEFAULT 0,
    CHECK (close_date IS NULL OR close_date >= issue_date),
    CHECK (recovered_amount <= writeoff_amount)
);
CREATE INDEX ix_loans_client     ON core.loans (client_id);
CREATE INDEX ix_loans_issue_date ON core.loans (issue_date);
CREATE INDEX ix_loans_product    ON core.loans (product_type);

-- ---------- Помесячные срезы кредитов ---------------------------------
CREATE TABLE core.loan_snapshots (
    loan_id                 BIGINT NOT NULL REFERENCES core.loans (loan_id),
    report_month            DATE NOT NULL,          -- последний день месяца
    mob                     SMALLINT NOT NULL CHECK (mob >= 1),
    dpd                     SMALLINT NOT NULL CHECK (dpd >= 0),
    dpd_bucket              TEXT GENERATED ALWAYS AS (
                                CASE WHEN dpd = 0 THEN '0'
                                     WHEN dpd <= 30 THEN '1-30'
                                     WHEN dpd <= 60 THEN '31-60'
                                     WHEN dpd <= 90 THEN '61-90'
                                     ELSE '90+' END) STORED,
    outstanding_principal   NUMERIC(14, 2) NOT NULL CHECK (outstanding_principal >= 0),
    overdue_amount          NUMERIC(14, 2) NOT NULL CHECK (overdue_amount >= 0),
    scheduled_payment       NUMERIC(14, 2) NOT NULL,
    actual_payment          NUMERIC(14, 2) NOT NULL,
    is_written_off          BOOLEAN NOT NULL,
    PRIMARY KEY (loan_id, report_month)
);
CREATE INDEX ix_snapshots_month ON core.loan_snapshots (report_month);

-- ---------- Карточные транзакции ---------------------------------------
CREATE TABLE core.card_transactions (
    txn_id          BIGINT PRIMARY KEY,
    client_id       BIGINT NOT NULL REFERENCES core.clients (client_id),
    txn_datetime    TIMESTAMP NOT NULL,
    txn_date        DATE GENERATED ALWAYS AS (txn_datetime::date) STORED,
    amount          NUMERIC(14, 2) NOT NULL,
    mcc_category    TEXT NOT NULL,
    channel         TEXT NOT NULL,
    txn_type        TEXT NOT NULL CHECK (txn_type IN ('Покупка', 'Возврат', 'Снятие наличных', 'Перевод')),
    CHECK ((txn_type = 'Возврат') = (amount < 0))
);
CREATE INDEX ix_txn_client_date ON core.card_transactions (client_id, txn_datetime);
CREATE INDEX ix_txn_date        ON core.card_transactions (txn_date);

-- ---------- A/B-тест кампании ------------------------------------------
CREATE TABLE core.ab_campaign (
    client_id        BIGINT NOT NULL REFERENCES core.clients (client_id),
    campaign_id      TEXT NOT NULL,
    assignment_date  DATE NOT NULL,
    ab_group         TEXT NOT NULL CHECK (ab_group IN ('control', 'treatment')),
    segment          TEXT NOT NULL,
    push_opened      BOOLEAN NOT NULL,
    converted_30d    BOOLEAN NOT NULL,
    card_spend_30d   NUMERIC(14, 2) NOT NULL CHECK (card_spend_30d >= 0),
    PRIMARY KEY (campaign_id, client_id)
);

-- ---------- Описания таблиц (видны в DBeaver / pgAdmin) ----------------
COMMENT ON TABLE core.clients           IS 'Клиенты банка (очищенные: без дублей, регионы и доходы исправлены)';
COMMENT ON TABLE core.applications      IS 'Кредитные заявки и решения по ним';
COMMENT ON TABLE core.loans             IS 'Выданные кредиты';
COMMENT ON TABLE core.loan_snapshots    IS 'Помесячные срезы кредитов: остаток, дни просрочки (DPD), платежи';
COMMENT ON TABLE core.card_transactions IS 'Транзакции по банковским картам (без дублей)';
COMMENT ON TABLE core.ab_campaign       IS 'A/B-тест кампании по кредитным картам, март 2026';
COMMENT ON COLUMN core.loan_snapshots.dpd IS 'Days past due — дней просрочки на конец месяца';
COMMENT ON COLUMN core.loan_snapshots.mob IS 'Month on book — месяц жизни кредита';
COMMENT ON COLUMN core.applications.dti   IS 'Debt-to-income — долговая нагрузка (ПДН) с учётом нового кредита';
