"""PostgreSQL connection.

Connection settings come from the DATABASE_URL environment variable, for example:
    postgresql://postgres:postgres@localhost:5432/bank
If the variable is not set, the default below is used.
"""
from __future__ import annotations

import os

import psycopg2

DEFAULT_URL = "postgresql://postgres:postgres@localhost:5432/bank"


def get_url() -> str:
    return os.environ.get("DATABASE_URL", DEFAULT_URL)


def connect():
    return psycopg2.connect(get_url())
