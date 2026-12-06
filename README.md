# Retail Bank: Customer Base & Credit Portfolio Analytics

An end-to-end data analytics portfolio project: from raw bank data to a PostgreSQL warehouse,
SQL analysis, customer segmentation, delinquency analysis, an A/B test, dashboards and
business recommendations.

## Executive summary

| Question | Answer |
|---|---|
| Whom to retain? | **2,079 valuable clients are slipping away** (At Risk + Can't Lose Them, 342M RUB of card turnover in 24 months). Win them back first, and grow the salary project: its clients keep 75% after a year vs 53% for website and POS clients. |
| Where to tighten? | **POS and consumer loans to borrowers with a bureau score below 600**: 9% of loans, 31% of defaults. Declining them would have cut the 12-month bad rate from 8.3% to 6.4% and avoided 22% of net losses while losing only 5% of volume. |
| Roll out the card campaign? | **Yes, for Mass clients with a score of 600+ and DTI below 50%**: conversion +1.18 p.p. (5.19% → 6.37%, p = 0.006). Keep testing Affluent and Premium. |

Details: [Conclusions and recommendations](#conclusions-and-recommendations).

## Business context

A retail bank serves about 40,000 individual clients. It issues consumer loans, credit cards,
POS loans, car loans, mortgages and refinancing loans, and clients use the bank's debit cards
for everyday purchases.

Over the last years the bank went through several stress periods (2020, 2022 and the high key
rate of 2024–2025). Retail management and the risk team want to understand from data
**which clients the bank should retain** and **where lending conditions should be tightened**.

## Business questions

### 1. Customer base
- Who are our clients: age, income, region, acquisition channel, segment?
- How is the base growing, and which channels bring the most clients?
- What share of clients stays active 3, 6 and 12 months after joining (cohort retention)?
- Does retention differ by acquisition channel and segment?

### 2. Customer value (RFM)
- Which clients generate the most card turnover?
- Which RFM segments does the base split into: Champions, Loyal, At Risk, Hibernating, Lost?
- Which valuable clients are we losing, and who should be retained first?

### 3. Credit portfolio
- What are the size and structure of the portfolio by product, region and segment?
- What share of the portfolio is 1–30, 31–60, 61–90 and 90+ days past due (NPL)?
- How does portfolio quality change over time, and how do loans issued in different years compare?

### 4. Delinquency
- In which segments, regions, products and channels is delinquency highest?
- How does risk depend on loan amount, income, debt burden and credit bureau score?
- Which borrower groups produce disproportionately many defaults compared to their share of loans?

### 5. Marketing campaign (A/B test)
- In March 2026 the bank offered a credit card to clients without one (push notification + personal rate).
  Half of the eligible clients were randomly assigned to a control group.
- Did the campaign increase conversion, and is the effect statistically significant?
- Does it work equally in the Mass, Affluent and Premium segments? Should it be rolled out?

### 6. Recommendations
- Whom to retain: which segments are valuable but leaving?
- Where to tighten: in which products, regions and borrower groups should the bank raise the
  approval threshold or lower limits?

## Data

Real bank data is protected by banking secrecy, so the project uses a **synthetic dataset**
created by [`generate_data.py`](src/bankanalytics/generate_data.py) (`seed=42`).
It is not random noise: realistic cause-and-effect logic is built in, and the analysis then has to find it.

- Default risk depends on the credit bureau score, debt-to-income, income, employment, product, channel and region.
- Delinquency evolves monthly: current → 1–30 → 31–60 → 61–90 → 90+ days → write-off, and some borrowers cure.
- Macro shocks in 2020, 2022 and 2024–2025 worsen the loans issued before them.
- Clients churn; card activity depends on the segment.
- The A/B test has a real but small effect that differs by segment.
- Data quality issues (missing values, duplicates, typos) are deliberately added to the raw data and cleaned during loading.

| Table | Rows | Description |
|---|---:|---|
| `clients` | ~40K | Client profile data |
| `applications` | ~59K | Loan applications and decisions |
| `loans` | ~37K | Issued loans |
| `loan_monthly_snapshots` | ~580K | Monthly loan snapshots: outstanding balance, days past due, payments |
| `card_transactions` | ~2.7M | Card transactions |
| `campaign_ab_test` | ~12K | Credit card campaign A/B test results |

Field descriptions: [docs/data_dictionary.md](docs/data_dictionary.md).
A small CSV sample to browse on GitHub: [data/sample](data/sample).

## Project stages

- [x] **1. Repository and business questions.** Project structure, README, data generator, data dictionary
- [x] **2. Loading into PostgreSQL.** Schema, keys, indexes, data profiling, cleaning and data quality checks
- [x] **3. SQL analysis.** JOINs, window functions, cohorts and customer retention
- [x] **4. RFM segmentation** of clients by card activity
- [x] **5. Delinquency analysis** by segment, region, product and loan amount
- [x] **6. A/B test** of the marketing campaign: hypothesis testing, confidence intervals, test power
- [x] **7. Dashboards:** interactive Streamlit app and a Power BI dashboard (KPIs, segments, portfolio)
- [x] **8. Conclusions and recommendations:** whom to retain, where to tighten, whether to roll out the campaign

## Tech stack

| Task | Tools |
|---|---|
| Data generation and preparation | Python, pandas, NumPy |
| Data warehouse and SQL analysis | PostgreSQL 16 |
| Analysis and visualization | Python (pandas, Matplotlib, Seaborn, Plotly), Jupyter |
| Statistics and A/B testing | SciPy, statsmodels |
| Dashboards | Streamlit, Plotly, Power BI |
| Code quality | pytest, ruff, GitHub Actions |

## Repository structure

```
├── data/
│   ├── raw/              # generated data (not stored in git, created by `make data`)
│   ├── processed/        # cleaned data
│   └── sample/           # small CSV sample
├── dashboard/            # Streamlit app (app.py) and CSV extracts for Streamlit and Power BI (data/)
├── docs/                 # data dictionary, database, findings of every stage, Power BI guide
├── sql/                  # schema, cleaning and data quality scripts
│   └── analysis/         # analytical SQL (3: cohorts, 4: RFM, 5: delinquency, 6: A/B, 7: dashboard views, 8: policy back-test)
├── src/bankanalytics/    # Python code: data generation, PostgreSQL loading, SQL runner, A/B test
├── reports/
│   ├── sql_results/      # results of every analytical query (CSV)
│   ├── ab_test/          # A/B test results and summary
│   └── figures/          # charts
├── tests/                # automated data checks
└── .github/workflows/    # CI: tests, database load and SQL analysis on every commit
```

## How to run

```bash
git clone https://github.com/<username>/bank-credit-portfolio-analytics.git
cd bank-credit-portfolio-analytics
python -m venv .venv
source .venv/bin/activate          # Windows: .venv\Scripts\activate
pip install -r requirements.txt
pip install -e .
python -m bankanalytics.generate_data      # create data in data/raw (~10 seconds)
pytest                                     # data integrity checks

docker compose up -d                       # start PostgreSQL in Docker
python -m bankanalytics.load_postgres      # load: raw → cleaning → core → checks (~1 minute)
python -m bankanalytics.run_sql_analysis   # stages 3-5: run all SQL analysis, save results and charts (~20 seconds)
python -m bankanalytics.ab_test            # stage 6: A/B test statistics
python -m bankanalytics.export_dashboard_data  # stage 7: export data for the dashboards
streamlit run dashboard/app.py             # stage 7: open the interactive dashboard
```

## Database

Data is loaded into PostgreSQL in three layers: `raw` (as is) → `core` (cleaned, with keys and
constraints) → `mart` (analytical tables). The raw data is profiled with SQL before cleaning,
and 11 automated data quality checks run after loading, also in GitHub Actions on every commit.

Details, ER diagram and the list of issues found: [docs/database.md](docs/database.md).

| Raw data issue | Fix |
|---|---|
| 150 duplicate clients, ~5,300 duplicate transactions | `ROW_NUMBER()` / `DISTINCT ON` |
| 6 spellings of region names | Region dictionary + alias table |
| Missing incomes and ×100 typos | Cross-check against income in the client's latest application |

## SQL analysis (stage 3)

16 analytical queries in [`sql/analysis/`](sql/analysis) answer the customer base questions.
Every result is saved to [`reports/sql_results/`](reports/sql_results).
Full findings: [docs/sql_analysis.md](docs/sql_analysis.md).

| SQL technique | Where it is used |
|---|---|
| `JOIN` / `LEFT JOIN` / `EXISTS` | Clients ↔ regions ↔ applications ↔ loans ↔ transactions |
| `GROUP BY` + `FILTER`, `CASE` | Funnels, approval rates, pivoting the cohort matrix |
| Window `SUM/AVG OVER` | Share of total, running totals, 3-month moving average, Pareto curve |
| `LAG` / `LEAD` | Year-over-year growth, month-over-month MAU, time to the next loan |
| `RANK` / `ROW_NUMBER` / `NTILE` | Top categories per segment, latest transaction, turnover deciles |
| `PERCENTILE_CONT` | Median income, median days since last activity |
| CTEs and `CREATE TABLE AS` | Reusable marts `mart.client_monthly_activity`, `mart.cohort_retention` |

![Cohort retention](reports/figures/cohort_retention_heatmap.png)

**Key findings**
- **Retention curve:** about 86% of clients are active in the first full month, 81% after 3 months,
  75% after 6, 64% after 12 and only ~46% after 24 months. The curve is stable across cohort years,
  so churn is structural, not a one-off.
- **The channel matters most:** 12-month retention is 75% for salary project clients, 64–65% for
  branch and mobile app, and only 53% for website and POS partner clients.
- **Products bind clients:** in the Mass segment, salary clients keep 73% after a year, depositors 64%,
  while card-only and loan-only clients keep 55–57%.
- **Turnover is concentrated:** the top 10% of clients generate 37% of card turnover and the top 20% generate 55%.
- **Credit policy tightened:** mortgage approval fell from ~30–40% (2019–2021) to ~14% (2024–2025),
  car loans from ~65% to ~45–48%, while average rates rose by 5–7 p.p. with the key rate.

## RFM segmentation (stage 4)

Every client gets Recency, Frequency and Monetary scores from card purchases over the last 24 months
and one of 9 segments. The result is stored in `mart.client_rfm` for the dashboards.
Method, segment rules and actions per segment: [docs/rfm_segmentation.md](docs/rfm_segmentation.md).

![RFM segments](reports/figures/rfm_segments.png)

**Key findings**
- **Champions** (22% of clients) generate **65% of card turnover**.
- **2,079 valuable clients are slipping away** (At Risk + Can't Lose Them): they spent 342M RUB
  over 24 months, 11% of turnover. A top-100 call list is in
  [`rfm_target_list_top100.csv`](reports/sql_results/rfm_target_list_top100.csv).
- "Can't Lose Them" are the richest group (median income 102K RUB, 47% Affluent/Premium),
  but only 23% receive their salary through the bank.
- 35% of salary project clients are Champions vs 13–14% for website and POS partner clients.
- Inactive card users default more often: 12.4% of loans of Lost clients reached 90+ days past due vs 7.7% for Champions.

## Delinquency analysis (stage 5)

Two views of risk: the **NPL ratio** (balance 90+ days past due ÷ total balance) for the portfolio today,
and the **12-month bad rate** (share of loans that reached 90+ DPD within a year of issue) to compare
borrower groups fairly. Also: vintage curves, roll-rate matrix, default concentration and losses.
Full analysis: [docs/delinquency_analysis.md](docs/delinquency_analysis.md).

![NPL trend](reports/figures/npl_trend.png)

![Bad rate by risk factor](reports/figures/bad_rate_by_risk_factor.png)

**Key findings**
- **Portfolio:** 5.8B RUB, NPL 2.1% (peaks: 3.6% after COVID, 4.3% after the 2022 shock).
  POS loans have the highest NPL (7.9%), mortgages the lowest (0.1%).
- **Products:** 12-month bad rate is 12.8% for POS loans, 8.1% for consumer loans, 2.0% for mortgages.
- **Borrowers:** bureau score is the strongest driver (43% bad rate below 550 vs under 2% above 700);
  DTI above 65% triples the risk compared to below 20%.
- **Loan amount:** the smallest loans are the riskiest (POS loans under 35K RUB: 20% bad rate).
- **Channels and regions:** POS partner (11.2%) and website (10.3%) vs salary project (4.1%);
  Dagestan is 1.7× the bank average, Moscow 0.7×.
- **Concentration:** POS and consumer loans to borrowers with a score of 550–599 are 8% of loans but 25% of defaults.
- **Vintages:** loans issued right before a shock are the worst; the 2022 vintage is the best after the approval policy was tightened.
- **Roll rates:** only 36% of 1–30 DPD loans cure; after 30 days almost all roll to default.

## A/B test (stage 6)

In March 2026, 11,922 clients without a credit card were randomly split 50/50; the treatment group got a
push notification with a personal rate. Statistical analysis in Python (SciPy, statsmodels):
SRM and covariate balance checks, two-proportion z-test, bootstrap confidence intervals,
Welch and Mann-Whitney tests for spend, Holm correction for segments, power and MDE.
Full report: [docs/ab_test.md](docs/ab_test.md).

![A/B test uplift](reports/figures/ab_test_uplift.png)

**Key findings**
- Randomization is valid: SRM p = 0.61, all covariates balanced.
- **Conversion 5.19% → 6.37%: +1.18 p.p. (95% CI +0.34 … +2.02), +23% relative, p = 0.006.**
- Spend per client +40% (p < 0.001, confirmed by Mann-Whitney and bootstrap).
- The effect is significant only for **Mass** (+1.30 p.p., Holm p = 0.023);
  Affluent and Premium samples are too small (power 14% and 6%).
- One wave brings about 140 extra cards and 4.5M RUB of extra spend in 30 days.
- **Recommendation:** roll out to Mass clients with a bureau score of 600+ and DTI below 50%
  (see stage 5); keep testing Affluent and Premium with a larger sample.

## Dashboards (stage 7)

**Streamlit app** (`dashboard/app.py`, Plotly): six tabs with filters by product, bank segment,
federal district and acquisition channel.

| Tab | What it shows |
|---|---|
| Overview | KPIs, portfolio and NPL trend, product mix, monthly active clients |
| Customers & retention | New clients by channel, regions, cohort retention heatmap |
| RFM segments | Segment sizes and value, list of valuable clients at risk of churn |
| Credit portfolio | DPD buckets, issued volume, vintage curves, losses |
| Delinquency | 12-month bad rate by product, channel, score, DTI, income, amount, region |
| A/B test | Conversion and spend uplift with confidence intervals, results by segment |

Run locally: `streamlit run dashboard/app.py`. It reads only CSV files from `dashboard/data/`,
so it can also be deployed for free on Streamlit Community Cloud.

![Streamlit dashboard](reports/figures/streamlit_dashboard.png)

**Power BI dashboard** (three pages: KPIs, Customers, Risk): built from
the same CSV extracts, with DAX measures for portfolio, NPL %, 12-month bad rate and active clients.
Step-by-step guide: [docs/power_bi_guide.md](docs/power_bi_guide.md).

| KPIs | Customers | Risk |
|---|---|---|
| ![Power BI KPIs](reports/figures/power_bi_kpis.png) | ![Power BI customers](reports/figures/power_bi_customers.png) | ![Power BI risk](reports/figures/power_bi_risk.png) |

The extracts come from PostgreSQL views `mart.v_dash_*`
([sql/analysis/07_dashboard_extracts.sql](sql/analysis/07_dashboard_extracts.sql)).

## Conclusions and recommendations

Based on stages 3–7. All numbers are reproducible: SQL in [`sql/analysis/`](sql/analysis),
results in [`reports/sql_results/`](reports/sql_results).

### 1. Whom to retain

| Priority | Who | Why | Action |
|---|---|---|---|
| 1 | **Can't Lose Them** (990 clients) | Were top spenders (avg 182K RUB in 24 months), now inactive; the richest group, 47% Affluent/Premium | Personal manager call, cashback offer, salary card transfer |
| 2 | **At Risk** (1,089 clients) | Avg 149K RUB in 24 months, activity is falling | Triggered push/SMS with a personal offer, category cashback |
| 3 | **Champions** (8,921 clients, 22%) | 65% of card turnover | Keep them: loyalty program, pre-approved limits (they also default less) |
| 4 | **Website and POS partner clients** | 12-month retention 53% vs 75% for salary clients | Offer a debit/salary card and the mobile app at onboarding |

- **The salary project is the best retention tool:** salary clients have the highest retention (75% after
  12 months), the largest share of Champions (35%) and the lowest bad rate (4.1%). Growing it improves both
  revenue and risk.
- **Churn is structural** (the retention curve is the same for every cohort year), so the fix is
  onboarding and product cross-sell, not one-off campaigns.
- A top-100 call list for the first wave: [`rfm_target_list_top100.csv`](reports/sql_results/rfm_target_list_top100.csv).

### 2. Where to tighten

Back-test of stricter rules on loans with 12 months of history
([`08_policy_simulation.sql`](sql/analysis/08_policy_simulation.sql)):

| Rule | Loans declined | Volume lost | Defaults avoided | Bad rate 12m | Net loss avoided |
|---|---|---|---|---|---|
| 1. POS/consumer loans, score < 600 | 9.2% | 4.9% | 30.5% | 8.3% → **6.4%** | 103M RUB (22%) |
| 2. Mass, DTI > 50%, score < 650 | 4.4% | 5.1% | 9.5% | 8.3% → 7.9% | 63M RUB (13%) |
| **Rules 1 + 2** | 13.7% | 10.0% | **40.0%** | 8.3% → **5.8%** | **165M RUB (35%)** |
| Mass, DTI > 50% (any score) | 12.8% | 17.2% | 21.9% | 8.3% → 7.4% | 125M RUB (27%) |

Recommendations:
1. **Raise the cut-off for POS and consumer loans to a bureau score of 600.** This is the best trade-off:
   one in three defaults avoided for 5% of volume.
2. **Limit DTI to 50% for Mass clients with a score below 650**, not for everyone: a blanket DTI limit
   costs 17% of volume for a smaller effect.
3. **POS partner and website channels:** lower first limits for new clients without a salary card
   (bad rate 11.2% and 10.3% vs 4.1% for salary clients); review partners that bring small POS loans
   under 35K RUB (20% bad rate).
4. **Regions:** risk premium or lower limits in Dagestan (1.7× the bank average), Rostov Oblast,
   Khabarovsk Krai and Bashkortostan.
5. **Collections:** contact borrowers in the first days of delinquency. Only 36% of 1–30 DPD loans cure,
   and after 30 days almost all roll to default.
6. **Monitor vintages:** loans issued right before a shock are the worst; tighten approval early when
   the key rate goes up, as in 2022 (the best vintage).

The approval cut-offs are a back-test on historical data. Before changing the policy, run them as a
challenger strategy on part of the flow and watch approval rate and 3-month delinquency.

### 3. Credit card campaign

- **Roll out to Mass clients** with a bureau score of 600+ and DTI below 50%: conversion +1.18 p.p.
  (+23%), spend +40%, about 140 extra cards and 4.5M RUB of extra spend per wave.
- **Affluent and Premium:** the effect is not proven (test power 14% and 6%). Repeat the test with a larger
  sample before rolling out.
- Use RFM to target: At Risk and Can't Lose Them clients without a credit card are a natural audience
  for the next wave.

### 4. What to monitor

The dashboards track the KPIs behind these recommendations: NPL % and 12-month bad rate by product,
channel and score band, monthly active clients, cohort retention and RFM segment sizes.

### Limitations

The data is synthetic, so the numbers show the method, not a real bank. The back-test ignores
interest income from declined loans and changes in client behaviour after a policy change.
