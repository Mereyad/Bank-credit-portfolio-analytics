# Stage 4. RFM segmentation

Script: [`sql/analysis/04_rfm_segmentation.sql`](../sql/analysis/04_rfm_segmentation.sql).
It builds the mart `mart.client_rfm` (one row per client with R, F, M scores and a segment)
and runs the analytical queries. Results are saved to [`reports/sql_results/`](../reports/sql_results)
by `python -m bankanalytics.run_sql_analysis`.

## Method

Report date: **2026-06-30**. Base: 40,000 clients registered before April 2026.
Only purchases are counted; refunds are netted out of the amount.

| Metric | Definition | Score 1..5 (5 = best) |
|---|---|---|
| **R**ecency | Days since the last purchase | Business thresholds: ≤30 days = 5, 31–60 = 4, 61–120 = 3, 121–240 = 2, >240 = 1 |
| **F**requency | Purchases in the last 24 months | Quintiles (`NTILE(5)`) among clients with purchases |
| **M**onetary | Net purchase amount in the last 24 months, RUB | Quintiles (`NTILE(5)`) among clients with purchases |

Why fixed thresholds for R: more than 40% of clients have not used their card for years.
With quintiles, R = 2 would mean "inactive for 2–3 years", which is not useful for retention.
Fixed day thresholds match how a CRM team works ("no purchases for 4–8 months").

Clients with no purchases in 24 months get R = F = M = 1.

Segments are assigned from R and FM = round((F + M) / 2):

| Segment | Rule | Meaning |
|---|---|---|
| Champions | R 5, FM ≥ 4 | Buy recently, often and a lot |
| Loyal | R 3–4, FM ≥ 4 | High value, slightly less recent |
| Potential Loyalists | R 4–5, FM 2–3 | Recent, medium value: can be grown |
| New / Promising | R 5, FM 1 | Very recent, low value so far |
| Need Attention | R 3, FM 2–3 | Average on everything |
| At Risk | R 2, FM ≥ 3 | Valuable, but no purchases for 4–8 months |
| Can't Lose Them | R 1, FM ≥ 4 | Top value, but no purchases for 8+ months |
| Hibernating | R 1–2, FM 2, or R 1, FM 3 | Medium/low value and inactive |
| Lost | Everything else | No purchases for 2 years, or inactive with the lowest value |

## Results

![RFM segments](../reports/figures/rfm_segments.png)

| Segment | Clients | % of clients | % of turnover | Avg recency, days | Avg purchases (24m) | Avg turnover (24m), RUB |
|---|---:|---:|---:|---:|---:|---:|
| Champions | 8,921 | 22.3 | 65.1 | 9 | 70.1 | 224,520 |
| Can't Lose Them | 990 | 2.5 | 5.8 | 375 | 49.0 | 181,692 |
| Loyal | 1,093 | 2.7 | 5.8 | 60 | 53.5 | 163,571 |
| At Risk | 1,089 | 2.7 | 5.3 | 180 | 47.8 | 148,778 |
| Potential Loyalists | 5,984 | 15.0 | 10.5 | 17 | 23.0 | 53,798 |
| Need Attention | 574 | 1.4 | 1.0 | 86 | 22.0 | 51,273 |
| Hibernating | 3,207 | 8.0 | 5.0 | 417 | 18.2 | 47,899 |
| New / Promising | 1,021 | 2.6 | 0.4 | 12 | 7.4 | 13,310 |
| Lost | 17,121 | 42.8 | 1.1 | 1,235 | 1.0 | 1,937 |

### Queries

| Query | Question | Techniques |
|---|---|---|
| `rfm_score_thresholds` | What does each score mean in days, purchases, rubles? | `UNION ALL`, `MIN/MAX` per score |
| `rfm_segments` | Size and value of each segment | Window share of total |
| `rfm_segment_profile` | Income, bank segment, salary / deposit / loan holding by RFM segment | JOIN, `PERCENTILE_CONT`, correlated `EXISTS` |
| `rfm_by_channel` | RFM mix by acquisition channel | Conditional averages (pivot) |
| `rfm_credit_risk` | Do inactive clients also repay worse? | JOIN to loans |
| `rfm_retention_targets` | How much turnover is at stake in At Risk / Can't Lose Them? | `ROW_NUMBER() OVER (PARTITION BY ...)` |
| `rfm_target_list_top100` | Top-100 clients for the retention team to call first | `ORDER BY ... LIMIT` |

## Findings

- **Turnover is concentrated in Champions:** 22% of clients make 65% of card turnover over 24 months.
- **2,079 valuable clients are slipping away** (At Risk + Can't Lose Them, 5% of clients). Over the last
  24 months they spent 342M RUB, 11% of total turnover. The top 500 clients in each of the two segments account for 246M RUB.
- **Can't Lose Them are the richest group:** median income 102K RUB vs 73K for Champions,
  47% are Affluent or Premium. Only 23% are salary clients, vs 40% among Champions.
- **The salary project creates Champions:** 35% of salary project clients are Champions vs 13–14%
  for website and POS partner clients, where about 64% are Lost or Hibernating.
- **Inactive card users are also riskier borrowers:** 12.4% of loans of Lost clients reached 90+ days past due
  vs 7.7% for Champions and 5.9% for Potential Loyalists. (Part of the gap comes from older loans
  having a longer history, so this is examined in stage 5.)

## What the bank should do

| Segment | Action |
|---|---|
| Champions | Keep: premium cashback, priority service; offer a deposit or investment products |
| Can't Lose Them, At Risk | Personal call from the retention team, win-back offer (increased cashback, rate on a deposit), starting with `rfm_target_list_top100` |
| Potential Loyalists, New | Grow: onboarding campaigns, salary card transfer offer, cashback categories |
| Hibernating | Low-cost reactivation (push / email) |
| Lost | No marketing spend; review credit limits |
