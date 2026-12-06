"""Общие настройки проекта: пути, даты, справочники."""
from __future__ import annotations

from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[2]
DATA_DIR = PROJECT_ROOT / "data"
RAW_DIR = DATA_DIR / "raw"
PROCESSED_DIR = DATA_DIR / "processed"
SAMPLE_DIR = DATA_DIR / "sample"
SQL_DIR = PROJECT_ROOT / "sql"
FIGURES_DIR = PROJECT_ROOT / "reports" / "figures"
DUCKDB_PATH = DATA_DIR / "bank.duckdb"

START_DATE = "2019-01-01"
REPORT_DATE = "2026-06-30"  # отчётная дата: на неё строятся все срезы портфеля
SEED = 42

# DPD-бакеты, принятые в риск-отчётности
DPD_BUCKETS = ["0", "1-30", "31-60", "61-90", "90+"]

PRODUCTS = [
    "Потребительский кредит",
    "Кредитная карта",
    "POS-кредит",
    "Автокредит",
    "Ипотека",
    "Рефинансирование",
]

# Ожидаемая доля возврата после списания (1 - LGD), используется генератором
RECOVERY_RATE = {
    "Потребительский кредит": 0.18,
    "Кредитная карта": 0.12,
    "POS-кредит": 0.10,
    "Автокредит": 0.50,
    "Ипотека": 0.72,
    "Рефинансирование": 0.20,
}
