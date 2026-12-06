"""Подключение к PostgreSQL.

Параметры берутся из переменной окружения DATABASE_URL, например:
    postgresql://postgres:postgres@localhost:5432/bank
Если переменная не задана, используется значение по умолчанию ниже.
"""
from __future__ import annotations

import os

import psycopg2

DEFAULT_URL = "postgresql://postgres:postgres@localhost:5432/bank"


def get_url() -> str:
    return os.environ.get("DATABASE_URL", DEFAULT_URL)


def connect():
    return psycopg2.connect(get_url())
