# Data dictionary

All data is synthetic and created by `src/bankanalytics/generate_data.py` (seed = 42).
Portfolio report date: **2026-06-30**. Period: January 2019 – June 2026.

## Relationships

```
clients (1) ──< applications (1) ──? loans (1) ──< loan_monthly_snapshots
   │
   ├──< card_transactions
   └──? campaign_ab_test
```

## `clients` — bank clients (~40K)

| Field | Type | Description |
|---|---|---|
| client_id | int | Client ID (PK) |
| registration_date | date | Date the client joined the bank |
| birth_date | date | Date of birth |
| gender | text | Gender (M / F) |
| region | text | Region (spelled inconsistently in the raw data) |
| education | text | Education (has missing values) |
| marital_status | text | Marital status |
| dependents | int | Number of dependents |
| employment_type | text | Employment type |
| industry | text | Industry (employed clients only) |
| work_experience_months | int | Months at the current job |
| monthly_income | float | Verified monthly income, RUB (has missing values and typo outliers) |
| segment | text | Mass / Affluent / Premium |
| acquisition_channel | text | Branch / Mobile app / Website / POS partner / Salary project |
| is_salary_client | bool | Receives salary through the bank |
| has_deposit | bool | Has a deposit |
| deposit_balance | float | Deposit balance, RUB |
| bureau_score | int | Credit bureau score at registration (300–850) |

## `applications` — loan applications (~59K)

| Field | Type | Description |
|---|---|---|
| application_id | int | Application ID (PK) |
| client_id | int | FK → clients |
| application_date | date | Application date |
| product_type | text | Consumer loan, Credit card, POS loan, Car loan, Mortgage, Refinancing |
| requested_amount | float | Requested amount / card limit |
| term_months | int | Term (empty for credit cards) |
| interest_rate | float | Annual rate, % (depends on the key rate and client risk) |
| channel | text | Application channel |
| age_at_application | float | Age at application |
| monthly_income | float | Income |
| existing_debt_payment | float | Payments on other loans, RUB per month |
| dti | float | Debt-to-income ratio including the new loan |
| bureau_score | int | Credit bureau score at application |
| bki_delinquencies_24m | int | Delinquencies in the credit bureau over 24 months |
| bki_inquiries_6m | int | Credit bureau inquiries over 6 months |
| n_prev_loans_bank | int | Previous loans with this bank |
| decision | text | Approved / Rejected |
| reject_reason | text | Reason for rejection |
| is_issued | bool | Loan issued (the client took the approved loan) |

## `loans` — issued loans (~37K)

| Field | Type | Description |
|---|---|---|
| loan_id | int | Loan ID (PK) |
| application_id | int | FK → applications |
| client_id | int | FK → clients |
| product_type | text | Product |
| issue_date | date | Issue date |
| amount | float | Loan amount / card limit |
| credit_limit | float | Limit (credit cards only) |
| term_months | int | Term |
| interest_rate | float | Rate, % |
| monthly_payment | float | Annuity payment |
| is_secured | bool | Secured loan (car loan, mortgage) |
| status | text | Active / Delinquent / Default (90+) / Repaid / Prepaid / Closed / Written off |
| close_date | date | Close or write-off date |
| first_default_mob | int | Month on book when the loan first reached 90+ days past due |
| max_dpd_bucket_ever | text | Worst DPD bucket in the loan's history |
| writeoff_amount | float | Amount written off |
| recovered_amount | float | Amount recovered after write-off |

## `loan_monthly_snapshots` — monthly loan snapshots (~580K)

| Field | Type | Description |
|---|---|---|
| loan_id | int | FK → loans |
| report_month | date | Month end |
| mob | int | Month on book: loan age in months |
| dpd | int | Days past due at month end |
| outstanding_principal | float | Outstanding principal |
| overdue_amount | float | Overdue amount |
| scheduled_payment | float | Scheduled payment |
| actual_payment | float | Actual payment |
| is_written_off | bool | Loan written off this month |

## `card_transactions` — card transactions (~2.7M)

| Field | Type | Description |
|---|---|---|
| txn_id | int | Transaction ID |
| client_id | int | FK → clients |
| txn_datetime | timestamp | Date and time |
| amount | float | Amount, RUB (refunds are negative) |
| mcc_category | text | Merchant category |
| channel | text | POS terminal / Online / ATM |
| txn_type | text | Purchase / Refund / Cash withdrawal / Transfer |

## `campaign_ab_test` — campaign A/B test (~12K)

Credit card cross-sell campaign, March 2026. 50/50 randomization among active clients without a credit card.

| Field | Type | Description |
|---|---|---|
| client_id | int | FK → clients |
| campaign_id | text | Campaign ID |
| assignment_date | date | Date of assignment to a group |
| group | text | control / treatment |
| segment | text | Client segment at the test date |
| push_opened | bool | Opened the push notification (treatment only) |
| converted_30d | bool | Opened a credit card within 30 days |
| card_spend_30d | float | Spend on the new card within 30 days |

## Data quality issues added on purpose (in `data/raw`)

* ~2.5% missing `monthly_income`, ~1.5% missing `education`;
* ~0.2% of incomes entered ×100 (typo: kopecks instead of rubles);
* different spellings of regions ("Moscow City", "moscow", "SPb", "Tatarstan", ...);
* 150 duplicate clients and ~0.2% duplicate transactions.

Run the generator with `--clean` to get data without these issues.
