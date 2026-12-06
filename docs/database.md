# PostgreSQL database

## Architecture: three layers

| Schema | Purpose |
|---|---|
| `raw` | Source data as is. No constraints, so the load never fails on dirty data |
| `core` | Cleaned data: types, primary and foreign keys, CHECK constraints, indexes |
| `mart` | Analytical tables for reports and dashboards (stages 3–5) |

This ELT approach (load first, then clean with SQL) is common in corporate data warehouses:
the raw data can always be re-checked, and every cleaning step is transparent and reproducible.

## CORE layer ER diagram

```mermaid
erDiagram
    dim_region ||--o{ clients : "region_id"
    clients ||--o{ applications : "client_id"
    clients ||--o{ loans : "client_id"
    applications ||--o| loans : "application_id"
    loans ||--o{ loan_snapshots : "loan_id"
    clients ||--o{ card_transactions : "client_id"
    clients ||--o| ab_campaign : "client_id"

    dim_region {
        smallint region_id PK
        text region_name
        text federal_district
    }
    clients {
        bigint client_id PK
        date registration_date
        smallint region_id FK
        text segment
        numeric monthly_income
        text income_source
        smallint bureau_score
    }
    applications {
        bigint application_id PK
        bigint client_id FK
        date application_date
        text product_type
        numeric dti
        text decision
        boolean is_issued
    }
    loans {
        bigint loan_id PK
        bigint application_id FK
        bigint client_id FK
        date issue_date
        numeric amount
        text status
        smallint first_default_mob
    }
    loan_snapshots {
        bigint loan_id PK, FK
        date report_month PK
        smallint mob
        smallint dpd
        text dpd_bucket
        numeric outstanding_principal
    }
    card_transactions {
        bigint txn_id PK
        bigint client_id FK
        timestamp txn_datetime
        numeric amount
        text mcc_category
    }
    ab_campaign {
        text campaign_id PK
        bigint client_id PK, FK
        text ab_group
        boolean converted_30d
    }
```

There is also a calendar table `core.dim_calendar` (every day of 2019–2027 with year, quarter, month)
for cohorts and for the Tableau / Power BI dashboard.

## SQL scripts (`sql/` folder)

| File | What it does |
|---|---|
| `01_create_schemas.sql` | Creates the `raw`, `core` and `mart` schemas |
| `02_raw_tables.sql` | Tables for loading the raw data |
| `03_profile_raw.sql` | Profiling: finds duplicates, missing values, outliers, region spellings |
| `04_core_tables.sql` | CORE tables with keys, constraints, indexes and comments |
| `05_transform_raw_to_core.sql` | Cleans the data and moves it from RAW to CORE |
| `06_data_quality_checks.sql` | 11 automated data quality checks after loading |
| `analysis/*.sql` | Stage 3 analytical queries (see [sql_analysis.md](sql_analysis.md)) |

## Issues found and how they were fixed

| Raw data issue | Count | Fix |
|---|---:|---|
| Duplicate clients | 150 | `ROW_NUMBER() OVER (PARTITION BY client_id)`, keep one row |
| Different region spellings ("Moscow City", "moscow", "SPb", ...) | ~800 | `dim_region` dictionary + alias table |
| Missing education | ~550 | Explicit category "Not specified" |
| Missing income | ~960 | Take income from the client's latest application; if there is none, keep NULL |
| Income ×100 (typo) | ~75 | Compare with application income: if ~100 times higher, use the application income |
| Duplicate transactions (repeated load) | ~5,300 | `DISTINCT ON (txn_id)` |

The source of every income value is stored in `core.clients.income_source`, so the fix is transparent.

## How to connect

Connection settings come from the `DATABASE_URL` environment variable
(see `.env.example`). Default: `postgresql://postgres:postgres@localhost:5432/bank`.

DBeaver or pgAdmin are convenient for browsing the tables.
