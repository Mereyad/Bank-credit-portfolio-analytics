# Словарь данных

Все данные синтетические и создаются скриптом `src/bankanalytics/generate_data.py` (seed = 42).
Отчётная дата портфеля: **30.06.2026**. Период: январь 2019 – июнь 2026.

## Схема связей

```
clients (1) ──< applications (1) ──? loans (1) ──< loan_monthly_snapshots
   │
   ├──< card_transactions
   └──? campaign_ab_test
```

## `clients` — клиенты банка (≈40 тыс.)

| Поле | Тип | Описание |
|---|---|---|
| client_id | int | ID клиента (PK) |
| registration_date | date | Дата прихода в банк |
| birth_date | date | Дата рождения |
| gender | text | Пол (М/Ж) |
| region | text | Регион (в сырых данных встречается разное написание) |
| education | text | Образование (есть пропуски) |
| marital_status | text | Семейное положение |
| dependents | int | Число иждивенцев |
| employment_type | text | Тип занятости |
| industry | text | Отрасль (для работающих) |
| work_experience_months | int | Стаж на текущем месте, мес. |
| monthly_income | float | Подтверждённый доход, руб./мес. (есть пропуски и выбросы-опечатки) |
| segment | text | Mass / Affluent / Premium |
| acquisition_channel | text | Канал привлечения |
| is_salary_client | bool | Зарплатный клиент |
| has_deposit | bool | Есть вклад |
| deposit_balance | float | Остаток на вкладах, руб. |
| bureau_score | int | Скоринговый балл БКИ при регистрации (300–850) |

## `applications` — кредитные заявки (≈59 тыс.)

| Поле | Тип | Описание |
|---|---|---|
| application_id | int | ID заявки (PK) |
| client_id | int | FK → clients |
| application_date | date | Дата заявки |
| product_type | text | Продукт: потребкредит, кредитная карта, POS, авто, ипотека, рефинансирование |
| requested_amount | float | Запрошенная сумма / лимит |
| term_months | int | Срок (для карты пусто) |
| interest_rate | float | Ставка, % годовых (зависит от ключевой ставки ЦБ и риска) |
| channel | text | Канал подачи |
| age_at_application | float | Возраст на дату заявки |
| monthly_income | float | Доход |
| existing_debt_payment | float | Платежи по другим кредитам, руб./мес. |
| dti | float | Показатель долговой нагрузки (ПДН) с учётом нового кредита |
| bureau_score | int | Балл БКИ на дату заявки |
| bki_delinquencies_24m | int | Число просрочек в БКИ за 24 мес. |
| bki_inquiries_6m | int | Число запросов в БКИ за 6 мес. |
| n_prev_loans_bank | int | Число предыдущих кредитов в банке |
| decision | text | Одобрено / Отказ |
| reject_reason | text | Причина отказа |
| is_issued | bool | Кредит выдан (клиент воспользовался одобрением) |

## `loans` — выданные кредиты (≈37 тыс.)

| Поле | Тип | Описание |
|---|---|---|
| loan_id | int | ID кредита (PK) |
| application_id | int | FK → applications |
| client_id | int | FK → clients |
| product_type | text | Продукт |
| issue_date | date | Дата выдачи |
| amount | float | Сумма кредита / лимит карты |
| credit_limit | float | Лимит (только карты) |
| term_months | int | Срок |
| interest_rate | float | Ставка, % |
| monthly_payment | float | Аннуитетный платёж |
| is_secured | bool | Обеспеченный кредит (авто, ипотека) |
| status | text | Активен / Просрочка / Дефолт (90+) / Погашен / Досрочно погашен / Закрыт / Списан |
| close_date | date | Дата закрытия или списания |
| first_default_mob | int | Месяц жизни кредита (MOB), когда впервые достигнута просрочка 90+ |
| max_dpd_bucket_ever | text | Худший DPD-бакет за историю |
| writeoff_amount | float | Сумма списания |
| recovered_amount | float | Взыскано после списания |

## `loan_monthly_snapshots` — помесячные срезы кредитов (≈590 тыс.)

| Поле | Тип | Описание |
|---|---|---|
| loan_id | int | FK → loans |
| report_month | date | Конец отчётного месяца |
| mob | int | Month on book: месяц жизни кредита |
| dpd | int | Дней просрочки на конец месяца |
| outstanding_principal | float | Остаток основного долга |
| overdue_amount | float | Просроченная задолженность |
| scheduled_payment | float | Платёж по графику |
| actual_payment | float | Фактический платёж |
| is_written_off | bool | Кредит списан в этом месяце |

## `card_transactions` — транзакции по картам (≈2,7 млн)

| Поле | Тип | Описание |
|---|---|---|
| txn_id | int | ID транзакции |
| client_id | int | FK → clients |
| txn_datetime | timestamp | Дата и время |
| amount | float | Сумма, руб. (возвраты отрицательные) |
| mcc_category | text | Категория покупки |
| channel | text | POS-терминал / Онлайн / Банкомат |
| txn_type | text | Покупка / Возврат / Снятие наличных / Перевод |

## `campaign_ab_test` — A/B-тест кампании (≈12 тыс.)

Кампания кросс-продажи кредитной карты, март 2026. Рандомизация 50/50 среди активных клиентов без кредитной карты.

| Поле | Тип | Описание |
|---|---|---|
| client_id | int | FK → clients |
| campaign_id | text | ID кампании |
| assignment_date | date | Дата назначения в группу |
| group | text | control / treatment |
| segment | text | Сегмент клиента на дату теста |
| push_opened | bool | Открыл push (только treatment) |
| converted_30d | bool | Оформил карту в течение 30 дней |
| card_spend_30d | float | Траты по новой карте за 30 дней |

## Заложенные проблемы качества (в `data/raw`)

* ~2,5% пропусков в `monthly_income`, ~1,5% в `education`;
* ~0,2% доходов введены ×100 (опечатка в копейках);
* разное написание регионов («г. Москва», «москва», «СПб», «Татарстан»…);
* 150 дублей клиентов, ~0,2% дублей транзакций.

Запуск с флагом `--clean` генерирует данные без этих проблем.
