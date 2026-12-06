"""Загрузка данных в PostgreSQL: RAW → очистка → CORE → проверки качества.

Шаги:
1. создать схемы raw / core / mart              (sql/01_create_schemas.sql)
2. создать таблицы слоя RAW                      (sql/02_raw_tables.sql)
3. загрузить parquet-файлы из data/raw в RAW     (команда COPY — самый быстрый способ загрузки)
4. профилирование: найти проблемы в сырых данных (sql/03_profile_raw.sql)
5. создать таблицы слоя CORE с ключами           (sql/04_core_tables.sql)
6. очистить данные и перенести в CORE            (sql/05_transform_raw_to_core.sql)
7. выполнить проверки качества и вывести отчёт   (sql/06_data_quality_checks.sql)

Запуск:  python -m bankanalytics.load_postgres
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
    print(f"→ {name}")
    cur.execute((SQL_DIR / name).read_text(encoding="utf-8"))


def copy_dataframe(cur, df: pd.DataFrame, table: str, chunk_rows: int = 500_000) -> None:
    """Загружает DataFrame в таблицу через COPY ... FROM STDIN (CSV в памяти)."""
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
    """Выполняет все SELECT из файла по очереди, печатает результаты и возвращает число ошибок."""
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
    print(f"Подключение: {get_url().split('@')[-1]}")
    with connect() as conn, conn.cursor() as cur:
        run_sql_file(cur, "01_create_schemas.sql")
        run_sql_file(cur, "02_raw_tables.sql")

        for file, table in RAW_TABLES.items():
            df = pd.read_parquet(raw_dir / f"{file}.parquet")
            # целые столбцы с пропусками pandas хранит как float — возвращаем целый тип
            for col in df.columns:
                if df[col].dtype == "float64" and col in {"term_months", "first_default_mob"}:
                    df[col] = df[col].astype("Int64")
            copy_dataframe(cur, df, f"raw.{table}")
            print(f"   raw.{table:<24} {len(df):>10,} строк")

        print("\nПрофилирование сырых данных (проблемы до очистки):")
        run_report(cur, "03_profile_raw.sql")

        run_sql_file(cur, "04_core_tables.sql")
        run_sql_file(cur, "05_transform_raw_to_core.sql")
        conn.commit()

        print("\nПроверки качества данных после очистки:")
        errors = run_report(cur, "06_data_quality_checks.sql")
    print(f"Готово за {time.time() - t0:.0f} c")
    if errors:
        raise SystemExit(f"Проверки качества не пройдены: {errors}")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Загрузка данных в PostgreSQL")
    parser.add_argument("--raw-dir", type=Path, default=RAW_DIR, help="папка с parquet-файлами")
    main(parser.parse_args().raw_dir)
