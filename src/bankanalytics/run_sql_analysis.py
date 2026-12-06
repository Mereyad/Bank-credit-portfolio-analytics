"""Run the SQL analysis (stage 3) and save every result.

For each file in sql/analysis/ the script executes all statements in order.
Statements marked with a "-- name: <id>" comment are analytical queries:
their results are saved to reports/sql_results/<id>.csv.
It also draws the cohort retention heatmap to reports/figures/.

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
    print(f"Done in {time.time() - t0:.0f} s")


if __name__ == "__main__":
    main()
