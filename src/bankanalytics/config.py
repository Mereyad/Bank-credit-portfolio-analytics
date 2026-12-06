"""Project settings: paths, dates, reference lists."""
from __future__ import annotations

from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[2]
DATA_DIR = PROJECT_ROOT / "data"
RAW_DIR = DATA_DIR / "raw"
PROCESSED_DIR = DATA_DIR / "processed"
SAMPLE_DIR = DATA_DIR / "sample"
SQL_DIR = PROJECT_ROOT / "sql"
FIGURES_DIR = PROJECT_ROOT / "reports" / "figures"

START_DATE = "2019-01-01"
REPORT_DATE = "2026-06-30"  # report date: all portfolio snapshots are built as of this date
SEED = 42

# DPD buckets used in risk reporting
DPD_BUCKETS = ["0", "1-30", "31-60", "61-90", "90+"]

PRODUCTS = [
    "Consumer loan",
    "Credit card",
    "POS loan",
    "Car loan",
    "Mortgage",
    "Refinancing",
]

# Expected recovery rate after write-off (1 - LGD), used by the generator
RECOVERY_RATE = {
    "Consumer loan": 0.18,
    "Credit card": 0.12,
    "POS loan": 0.10,
    "Car loan": 0.50,
    "Mortgage": 0.72,
    "Refinancing": 0.20,
}
