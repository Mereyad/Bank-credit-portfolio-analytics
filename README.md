# Retail Bank: Customer Base & Credit Portfolio Analytics

An end-to-end data analytics portfolio project: from raw bank data to a PostgreSQL warehouse,
SQL analysis, customer segmentation, delinquency analysis, an A/B test, dashboards and
business recommendations.

> 🚧 Work in progress. Sections are added stage by stage (see "Project stages").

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
- [ ] **5. Delinquency analysis** by segment, region, product and loan amount
- [ ] **6. A/B test** of the marketing campaign: hypothesis testing, confidence intervals, test power
- [ ] **7. Dashboards:** interactive Streamlit app and a Tableau Public / Power BI dashboard (KPIs, segments, portfolio)
- [ ] **8. Conclusions and recommendations:** whom to retain, where to tighten, whether to roll out the campaign

## Tech stack

| Task | Tools |
|---|---|
| Data generation and preparation | Python, pandas, NumPy |
| Data warehouse and SQL analysis | PostgreSQL 16 (Docker or local install) |
| Analysis and visualization | Python (pandas, Matplotlib, Seaborn, Plotly), Jupyter |
| Statistics and A/B testing | SciPy, statsmodels |
| Dashboards | Streamlit, Tableau Public / Power BI |
| Code quality | pytest, ruff, GitHub Actions |

## Repository structure

```
├── data/
│   ├── raw/              # generated data (not stored in git, created by `make data`)
│   ├── processed/        # cleaned data
│   └── sample/           # small CSV sample
├── docs/                 # data dictionary, database, SQL analysis and RFM findings
├── sql/                  # schema, cleaning and data quality scripts
│   └── analysis/         # analytical SQL queries (stage 3: cohorts, stage 4: RFM)
├── src/bankanalytics/    # Python code: data generation, PostgreSQL loading, SQL runner
├── reports/
│   ├── sql_results/      # results of every analytical query (CSV)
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

docker compose up -d                       # start PostgreSQL (or install it locally)
python -m bankanalytics.load_postgres      # load: raw → cleaning → core → checks (~1 minute)
python -m bankanalytics.run_sql_analysis   # stages 3-4: run SQL analysis and RFM, save results (~15 seconds)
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

## Conclusions and recommendations

_Will be added at stage 8._
