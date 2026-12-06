# Stage 5. Delinquency and credit portfolio quality

Script: [`sql/analysis/05_delinquency.sql`](../sql/analysis/05_delinquency.sql).
It builds two marts and runs 12 analytical queries; results are saved to
[`reports/sql_results/`](../reports/sql_results) by `python -m bankanalytics.run_sql_analysis`.

| Mart | Content |
|---|---|
| `mart.loan_risk_base` | One row per loan: product, amount, region, segment, channel, income, DTI, bureau score, risk bands, RFM segment, `bad_12m` flag |
| `mart.vintage_curves` | Cumulative 90+ default rate by issue quarter and month on book |

## Two ways to measure risk

| Metric | Definition | Answers |
|---|---|---|
| **NPL ratio** (stock) | Balance 90+ days past due ÷ total outstanding balance, at a date | How healthy is the portfolio today? |
| **Bad rate 12m** (flow) | Share of loans that reached 90+ DPD within 12 months after issue | How risky are the loans we issue to a given group? |

The bad rate is computed only for loans issued on or before 2025-06-30, so every loan has a full
12 months of history. Comparing "ever defaulted" across groups would be biased: older loans simply
had more time to default. Average bad rate: **8.3%** on 24,884 loans.

## 1. Portfolio today (2026-06-30)

| Product | Balance, M RUB | % of portfolio | Current | 1–30 | 31–60 | 61–90 | NPL 90+ |
|---|---:|---:|---:|---:|---:|---:|---:|
| POS loan | 125 | 2.1 | 87.9 | 1.6 | 1.0 | 1.6 | **7.9** |
| Consumer loan | 1,812 | 31.2 | 94.6 | 1.2 | 0.4 | 0.5 | 3.3 |
| Refinancing | 620 | 10.7 | 93.7 | 1.5 | 1.2 | 0.5 | 3.1 |
| Credit card | 565 | 9.7 | 95.5 | 1.1 | 0.3 | 0.2 | 2.9 |
| Car loan | 903 | 15.6 | 97.3 | 0.5 | 0.2 | 0.1 | 1.8 |
| Mortgage | 1,784 | 30.7 | 98.9 | 0.6 | 0.5 | 0.0 | 0.1 |
| **Total** | **5,808** | 100 | 96.2 | 0.9 | 0.5 | 0.3 | **2.1** |

![NPL trend](../reports/figures/npl_trend.png)

NPL peaked at 3.6% after COVID and 4.3% after the 2022 shock, rose again to 3.4% in mid-2025 during
the high key rate period, and is now down to 2.1%. POS loans swing the most: up to 14% at the end of 2022.

**Roll rates** (last 12 months, `roll_rates`): 0.9% of current loans miss a payment each month.
Once a loan is late, it rarely recovers: 55% of 1–30 DPD loans roll to 31–60, 88% of 31–60 roll to 61–90,
and 93% of 61–90 roll to 90+. So **collections must act in the first 30 days**, when 36% still cure.

## 2. Vintage analysis

![Vintage curves](../reports/figures/vintage_curves.png)

| Issue year | Loans | MOB 6 | MOB 12 | MOB 18 | MOB 24 |
|---|---:|---:|---:|---:|---:|
| 2019 | 943 | 2.8 | 10.3 | 13.8 | 15.0 |
| 2020 | 1,969 | 3.5 | 8.7 | 10.9 | 12.3 |
| 2021 | 2,853 | 3.3 | 9.7 | 13.8 | 15.1 |
| 2022 | 3,550 | 3.7 | 8.1 | 10.4 | 11.3 |
| 2023 | 5,076 | 3.1 | 7.8 | 10.6 | 12.4 |
| 2024 | 6,341 | 3.4 | 8.8 | 11.5 | 13.6 |
| 2025 | 9,409 | 2.9 | 6.8 | — | — |

Loans issued right before a shock are the worst (2019 before COVID, 2021 before the 2022 shock).
The 2022 vintage is the best one: the bank tightened its approval policy that year.
The 2024 vintage worsened again under the high key rate, and 2025 is back to the best level so far.

## 3. Where delinquency is highest

**By product** (`bad_rate_by_product`): POS loans 12.8%, consumer 8.1%, refinancing 7.7%,
credit cards 5.9%, car loans 3.6%, mortgages 2.0%.

**By channel and segment** (`bad_rate_by_segment_channel`):

| Channel | Mass | Affluent | Total |
|---|---:|---:|---:|
| POS partner | 12.3 | 6.4 | **11.2** |
| Website | 11.5 | 5.3 | 10.3 |
| Mobile app | 9.7 | 4.4 | 8.7 |
| Branch | 9.6 | 3.9 | 8.6 |
| Salary project | 4.6 | 2.0 | **4.1** |

Mass clients default twice as often as Affluent ones in every channel. Salary project clients are the safest.

**By region** (`bad_rate_by_region`): Republic of Dagestan 14.4% (1.7× the bank average),
Rostov Oblast 11.2%, Khabarovsk Krai 10.6%, Republic of Bashkortostan 10.4%.
Moscow is the safest (5.9%, 0.7× average) and holds 31% of issued volume.

**By loan amount** (`bad_rate_by_amount`, quintiles inside each product): the **smallest** loans are the
riskiest, not the largest. POS: 19.8% in the smallest quintile vs 9.1% in the largest; consumer loans:
13.0% vs 5.7%; credit cards: 9.4% vs 3.9%. Small loans go to clients with lower income and scores.

![Bad rate by risk factor](../reports/figures/bad_rate_by_risk_factor.png)

**By borrower risk factor** (`bad_rate_by_risk_factors`):
- Bureau score is the strongest driver: 43% below 550, 23% at 550–599, 11% at 600–649, under 2% above 700.
- Debt-to-income: 5.6% below 20% vs 16.1% above 65%.
- Past delinquencies in the bureau: 6.2% with none, 12.2% with one, 22.6% with two.
- Income below 40K RUB: 13.8%; young borrowers 18–24: 14.5%; students 17.5%; unemployed 20.2%.
- RFM: on a fair 12-month basis, Lost card users default at 9.5% vs 6.9% for Champions.

## 4. Default concentration

`default_concentration` ranks product × score band × DTI band groups (≥ 200 loans) by **lift** =
share of bad loans ÷ share of loans.

| Group | Loans | Bad rate | Lift |
|---|---:|---:|---:|
| POS loan, score 550–599, DTI 35–50% | 236 | 32.2% | 4.0 |
| Consumer loan, score 550–599, DTI 50–65% | 217 | 29.5% | 3.7 |
| POS loan, score 550–599, DTI 20–35% | 391 | 26.3% | 3.3 |
| POS loan, score 550–599, DTI < 20% | 244 | 22.5% | 2.8 |
| Consumer loan, score 550–599, DTI 35–50% | 328 | 21.3% | 2.7 |

POS and consumer loans to borrowers with a bureau score of 550–599 are **8% of all loans but 25% of all
defaults**. At a 20–30% bad rate these loans lose money at any realistic interest rate.

## 5. Losses

Since 2019 the bank wrote off 630M RUB and recovered 158M RUB (25%). Net loss rate is 3.2% of issued volume:
4.7% for POS loans, 4.4% for consumer loans, 4.2% for credit cards, but only 1.5% for car loans and 0.6%
for mortgages thanks to collateral (50–68% recovery).

## Where to tighten

The effect of these rules is back-tested in
[`08_policy_simulation.sql`](../sql/analysis/08_policy_simulation.sql); final recommendations are in the
[README](../README.md#conclusions-and-recommendations).

1. **Raise the cut-off for POS and consumer loans to a bureau score of 600**, or require DTI below 35% for
   scores 550–599. These groups default at 20–32%.
2. **Lower the DTI limit for Mass clients from 65% to 50%**: the bad rate jumps above 50% DTI.
3. **POS partner and website channels**: stricter limits for new clients without a salary card;
   offer the salary card at issue.
4. **Regions**: risk premium or lower limits in Dagestan, Rostov Oblast, Khabarovsk Krai and Bashkortostan.
5. **Small POS loans (< 35K RUB)** have a 20% bad rate: review the partner programs that bring them.
6. **Collections**: start contact in the first days of delinquency; after 30 days most loans roll to default.
