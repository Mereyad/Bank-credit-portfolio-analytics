# Power BI dashboard

The Power BI report uses the CSV extracts in `dashboard/data/`, so no database is
needed. The extracts are produced by `python -m bankanalytics.export_dashboard_data`
from the PostgreSQL marts (views `mart.v_dash_*` in `sql/analysis/07_dashboard_extracts.sql`).

## 1. Load the data (Power BI Desktop, Windows)

1. **Home → Get data → Text/CSV**, pick `dashboard/data/loans.csv` → **Load**.
2. Repeat for `clients.csv`, `portfolio_monthly.csv`, `activity_monthly.csv`,
   `cohort_retention.csv`, `vintage_curves.csv`.
3. If dates or decimals look wrong: **Transform data → File → Options → Regional settings →
   Locale = English (United States)**, then **Close & Apply**.

## 2. Relationship

**Model view**: drag `clients[client_id]` onto `loans[client_id]`
(one-to-many, single direction). Other tables are already aggregated and stand alone.

## 3. Measures (Home → New measure)

```DAX
Portfolio = SUM ( loans[balance_now] )
NPL balance = CALCULATE ( [Portfolio], loans[is_npl_now] = TRUE () )
NPL % = DIVIDE ( [NPL balance], [Portfolio] )
Loans issued = COUNTROWS ( loans )
Issued volume = SUM ( loans[amount] )
Bad rate 12m =
    DIVIDE (
        CALCULATE ( COUNTROWS ( loans ), loans[bad_12m] = TRUE (), loans[has_12m_history] = TRUE () ),
        CALCULATE ( COUNTROWS ( loans ), loans[has_12m_history] = TRUE () )
    )
Clients = COUNTROWS ( clients )
Active clients % = DIVIDE ( CALCULATE ( [Clients], clients[is_active_90d] = TRUE () ), [Clients] )
Net loss = SUM ( loans[writeoff_amount] ) - SUM ( loans[recovered_amount] )
```

Format `NPL %`, `Bad rate 12m` and `Active clients %` as percentages.

## 4. Pages

| Page | Visuals |
|---|---|
| **KPIs** | Cards: Portfolio, NPL %, Bad rate 12m, Clients, Active clients %. Line: `portfolio_monthly[balance]` and `balance_90plus` by `report_month`. Slicers: product_type, bank_segment, federal_district |
| **Customers & segments** | Bar: Clients by `rfm_segment`. Stacked bar: Clients by `acquisition_channel` × `bank_segment`. Matrix: `cohort_retention` (rows cohort_month, columns month_number, values retention_rate, conditional formatting) |
| **Credit portfolio & risk** | Bar: Bad rate 12m by `product_type`, `score_band`, `dti_band`. Map or bar: NPL % by `region`. Line: `vintage_curves[cumulative_default_rate]` by `mob`, legend `issue_quarter` |

## 5. Save

Save the report as `dashboard/bank_portfolio.pbix` and save a screenshot of each page to
`reports/figures/`: `power_bi_kpis.png`, `power_bi_customers.png`, `power_bi_risk.png`. To share it online, use **Publish to web**
in the Power BI service (optional).
