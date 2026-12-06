"""Load data into PostgreSQL: RAW -> cleaning -> CORE -> data quality checks.

Steps:
1. create schemas raw / core / mart              (sql/01_create_schemas.sql)
2. create RAW layer tables                       (sql/02_raw_tables.sql)
3. load parquet files from data/raw into RAW     (COPY, the fastest way to bulk load)
4. profiling: find issues in the raw data        (sql/03_profile_raw.sql)
5. create CORE tables with keys                  (sql/04_core_tables.sql)
6. clean the data and move it to CORE            (sql/05_transform_raw_to_core.sql)
7. run data quality checks and print the report  (sql/06_data_quality_checks.sql)

Run:  python -m bankanalytics.load_postgres
"""
from __future__ import annotations

import argparse
import io
import time
from pathlib import Path

import pandas as pd

from bankanalytics.config import RAW_DIR, SQL_DIR
from bankanalytics.db import connect, get_url

RAW_TABLES = {
    "clients": "clients",
    "applications": "applications",
    "loans": "loans",
    "loan_monthly_snapshots": "loan_monthly_snapshots",
    "card_transactions": "card_transactions",
    "campaign_ab_test": "campaign_ab_test",
}


def run_sql_file(cur, name: str) -> None:
    print(f"-> {name}")
    cur.execute((SQL_DIR / name).read_text(encoding="utf-8"))


def copy_dataframe(cur, df: pd.DataFrame, table: str, chunk_rows: int = 500_000) -> None:
    """Load a DataFrame into a table with COPY ... FROM STDIN (in-memory CSV)."""
    cols = ", ".join(f'"{c}"' for c in df.columns)
    for start in range(0, len(df), chunk_rows):
        buf = io.StringIO()
        df.iloc[start:start + chunk_rows].to_csv(buf, index=False, header=False, na_rep="")
        buf.seek(0)
        cur.copy_expert(f"COPY {table} ({cols}) FROM STDIN WITH (FORMAT csv, NULL '')", buf)


def print_result(cur) -> pd.DataFrame:
    cols = [d[0] for d in cur.description]
    df = pd.DataFrame(cur.fetchall(), columns=cols)
    print(df.to_string(index=False))
    return df


def run_report(cur, name: str) -> int:
    """Run every SELECT in the file, print the results and return the number of failed checks."""
    errors = 0
    for stmt in (SQL_DIR / name).read_text(encoding="utf-8").split(";"):
        body = "\n".join(line for line in stmt.splitlines() if not line.strip().startswith("--")).strip()
        if body:
            cur.execute(body)
            df = print_result(cur)
            if "status" in df.columns:
                errors += int((df["status"] != "OK").sum())
            print()
    return errors


def main(raw_dir: Path = RAW_DIR) -> None:
    t0 = time.time()
    print(f"Connecting to {get_url().split('@')[-1]}")
    with connect() as conn, conn.cursor() as cur:
        run_sql_file(cur, "01_create_schemas.sql")
        run_sql_file(cur, "02_raw_tables.sql")

        for file, table in RAW_TABLES.items():
            df = pd.read_parquet(raw_dir / f"{file}.parquet")
            # pandas stores integer columns with missing values as float: restore the integer type
            for col in df.columns:
                if df[col].dtype == "float64" and col in {"term_months", "first_default_mob"}:
                    df[col] = df[col].astype("Int64")
            copy_dataframe(cur, df, f"raw.{table}")
            print(f"   raw.{table:<24} {len(df):>10,} rows")

        print("\nRaw data profiling (issues before cleaning):")
        run_report(cur, "03_profile_raw.sql")

        run_sql_file(cur, "04_core_tables.sql")
        run_sql_file(cur, "05_transform_raw_to_core.sql")
        conn.commit()

        print("\nData quality checks after cleaning:")
        errors = run_report(cur, "06_data_quality_checks.sql")
    print(f"Done in {time.time() - t0:.0f} s")
    if errors:
        raise SystemExit(f"Data quality checks failed: {errors}")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Load data into PostgreSQL")
    parser.add_argument("--raw-dir", type=Path, default=RAW_DIR, help="folder with parquet files")
    main(parser.parse_args().raw_dir)
