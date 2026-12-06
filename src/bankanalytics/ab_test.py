"""Stage 6: statistical analysis of the credit card cross-sell A/B test.

Steps
1. Sample ratio mismatch (SRM): chi-square test that the split is really 50/50.
2. Covariate balance: standardized mean differences of client characteristics.
3. Primary metric (conversion): two-proportion z-test, 95% CI for the absolute
   difference, relative lift, plus a bootstrap CI as a robustness check.
4. Secondary metric (spend per client): Welch t-test, Mann-Whitney U test and
   a bootstrap CI (spend is very skewed: most clients spend 0).
5. Segments: the same z-test for Mass / Affluent / Premium with the Holm
   correction for multiple comparisons.
6. Power: power of the test actually run, minimum detectable effect (MDE) and
   the sample size needed to detect the observed effect per segment.

Results go to reports/ab_test/ (CSV + summary.md) and reports/figures/.
Run:  python -m bankanalytics.ab_test
"""
from __future__ import annotations

import numpy as np
import pandas as pd
from scipy import stats
from statsmodels.stats.multitest import multipletests
from statsmodels.stats.power import NormalIndPower
from statsmodels.stats.proportion import proportion_effectsize

from bankanalytics.config import FIGURES_DIR, PROJECT_ROOT, SEED
from bankanalytics.db import connect

OUT_DIR = PROJECT_ROOT / "reports" / "ab_test"
ALPHA = 0.05

QUERY = """
SELECT a.client_id, a.ab_group, a.segment, a.push_opened, a.converted_30d, a.card_spend_30d,
       DATE_PART('year', AGE(DATE '2026-03-01', c.birth_date)) AS age,
       c.monthly_income, c.bureau_score, c.is_salary_client, c.has_deposit
FROM core.ab_campaign a
JOIN core.clients c USING (client_id)
"""


# ---------------------------------------------------------------------------
# Statistical helpers (pure functions, covered by tests)
# ---------------------------------------------------------------------------
def srm_test(n_control: int, n_treatment: int, expected_share: float = 0.5) -> float:
    """p-value of the chi-square test that the observed split matches the planned one."""
    total = n_control + n_treatment
    expected = [total * (1 - expected_share), total * expected_share]
    return float(stats.chisquare([n_control, n_treatment], expected).pvalue)


def two_proportion_ztest(x_c: int, n_c: int, x_t: int, n_t: int, alpha: float = ALPHA) -> dict:
    """Two-sided z-test for the difference of two proportions (treatment - control)."""
    p_c, p_t = x_c / n_c, x_t / n_t
    p_pool = (x_c + x_t) / (n_c + n_t)
    se_pool = np.sqrt(p_pool * (1 - p_pool) * (1 / n_c + 1 / n_t))
    z = (p_t - p_c) / se_pool if se_pool > 0 else 0.0
    p_value = 2 * (1 - stats.norm.cdf(abs(z)))
    se_diff = np.sqrt(p_c * (1 - p_c) / n_c + p_t * (1 - p_t) / n_t)  # unpooled SE for the CI
    z_crit = stats.norm.ppf(1 - alpha / 2)
    diff = p_t - p_c
    return {
        "control_rate": p_c,
        "treatment_rate": p_t,
        "abs_diff": diff,
        "ci_low": diff - z_crit * se_diff,
        "ci_high": diff + z_crit * se_diff,
        "rel_lift": diff / p_c if p_c > 0 else np.nan,
        "z": z,
        "p_value": p_value,
    }


def bootstrap_diff_ci(control: np.ndarray, treatment: np.ndarray, n_boot: int = 5000,
                      alpha: float = ALPHA, seed: int = SEED) -> tuple[float, float]:
    """Percentile bootstrap CI for the difference of means (treatment - control)."""
    rng = np.random.default_rng(seed)
    c_idx = rng.integers(0, len(control), (n_boot, len(control)))
    t_idx = rng.integers(0, len(treatment), (n_boot, len(treatment)))
    diffs = treatment[t_idx].mean(axis=1) - control[c_idx].mean(axis=1)
    return float(np.quantile(diffs, alpha / 2)), float(np.quantile(diffs, 1 - alpha / 2))


def standardized_mean_difference(control: np.ndarray, treatment: np.ndarray) -> float:
    """SMD = (mean_t - mean_c) / pooled SD. |SMD| < 0.1 means the groups are balanced."""
    pooled = np.sqrt((np.var(control, ddof=1) + np.var(treatment, ddof=1)) / 2)
    return float((np.mean(treatment) - np.mean(control)) / pooled) if pooled > 0 else 0.0


def mde_for_proportion(base_rate: float, n_per_group: int, alpha: float = ALPHA, power: float = 0.8) -> float:
    """Minimum detectable absolute uplift for a two-sided test with equal groups."""
    z = stats.norm.ppf(1 - alpha / 2) + stats.norm.ppf(power)
    return float(z * np.sqrt(2 * base_rate * (1 - base_rate) / n_per_group))


def required_n_per_group(p_c: float, p_t: float, alpha: float = ALPHA, power: float = 0.8) -> float:
    """Clients per group needed to detect the change p_c -> p_t."""
    if p_t == p_c:
        return np.inf
    effect = abs(proportion_effectsize(p_t, p_c))
    return float(NormalIndPower().solve_power(effect_size=effect, alpha=alpha, power=power, ratio=1.0))


def achieved_power(p_c: float, p_t: float, n_c: int, n_t: int, alpha: float = ALPHA) -> float:
    effect = abs(proportion_effectsize(p_t, p_c))
    return float(NormalIndPower().power(effect_size=effect, nobs1=n_c, alpha=alpha, ratio=n_t / n_c))


# ---------------------------------------------------------------------------
# Analysis
# ---------------------------------------------------------------------------
def load_data() -> pd.DataFrame:
    with connect() as conn, conn.cursor() as cur:
        cur.execute(QUERY)
        cols = [d[0] for d in cur.description]
        df = pd.DataFrame(cur.fetchall(), columns=cols)
    for col in ["age", "monthly_income", "card_spend_30d"]:
        df[col] = df[col].astype(float)
    return df


def analyse(df: pd.DataFrame) -> dict[str, pd.DataFrame]:
    c, t = df[df["ab_group"] == "control"], df[df["ab_group"] == "treatment"]
    results: dict[str, pd.DataFrame] = {}

    # 1. SRM
    results["srm"] = pd.DataFrame([{
        "control_clients": len(c), "treatment_clients": len(t),
        "treatment_share": len(t) / len(df), "p_value": srm_test(len(c), len(t)),
    }])

    # 2. Covariate balance
    balance = []
    for col in ["age", "monthly_income", "bureau_score", "is_salary_client", "has_deposit"]:
        cc, tt = c[col].dropna().astype(float).to_numpy(), t[col].dropna().astype(float).to_numpy()
        balance.append({"variable": col, "control_mean": cc.mean(), "treatment_mean": tt.mean(),
                        "smd": standardized_mean_difference(cc, tt)})
    results["balance"] = pd.DataFrame(balance)

    # 3. Conversion (primary metric)
    conv = two_proportion_ztest(int(c["converted_30d"].sum()), len(c), int(t["converted_30d"].sum()), len(t))
    b_low, b_high = bootstrap_diff_ci(c["converted_30d"].astype(float).to_numpy(),
                                      t["converted_30d"].astype(float).to_numpy())
    conv.update({"metric": "conversion_30d", "control_n": len(c), "treatment_n": len(t),
                 "bootstrap_ci_low": b_low, "bootstrap_ci_high": b_high,
                 "power": achieved_power(conv["control_rate"], conv["treatment_rate"], len(c), len(t)),
                 "mde_abs": mde_for_proportion(conv["control_rate"], min(len(c), len(t)))})

    # 4. Spend per client (secondary metric)
    sc, st = c["card_spend_30d"].to_numpy(), t["card_spend_30d"].to_numpy()
    welch = stats.ttest_ind(st, sc, equal_var=False)
    mw = stats.mannwhitneyu(st, sc, alternative="two-sided")
    s_low, s_high = bootstrap_diff_ci(sc, st)
    spend = {"metric": "spend_per_client_30d", "control_mean": sc.mean(), "treatment_mean": st.mean(),
             "abs_diff": st.mean() - sc.mean(), "rel_lift": (st.mean() - sc.mean()) / sc.mean(),
             "welch_t": welch.statistic, "welch_p_value": welch.pvalue, "mannwhitney_p_value": mw.pvalue,
             "bootstrap_ci_low": s_low, "bootstrap_ci_high": s_high}
    results["primary"] = pd.DataFrame([conv])
    results["secondary"] = pd.DataFrame([spend])

    # 5. Segments with Holm correction
    seg_rows = []
    for seg, g in df.groupby("segment"):
        gc, gt = g[g["ab_group"] == "control"], g[g["ab_group"] == "treatment"]
        r = two_proportion_ztest(int(gc["converted_30d"].sum()), len(gc), int(gt["converted_30d"].sum()), len(gt))
        r.update({"segment": seg, "control_n": len(gc), "treatment_n": len(gt),
                  "power": achieved_power(r["control_rate"], r["treatment_rate"], len(gc), len(gt))
                  if r["abs_diff"] != 0 else np.nan,
                  "mde_abs": mde_for_proportion(r["control_rate"], min(len(gc), len(gt))),
                  "n_needed_per_group": required_n_per_group(r["control_rate"], r["treatment_rate"])})
        seg_rows.append(r)
    seg_df = pd.DataFrame(seg_rows)
    seg_df["p_value_holm"] = multipletests(seg_df["p_value"], method="holm")[1]
    seg_df["significant"] = seg_df["p_value_holm"] < ALPHA
    order = ["segment", "control_n", "treatment_n", "control_rate", "treatment_rate", "abs_diff", "ci_low",
             "ci_high", "rel_lift", "p_value", "p_value_holm", "significant", "power", "mde_abs",
             "n_needed_per_group"]
    results["segments"] = seg_df[order].sort_values("control_n", ascending=False)

    # 6. Business impact if rolled out to all eligible clients of the same profile
    eligible = len(df)
    extra_cards = conv["abs_diff"] * eligible
    results["impact"] = pd.DataFrame([{
        "eligible_clients": eligible,
        "extra_cards_per_campaign": extra_cards,
        "extra_cards_ci_low": conv["ci_low"] * eligible,
        "extra_cards_ci_high": conv["ci_high"] * eligible,
        "extra_spend_30d_rub": spend["abs_diff"] * eligible,
    }])
    return results


def plot(results: dict[str, pd.DataFrame]) -> None:
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    seg = results["segments"].copy()
    total = results["primary"].iloc[0]
    rows = [("All clients", total["abs_diff"], total["ci_low"], total["ci_high"], total["p_value"])]
    rows += [(f"{r.segment} (n={r.control_n + r.treatment_n:,})", r.abs_diff, r.ci_low, r.ci_high, r.p_value_holm)
             for r in seg.itertuples()]
    fig, ax = plt.subplots(figsize=(9, 4.5))
    for i, (label, d, lo, hi, p) in enumerate(reversed(rows)):
        color = "#08519c" if lo > 0 else "#969696"
        ax.errorbar(d * 100, i, xerr=[[(d - lo) * 100], [(hi - d) * 100]], fmt="o", color=color,
                    capsize=4, markersize=7)
        ax.text(hi * 100 + 0.3, i, f"{d * 100:+.2f} p.p.  (p={p:.3f})", va="center", fontsize=9)
    ax.axvline(0, color="black", linewidth=0.8)
    ax.set_yticks(range(len(rows)), [r[0] for r in reversed(rows)])
    ax.set_xlabel("Uplift in 30-day conversion, percentage points (95% CI)")
    ax.set_title("A/B test: effect of the credit card campaign")
    ax.grid(axis="x", alpha=0.3)
    x_min = min(r[2] for r in rows) * 100 - 1
    x_max = max(r[3] for r in rows) * 100 + 5
    ax.set_xlim(x_min, x_max)
    fig.tight_layout()
    fig.savefig(FIGURES_DIR / "ab_test_uplift.png", dpi=120)
    plt.close(fig)


def write_summary(results: dict[str, pd.DataFrame]) -> str:
    p = results["primary"].iloc[0]
    s = results["secondary"].iloc[0]
    srm = results["srm"].iloc[0]
    imp = results["impact"].iloc[0]
    lines = [
        "# A/B test summary (generated by `python -m bankanalytics.ab_test`)",
        "",
        (f"- Groups: control {int(p.control_n):,}, treatment {int(p.treatment_n):,} "
        f"(treatment share {srm.treatment_share:.1%}, SRM p-value {srm.p_value:.3f})."),
        (f"- Conversion: {p.control_rate:.2%} → {p.treatment_rate:.2%}, uplift {p.abs_diff * 100:+.2f} p.p. "
        f"(95% CI {p.ci_low * 100:+.2f} … {p.ci_high * 100:+.2f}), relative lift {p.rel_lift:+.1%}, "
        f"p-value {p.p_value:.4f}."),
        f"- Bootstrap 95% CI: {p.bootstrap_ci_low * 100:+.2f} … {p.bootstrap_ci_high * 100:+.2f} p.p.",
        f"- Power of the test: {p.power:.0%}; minimum detectable effect at 80% power: {p.mde_abs * 100:.2f} p.p.",
        (f"- Spend per client: {s.control_mean:,.0f} → {s.treatment_mean:,.0f} RUB ({s.rel_lift:+.1%}), "
        f"Welch p-value {s.welch_p_value:.4f}, Mann-Whitney p-value {s.mannwhitney_p_value:.4f}."),
        (f"- Expected effect of one campaign wave on {int(imp.eligible_clients):,} clients: "
        f"{imp.extra_cards_per_campaign:.0f} extra cards (95% CI {imp.extra_cards_ci_low:.0f} … "
        f"{imp.extra_cards_ci_high:.0f})."),
        "",
        "## By segment (Holm-adjusted p-values)",
        "",
        "| Segment | Control | Treatment | Uplift, p.p. | 95% CI | p (Holm) | Power | Clients per group needed |",
        "|---|---:|---:|---:|---|---:|---:|---:|",
    ]
    for r in results["segments"].itertuples():
        need = f"{r.n_needed_per_group:,.0f}" if np.isfinite(r.n_needed_per_group) else "—"
        lines.append(f"| {r.segment} | {r.control_rate:.2%} | {r.treatment_rate:.2%} | {r.abs_diff * 100:+.2f} | "
                     f"{r.ci_low * 100:+.2f} … {r.ci_high * 100:+.2f} | {r.p_value_holm:.3f} | "
                     f"{r.power:.0%} | {need} |")
    return "\n".join(lines) + "\n"


def main() -> None:
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    FIGURES_DIR.mkdir(parents=True, exist_ok=True)
    df = load_data()
    results = analyse(df)
    for name, table in results.items():
        table.to_csv(OUT_DIR / f"{name}.csv", index=False, float_format="%.6g")
    plot(results)
    summary = write_summary(results)
    (OUT_DIR / "summary.md").write_text(summary, encoding="utf-8")
    print(summary)


if __name__ == "__main__":
    main()
