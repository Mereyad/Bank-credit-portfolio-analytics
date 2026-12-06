# Stage 6. A/B test of the credit card campaign

| | |
|---|---|
| Campaign | `CC_CROSS_SELL_2026_03`, March 2026 |
| Who | Active clients without a credit card, registered at least 90 days before the start (11,922 clients) |
| Treatment | Push notification with a personal credit card rate |
| Control | No communication |
| Split | Random, 50/50 |
| Primary metric | Conversion: opened a credit card within 30 days |
| Secondary metric | Spend on the new card within 30 days per client (including clients who did not convert) |
| Hypotheses | H0: conversion is the same in both groups. H1: it differs (two-sided test, α = 0.05) |

Code: [`src/bankanalytics/ab_test.py`](../src/bankanalytics/ab_test.py) (statistics) and
[`sql/analysis/06_ab_test.sql`](../sql/analysis/06_ab_test.sql) (group summaries).
Run with `python -m bankanalytics.ab_test`. Results: [`reports/ab_test/`](../reports/ab_test),
short summary: [`reports/ab_test/summary.md`](../reports/ab_test/summary.md).
The statistical functions are covered by unit tests in [`tests/test_ab_test.py`](../tests/test_ab_test.py).

## 1. Is the test valid?

**Sample ratio mismatch (SRM).** Control 5,989 vs treatment 5,933 (49.8% treatment).
Chi-square test p = 0.61, so the split matches the planned 50/50.

**Covariate balance.** The groups are almost identical before the campaign:

| | Control | Treatment | Standardized difference |
|---|---:|---:|---:|
| Average age | 39.1 | 39.1 | 0.00 |
| Median income, RUB | 63,400 | 64,300 | 0.02 |
| Bureau score | 646.4 | 646.0 | −0.01 |
| Salary clients | 38.7% | 39.0% | 0.01 |
| Has a deposit | 27.0% | 28.4% | 0.03 |
| Mass segment | 80.8% | 80.6% | — |

All standardized mean differences are far below 0.1, so randomization worked and any difference
in results can be attributed to the campaign.

## 2. Primary metric: conversion

| | Control | Treatment |
|---|---:|---:|
| Clients | 5,989 | 5,933 |
| Opened a card | 311 | 378 |
| Conversion | 5.19% | 6.37% |

- **Uplift: +1.18 percentage points** (95% CI +0.34 … +2.02), **relative lift +22.7%**.
- Two-proportion z-test: z = 2.76, **p = 0.006** → H0 is rejected, the effect is statistically significant.
- Bootstrap 95% CI (5,000 resamples): +0.34 … +2.00 p.p., the same as the analytical CI.
- Power of the test for the observed effect: 79%. The minimum detectable effect with 80% power was 1.14 p.p.,
  so the test was sized just right to detect an effect of this size.

## 3. Secondary metric: spend

Spend per client in 30 days: 945 RUB in control vs 1,322 RUB in treatment (**+40%**).
Spend is very skewed (94% of clients spend 0), so three tests were used:
Welch t-test p = 0.0008, Mann-Whitney U p = 0.005, bootstrap 95% CI for the difference +159 … +594 RUB.
All three agree: the campaign increases spend.

## 4. Segments

![A/B test uplift](../reports/figures/ab_test_uplift.png)

| Segment | Clients | Control | Treatment | Uplift | 95% CI | p (Holm) | Power |
|---|---:|---:|---:|---:|---|---:|---:|
| Mass | 9,623 | 5.39% | 6.69% | **+1.30 p.p.** | +0.34 … +2.25 | **0.023** | 76% |
| Affluent | 2,176 | 4.34% | 5.13% | +0.79 p.p. | −0.99 … +2.58 | 0.77 | 14% |
| Premium | 123 | 4.55% | 3.51% | −1.04 p.p. | −7.97 … +5.90 | 0.77 | 6% |

- Three segments mean three tests, so p-values are adjusted with the **Holm correction** to keep the overall
  false positive rate at 5%.
- The effect is **significant only in Mass**. In Affluent and Premium the test is underpowered (14% and 6%):
  "not significant" here means "not enough data", not "no effect".
- To detect the observed Affluent effect with 80% power, about 11,000 clients per group would be needed (5× more).

## 5. Business impact

On the 11,922 eligible clients, one campaign wave gives about **140 extra credit cards**
(95% CI 41 … 240) and about **4.5M RUB** of extra card spend in the first 30 days.

## 6. Recommendations

1. **Roll out the campaign to Mass clients**: the effect is proven (+1.3 p.p., +24% relative).
2. **Apply the stage 5 credit rules to the campaign audience.** Mass clients default twice as often as Affluent
   ones; offer the card only to clients with a bureau score of 600+ and DTI below 50%, otherwise extra cards
   may turn into extra defaults.
3. **Affluent and Premium: do not decide yet.** Run a longer test or include them in the next waves to collect
   enough data, or test a different offer (e.g. a premium card with travel benefits, their top spending category).
4. Only 41% of the treatment group opened the push. Test other channels (SMS, in-app banner) to reach the rest.
