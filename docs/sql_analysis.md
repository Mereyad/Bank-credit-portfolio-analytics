# Stage 3. SQL analysis: customer base, activity, cohorts and retention

All queries are in [`sql/analysis/`](../sql/analysis) and run on the cleaned `core` layer in PostgreSQL.
Run them all with `python -m bankanalytics.run_sql_analysis`: every query marked `-- name: <id>`
is saved to [`reports/sql_results/<id>.csv`](../reports/sql_results).

Report date: **2026-06-30**. 2026 contains January–June only.

## Definitions

| Term | Definition |
|---|---|
| Cohort | Month of client registration |
| Active client | Made at least one card transaction in the month |
| Month N retention | Active clients in month N after registration ÷ cohort size |
| Churned client | No card transactions in the last 90 days before the report date |

Month 0 (the registration month) is lower than month 1 because it is a partial month:
a client who joined on the 25th has only a few days to transact.

## 1. Customer base — `01_customer_base.sql`

| Query | Question | Techniques |
|---|---|---|
| `base_by_segment` | Size and profile of Mass / Affluent / Premium | LEFT JOIN, `PERCENTILE_CONT`, share of total via `SUM() OVER ()` |
| `base_by_federal_district` | Clients and loans by federal district | JOIN to region dictionary, window share |
| `base_growth_by_year` | New clients, running total, YoY growth | `SUM() OVER (ORDER BY)`, `LAG` |
| `channel_funnel` | Client → applied → approved → borrower by channel | LEFT JOIN, `COUNT(DISTINCT) FILTER` |
| `approval_by_product_year` | Approval rate and rate level by product and year | `AVG(boolean::int)` |
| `reject_reasons` | Main reasons for rejection inside each product | `SUM() OVER (PARTITION BY)` |

**Findings**
- Mass clients are 82% of the base, Affluent 17%, Premium 1%. Median income: 55K / 139K / 290K RUB.
- Deposits grow with the segment: 18% of Mass, 45% of Affluent and 74% of Premium clients have one.
- The Central district holds 31% of clients and about 45% of issued loan volume.
- Growth slowed from +41% (2020) to +3% (2025).
- About 59% of clients become borrowers, in every channel. Channels differ in loyalty, not in conversion (see retention).
- Credit policy tightened after 2022: mortgage approval fell from ~30–40% to ~14% in 2024–2025,
  and car loan approval from ~65% to ~45–48%. Average rates rose by 5–7 p.p. with the key rate.

## 2. Card activity and customer value — `02_customer_activity.sql`

| Query | Question | Techniques |
|---|---|---|
| `monthly_active_clients` | MAU, purchase turnover, MoM change, 3-month moving average | `LAG`, `AVG() OVER (ROWS BETWEEN 2 PRECEDING AND CURRENT ROW)`, named `WINDOW` |
| `top_categories_by_segment` | Top-3 spending categories per segment | `RANK() OVER (PARTITION BY)` |
| `pareto_turnover` | How concentrated is turnover? | `NTILE(10)`, cumulative share |
| `client_last_activity` | Days since the last transaction by segment | `ROW_NUMBER()` to pick the latest row |
| `repeat_borrowing` | How soon do clients take the next loan? | `LEAD`, `ROW_NUMBER` |

**Findings**
- MAU grew to ~15–16K active clients per month in 2025–2026 and has been flat since early 2026.
- Travel, marketplaces and supermarkets are the top-3 categories by turnover in every segment (~17–19% each).
- The top 10% of clients generate 37% of turnover over the last 12 months, the top 20% generate 55%.
- 56% of Mass clients had no transactions in the last 90 days, vs 52% in Affluent and Premium.
- 42–49% of borrowers take another loan; the median gap is ~13 months (20 months after a mortgage).

## 3. Cohorts and retention — `03_cohort_retention.sql`

The script first builds two marts that are reused by the dashboards later:

- `mart.client_monthly_activity` — one row per client per active month (≈817K rows);
- `mart.cohort_retention` — cohort month × month number → active clients and retention rate.

| Query | Question | Techniques |
|---|---|---|
| `cohort_retention_matrix` | Retention triangle for 2024–2025 cohorts, months 0–12 | Pivot with `MAX() FILTER (WHERE month_number = N)` |
| `retention_by_cohort_year` | Retention at months 1, 3, 6, 12, 24 by cohort year | Weighted average with `FILTER` |
| `retention_by_channel` | Does the acquisition channel affect retention? | Correlated `EXISTS`, only observed months counted |
| `retention_by_segment_and_product` | Do deposits / salary project keep clients? | `CASE` classification, `EXISTS` |
| `churn_by_registration_year` | Share of churned clients by year of joining | `NOT EXISTS` |

![Cohort retention heatmap](../reports/figures/cohort_retention_heatmap.png)

**Retention by cohort year, %**

| Cohort year | M1 | M3 | M6 | M12 | M24 |
|---|---:|---:|---:|---:|---:|
| 2019 | 85.0 | 81.6 | 74.8 | 64.6 | 47.3 |
| 2020 | 85.6 | 81.0 | 74.1 | 62.9 | 45.2 |
| 2021 | 84.0 | 80.5 | 74.2 | 63.2 | 47.1 |
| 2022 | 86.6 | 80.9 | 74.8 | 63.0 | 47.2 |
| 2023 | 84.9 | 80.6 | 74.4 | 63.2 | 46.0 |
| 2024 | 85.8 | 81.2 | 75.7 | 63.4 | 46.3 |
| 2025 | 86.4 | 81.5 | 75.7 | 64.9 | — |

**Retention by acquisition channel, %**

| Channel | M3 | M6 | M12 |
|---|---:|---:|---:|
| Salary project | 84.1 | 81.3 | 75.4 |
| Mobile app | 81.5 | 75.9 | 65.1 |
| Branch | 81.4 | 75.7 | 64.1 |
| Website | 78.6 | 69.1 | 53.3 |
| POS partner | 77.9 | 68.2 | 52.9 |

**Findings**
- About a third of clients become inactive within a year, and more than half within two years.
  The curve is almost the same for every cohort year, so churn is structural rather than caused by one event.
- The acquisition channel is the strongest driver: salary project clients keep 75% after 12 months,
  website and POS partner clients only 53%. These two channels bring "one-off" clients.
- Product depth retains clients: in the Mass segment, 12-month retention is 73% for salary clients,
  64% for depositors and 55–57% for card-only or loan-only clients. The same pattern holds in Affluent (83% vs 64%).

## Questions for the next stages

- Which of the inactive clients were valuable? → RFM segmentation (stage 4).
- Do website and POS clients, who churn faster, also default more? → delinquency analysis (stage 5).
