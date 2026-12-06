-- =====================================================================
-- 02. RAW layer: tables that receive the data "as is"
-- There are deliberately no constraints: raw data contains duplicates and errors,
-- and the load must not fail. Checks and cleaning happen in the next steps.
-- =====================================================================
DROP TABLE IF EXISTS raw.clients, raw.applications, raw.loans,
    raw.loan_monthly_snapshots, raw.card_transactions, raw.campaign_ab_test;

CREATE TABLE raw.clients (
    client_id               BIGINT,
    registration_date       DATE,
    birth_date              DATE,
    gender                  TEXT,
    region                  TEXT,
    education               TEXT,
    marital_status          TEXT,
    dependents              INTEGER,
    employment_type         TEXT,
    industry                TEXT,
    work_experience_months  INTEGER,
    monthly_income          NUMERIC,
    segment                 TEXT,
    acquisition_channel     TEXT,
    is_salary_client        BOOLEAN,
    has_deposit             BOOLEAN,
    deposit_balance         NUMERIC,
    bureau_score            INTEGER
);

CREATE TABLE raw.applications (
    application_id          BIGINT,
    client_id               BIGINT,
    application_date        DATE,
    product_type            TEXT,
    requested_amount        NUMERIC,
    term_months             INTEGER,
    interest_rate           NUMERIC,
    channel                 TEXT,
    age_at_application      NUMERIC,
    monthly_income          NUMERIC,
    existing_debt_payment   NUMERIC,
    dti                     NUMERIC,
    bureau_score            INTEGER,
    bki_delinquencies_24m   INTEGER,
    bki_inquiries_6m        INTEGER,
    decision                TEXT,
    reject_reason           TEXT,
    is_issued               BOOLEAN,
    n_prev_loans_bank       INTEGER
);

CREATE TABLE raw.loans (
    loan_id                 BIGINT,
    application_id          BIGINT,
    client_id               BIGINT,
    product_type            TEXT,
    issue_date              DATE,
    amount                  NUMERIC,
    credit_limit            NUMERIC,
    term_months             INTEGER,
    interest_rate           NUMERIC,
    monthly_payment         NUMERIC,
    is_secured              BOOLEAN,
    status                  TEXT,
    close_date              DATE,
    first_default_mob       INTEGER,
    max_dpd_bucket_ever     TEXT,
    writeoff_amount         NUMERIC,
    recovered_amount        NUMERIC
);

CREATE TABLE raw.loan_monthly_snapshots (
    loan_id                 BIGINT,
    mob                     INTEGER,
    dpd                     INTEGER,
    outstanding_principal   NUMERIC,
    overdue_amount          NUMERIC,
    scheduled_payment       NUMERIC,
    actual_payment          NUMERIC,
    is_written_off          BOOLEAN,
    report_month            DATE
);

CREATE TABLE raw.card_transactions (
    txn_id                  BIGINT,
    client_id               BIGINT,
    txn_datetime            TIMESTAMP,
    amount                  NUMERIC,
    mcc_category            TEXT,
    channel                 TEXT,
    txn_type                TEXT
);

CREATE TABLE raw.campaign_ab_test (
    client_id               BIGINT,
    campaign_id             TEXT,
    assignment_date         DATE,
    "group"                 TEXT,
    segment                 TEXT,
    push_opened             BOOLEAN,
    converted_30d           BOOLEAN,
    card_spend_30d          NUMERIC
);
