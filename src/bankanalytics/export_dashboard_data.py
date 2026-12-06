"""Stage 7: export flat CSV extracts for the dashboards.

The Streamlit app and the Power BI report work from these files, so they do not need
a running database (the Streamlit app can be deployed to Streamlit Community Cloud).
Power BI steps: docs/power_bi_guide.md. Run after `run_sql_analysis` (which builds the marts):

    python -m bankanalytics.export_dashboard_data
"""
from __future__ import annotations

import argparse
from pathlib import Path

import pandas as pd

from bankanalytics.config import PROJECT_ROOT, SQL_DIR
from bankanalytics.db import connect

DASH_DATA_DIR = PROJECT_ROOT / "dashboard" / "data"

EXTRACTS = {
    "loans": "SELECT * FROM mart.v_dash_loans ORDER BY loan_id",
    "clients": "SELECT * FROM mart.v_dash_clients ORDER BY client_id",
    "portfolio_monthly": "SELECT * FROM mart.v_dash_portfolio_monthly ORDER BY report_month, product_type",
    "activity_monthly": "SELECT * FROM mart.v_dash_activity_monthly ORDER BY activity_month, bank_segment",
    "cohort_retention": "SELECT * FROM mart.cohort_retention ORDER BY cohort_month, month_number",
    "vintage_curves": "SELECT * FROM mart.vintage_curves ORDER BY issue_quarter, mob",
}


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--out-dir", type=Path, default=DASH_DATA_DIR, help="where to write the CSV files")
    out_dir = parser.parse_args().out_dir
    out_dir.mkdir(parents=True, exist_ok=True)
    with connect() as conn, conn.cursor() as cur:
        cur.execute((SQL_DIR / "analysis" / "07_dashboard_extracts.sql").read_text(encoding="utf-8"))
        conn.commit()
        for name, query in EXTRACTS.items():
            cur.execute(query)
            df = pd.DataFrame(cur.fetchall(), columns=[d[0] for d in cur.description])
            df.to_csv(out_dir / f"{name}.csv", index=False)
            print(f"   {name + '.csv':<26} {len(df):>7,} rows")


if __name__ == "__main__":
    main()
