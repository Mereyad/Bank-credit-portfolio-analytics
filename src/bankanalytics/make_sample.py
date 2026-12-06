"""Выгрузка небольшой согласованной выборки (CSV) для просмотра данных прямо на GitHub."""
from __future__ import annotations

import pandas as pd

from bankanalytics.config import RAW_DIR, SAMPLE_DIR


def main(n_clients: int = 300, seed: int = 7) -> None:
    SAMPLE_DIR.mkdir(parents=True, exist_ok=True)
    clients = pd.read_parquet(RAW_DIR / "clients.parquet")
    loans = pd.read_parquet(RAW_DIR / "loans.parquet")
    # берём клиентов с кредитами, чтобы в выборке были все связанные таблицы
    ids = (clients[clients["client_id"].isin(loans["client_id"])]
           .drop_duplicates("client_id").sample(n_clients, random_state=seed)["client_id"])
    tables = {
        "clients": clients[clients["client_id"].isin(ids)].drop_duplicates("client_id"),
        "applications": pd.read_parquet(RAW_DIR / "applications.parquet").pipe(lambda d: d[d["client_id"].isin(ids)]),
        "loans": loans[loans["client_id"].isin(ids)],
        "card_transactions": pd.read_parquet(RAW_DIR / "card_transactions.parquet").pipe(
            lambda d: d[d["client_id"].isin(ids)]),
        "campaign_ab_test": pd.read_parquet(RAW_DIR / "campaign_ab_test.parquet").pipe(
            lambda d: d[d["client_id"].isin(ids)]),
    }
    snaps = pd.read_parquet(RAW_DIR / "loan_monthly_snapshots.parquet")
    tables["loan_monthly_snapshots"] = snaps[snaps["loan_id"].isin(tables["loans"]["loan_id"])]
    for name, df in tables.items():
        df.to_csv(SAMPLE_DIR / f"{name}_sample.csv", index=False)
        print(f"  {name:<24} {len(df):>7,} строк")


if __name__ == "__main__":
    main()
