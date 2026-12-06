# База данных PostgreSQL

## Архитектура: три слоя

| Схема | Назначение |
|---|---|
| `raw` | Данные «как есть» из источника. Без ограничений, чтобы загрузка не падала на грязных данных |
| `core` | Очищенные данные: типы, первичные и внешние ключи, CHECK-ограничения, индексы |
| `mart` | Аналитические витрины для отчётов и дашбордов (этапы 3–5) |

Такой подход (ELT: загрузить → очистить SQL-запросами) используется в корпоративных хранилищах данных:
сырые данные всегда можно перепроверить, а очистка прозрачна и воспроизводима.

## ER-диаграмма слоя CORE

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

Отдельно есть календарь `core.dim_calendar` (каждый день 2019–2027 с годом, кварталом, месяцем),
он пригодится для когорт и для дашборда в Tableau / Power BI.

## SQL-скрипты (папка `sql/`)

| Файл | Что делает |
|---|---|
| `01_create_schemas.sql` | Создаёт схемы `raw`, `core`, `mart` |
| `02_raw_tables.sql` | Таблицы для загрузки сырых данных |
| `03_profile_raw.sql` | Профилирование: находит дубли, пропуски, выбросы, разное написание регионов |
| `04_core_tables.sql` | Таблицы CORE с ключами, ограничениями, индексами и комментариями |
| `05_transform_raw_to_core.sql` | Очистка и перенос данных из RAW в CORE |
| `06_data_quality_checks.sql` | 11 автоматических проверок качества после загрузки |

## Что нашли и как исправили

| Проблема в сырых данных | Сколько | Решение |
|---|---:|---|
| Дубли клиентов | 150 | `ROW_NUMBER() OVER (PARTITION BY client_id)`, оставляем одну строку |
| Разное написание регионов («г. Москва», «москва», «СПб»…) | ~800 | Справочник `dim_region` + таблица синонимов |
| Пропуски образования | ~550 | Явная категория «Не указано» |
| Пропуски дохода | ~960 | Берём доход из последней заявки клиента; если заявок нет, оставляем NULL |
| Доход ×100 (опечатка) | ~75 | Сверка с доходом в заявке: если отличается в ~100 раз, берём доход из заявки |
| Дубли транзакций (повторная загрузка) | ~5 300 | `DISTINCT ON (txn_id)` |

Откуда взят доход, видно в колонке `core.clients.income_source`, чтобы правка была прозрачной.

## Как подключиться

Параметры подключения задаются переменной окружения `DATABASE_URL`
(пример в `.env.example`). По умолчанию: `postgresql://postgres:postgres@localhost:5432/bank`.

Для просмотра таблиц удобно использовать DBeaver или pgAdmin.
