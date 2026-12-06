"""Run the SQL analysis (stage 3) and save every result.

For each file in sql/analysis/ the script executes all statements in order.
Statements marked with a "-- name: <id>" comment are analytical queries:
their results are saved to reports/sql_results/<id>.csv.
It also draws the charts in reports/figures/ (cohort retention, RFM segments, vintage curves, NPL trend, risk factors).

Run:  python -m bankanalytics.run_sql_analysis
"""
from __future__ import annotations

import re
import time

import matplotlib
import pandas as pd

from bankanalytics.config import FIGURES_DIR, PROJECT_ROOT, SQL_DIR
from bankanalytics.db import connect, get_url

ANALYSIS_DIR = SQL_DIR / "analysis"
RESULTS_DIR = PROJECT_ROOT / "reports" / "sql_results"
NAME_RE = re.compile(r"^--\s*name:\s*(\w+)", re.MULTILINE)


def split_statements(sql: str) -> list[str]:
    """Split a script into statements (our scripts have no ';' inside strings or comments)."""
    return [s.strip() for s in sql.split(";") if s.strip() and not all(
        line.strip().startswith("--") or not line.strip() for line in s.splitlines())]


def run_file(cur, path) -> dict[str, pd.DataFrame]:
    results = {}
    for stmt in split_statements(path.read_text(encoding="utf-8")):
        cur.execute(stmt)
        match = NAME_RE.search(stmt)
        if match and cur.description:
            cols = [d[0] for d in cur.description]
            results[match.group(1)] = pd.DataFrame(cur.fetchall(), columns=cols)
    return results


def plot_retention_heatmap(matrix: pd.DataFrame) -> None:
    matplotlib.use("Agg")  # draw to file, no window needed
    import matplotlib.pyplot as plt

    data = matrix.set_index("cohort").drop(columns="clients").astype(float) * 100
    fig, ax = plt.subplots(figsize=(12, 8))
    im = ax.imshow(data.values, cmap="Blues", vmin=0, vmax=100, aspect="auto")
    ax.set_xticks(range(data.shape[1]), [c.upper() for c in data.columns])
    ax.set_yticks(range(data.shape[0]), data.index)
    for i in range(data.shape[0]):
        for j in range(data.shape[1]):
            v = data.iat[i, j]
            if pd.notna(v):
                ax.text(j, i, f"{v:.0f}", ha="center", va="center", fontsize=8,
                        color="white" if v > 60 else "black")
    ax.set_xlabel("Months since registration")
    ax.set_ylabel("Registration cohort")
    ax.set_title("Card activity retention by monthly cohort, %")
    fig.colorbar(im, ax=ax, label="Active clients, % of cohort")
    fig.tight_layout()
    FIGURES_DIR.mkdir(parents=True, exist_ok=True)
    fig.savefig(FIGURES_DIR / "cohort_retention_heatmap.png", dpi=120)
    plt.close(fig)


def plot_rfm_segments(segments: pd.DataFrame) -> None:
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    df = segments.sort_values("share_of_turnover_pct")
    y = range(len(df))
    fig, ax = plt.subplots(figsize=(10, 6))
    ax.barh([i + 0.2 for i in y], df["share_of_clients_pct"].astype(float), height=0.4,
            label="Share of clients, %", color="#9ecae1")
    ax.barh([i - 0.2 for i in y], df["share_of_turnover_pct"].astype(float), height=0.4,
            label="Share of card turnover (24 months), %", color="#08519c")
    ax.set_yticks(list(y), df["rfm_segment"])
    for i, (c, t) in enumerate(zip(df["share_of_clients_pct"], df["share_of_turnover_pct"])):
        ax.text(float(c) + 0.5, i + 0.2, f"{float(c):.1f}", va="center", fontsize=8)
        ax.text(float(t) + 0.5, i - 0.2, f"{float(t):.1f}", va="center", fontsize=8)
    ax.set_xlabel("%")
    ax.set_title("RFM segments: share of clients vs share of card turnover")
    ax.legend(loc="lower right")
    fig.tight_layout()
    fig.savefig(FIGURES_DIR / "rfm_segments.png", dpi=120)
    plt.close(fig)


def plot_vintage_curves(curves: pd.DataFrame) -> None:
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    fig, ax = plt.subplots(figsize=(10, 6))
    cmap = plt.get_cmap("viridis")
    years = sorted(curves["issue_year"].unique())
    for i, year in enumerate(years):
        d = curves[curves["issue_year"] == year]
        ax.plot(d["mob"], d["cumulative_default_pct"].astype(float), marker="o", markersize=3,
                label=str(year), color=cmap(i / max(len(years) - 1, 1)))
    ax.set_xlabel("Months on book")
    ax.set_ylabel("Loans that reached 90+ DPD, % (cumulative)")
    ax.set_title("Vintage curves: cumulative default rate by issue year")
    ax.grid(alpha=0.3)
    ax.legend(title="Issue year")
    fig.tight_layout()
    fig.savefig(FIGURES_DIR / "vintage_curves.png", dpi=120)
    plt.close(fig)


def plot_npl_trend(trend: pd.DataFrame) -> None:
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    x = pd.to_datetime(trend["report_month"])
    fig, ax = plt.subplots(figsize=(11, 5))
    ax.plot(x, trend["npl_pct"].astype(float), label="NPL 90+, total portfolio", color="#08519c", linewidth=2.5)
    ax.plot(x, trend["npl_pos_pct"].astype(float), label="NPL 90+, POS loans", color="#de2d26")
    ax.plot(x, trend["npl_consumer_pct"].astype(float), label="NPL 90+, consumer loans", color="#fd8d3c")
    for start, end, label in [("2020-04-01", "2020-09-30", "COVID"), ("2022-03-01", "2022-10-31", "2022 shock"),
                              ("2024-08-01", "2025-06-30", "High key rate")]:
        ax.axvspan(pd.Timestamp(start), pd.Timestamp(end), color="grey", alpha=0.12)
        ax.text(pd.Timestamp(start), ax.get_ylim()[1] * 0.97, label, fontsize=8, va="top")
    ax.set_ylabel("% of outstanding balance")
    ax.set_title("NPL ratio (balance 90+ days past due / total balance), end of quarter")
    ax.grid(alpha=0.3)
    ax.legend(loc="upper right")
    fig.tight_layout()
    fig.savefig(FIGURES_DIR / "npl_trend.png", dpi=120)
    plt.close(fig)


def plot_risk_factors(factors: pd.DataFrame) -> None:
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    panels = ["Bureau score", "Debt-to-income", "Monthly income", "Age"]
    fig, axes = plt.subplots(1, 4, figsize=(16, 4.5), sharey=True)
    for ax, factor in zip(axes, panels):
        d = factors[factors["factor"] == factor].sort_values("band")
        labels = [b.split(". ", 1)[-1] for b in d["band"]]
        values = d["bad_rate_12m_pct"].astype(float)
        ax.bar(labels, values, color="#3182bd")
        for i, v in enumerate(values):
            ax.text(i, v + 0.5, f"{v:.1f}", ha="center", fontsize=8)
        ax.set_title(factor)
        ax.tick_params(axis="x", rotation=45)
    axes[0].set_ylabel("Bad rate 12m (90+ DPD), %")
    fig.suptitle("12-month bad rate by borrower risk factor")
    fig.tight_layout()
    fig.savefig(FIGURES_DIR / "bad_rate_by_risk_factor.png", dpi=120)
    plt.close(fig)


def main() -> None:
    t0 = time.time()
    RESULTS_DIR.mkdir(parents=True, exist_ok=True)
    print(f"Connecting to {get_url().split('@')[-1]}")
    all_results: dict[str, pd.DataFrame] = {}
    with connect() as conn, conn.cursor() as cur:
        for path in sorted(ANALYSIS_DIR.glob("*.sql")):
            print(f"-> {path.name}")
            results = run_file(cur, path)
            for name, df in results.items():
                df.to_csv(RESULTS_DIR / f"{name}.csv", index=False)
                print(f"   {name:<36} {len(df):>5} rows")
            all_results.update(results)
        conn.commit()
    if "cohort_retention_matrix" in all_results:
        plot_retention_heatmap(all_results["cohort_retention_matrix"])
        print("-> reports/figures/cohort_retention_heatmap.png")
    if "rfm_segments" in all_results:
        plot_rfm_segments(all_results["rfm_segments"])
        print("-> reports/figures/rfm_segments.png")
    for name, plot in [("vintage_curves_by_year", plot_vintage_curves), ("npl_trend", plot_npl_trend),
                       ("bad_rate_by_risk_factors", plot_risk_factors)]:
        if name in all_results:
            plot(all_results[name])
    print("-> reports/figures/vintage_curves.png, npl_trend.png, bad_rate_by_risk_factor.png")
    print(f"Done in {time.time() - t0:.0f} s")


if __name__ == "__main__":
    main()
