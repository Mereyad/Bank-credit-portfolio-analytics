"""Генератор синтетических данных розничного банка.

Данные синтетические, но не «случайный шум»: в них заложена причинно-следственная
логика, которую потом должна обнаружить аналитика.

* Риск дефолта зависит от кредитного рейтинга БКИ, долговой нагрузки (DTI), дохода,
  возраста, занятости, продукта, канала привлечения, региона и скрытого
  (ненаблюдаемого) фактора. Поэтому различия по сегментам видны, но не идеальны.
* Просрочка развивается помесячно по марковской цепочке DPD-бакетов
  (0 → 1-30 → 31-60 → 61-90 → 90+ → списание) с выздоровлениями (cure).
  Отсюда получаются реалистичные roll-rate матрицы и vintage-кривые.
* Макро-шоки: COVID (2020), стресс 2022 года и период высокой ключевой ставки
  (2024–2025). Поколения кредитов, выданных перед шоками, хуже остальных.
* Ценообразование зависит от ключевой ставки и риска клиента.
* Политика одобрения ужесточается после шока 2022 года.
* Клиенты уходят в отток (churn), транзакционная активность зависит от сегмента.
* Есть рандомизированный A/B-тест маркетинговой кампании с истинным эффектом.
* В «сырые» данные специально внесены проблемы качества (пропуски, дубли,
  опечатки, разное написание регионов), которые чистятся на этапе EDA.

Запуск:  python -m bankanalytics.generate_data --clients 40000
"""
from __future__ import annotations

import argparse
import time
from dataclasses import dataclass
from pathlib import Path

import numpy as np
import pandas as pd

from bankanalytics.config import RAW_DIR, RECOVERY_RATE, REPORT_DATE, SEED, START_DATE

# ---------------------------------------------------------------------------
# Справочники
# ---------------------------------------------------------------------------
# (регион, доля клиентов, надбавка к риску, коэффициент дохода)
REGIONS = [
    ("Москва", 0.17, -0.20, 1.65),
    ("Санкт-Петербург", 0.09, -0.12, 1.30),
    ("Московская область", 0.08, -0.08, 1.25),
    ("Краснодарский край", 0.06, 0.05, 0.95),
    ("Свердловская область", 0.05, 0.00, 1.00),
    ("Республика Татарстан", 0.045, -0.05, 1.00),
    ("Новосибирская область", 0.04, 0.02, 0.95),
    ("Нижегородская область", 0.035, 0.05, 0.90),
    ("Ростовская область", 0.035, 0.10, 0.85),
    ("Самарская область", 0.035, 0.05, 0.90),
    ("Челябинская область", 0.03, 0.10, 0.88),
    ("Республика Башкортостан", 0.03, 0.08, 0.88),
    ("Красноярский край", 0.03, 0.05, 1.05),
    ("Пермский край", 0.025, 0.10, 0.88),
    ("Воронежская область", 0.025, 0.02, 0.85),
    ("Приморский край", 0.02, 0.15, 1.00),
    ("Иркутская область", 0.02, 0.15, 0.95),
    ("Омская область", 0.02, 0.12, 0.85),
    ("Хабаровский край", 0.015, 0.10, 1.05),
    ("Республика Дагестан", 0.02, 0.35, 0.70),
]

EDUCATION = ["Среднее", "Среднее специальное", "Неоконченное высшее", "Высшее", "Два высших / учёная степень"]
EDU_P = [0.11, 0.33, 0.08, 0.43, 0.05]
EDU_INCOME = np.array([0.75, 0.85, 0.90, 1.15, 1.45])
EDU_RISK = np.array([0.25, 0.12, 0.10, -0.10, -0.25])

MARITAL = ["Холост / не замужем", "Женат / замужем", "Гражданский брак", "Разведён(а)", "Вдовец / вдова"]
MARITAL_P = [0.30, 0.45, 0.10, 0.12, 0.03]
MARITAL_RISK = np.array([0.08, -0.10, 0.05, 0.15, 0.0])

EMPLOYMENT = ["Найм (частный сектор)", "Госслужба", "ИП / самозанятый", "Пенсионер", "Студент", "Не работает"]
EMP_RISK = np.array([0.0, -0.30, 0.30, -0.05, 0.25, 0.80])
EMP_INCOME = np.array([1.0, 0.95, 1.20, 0.55, 0.40, 0.35])

INDUSTRY = ["Торговля", "Производство", "IT и связь", "Финансы", "Строительство", "Транспорт и логистика",
            "Образование", "Здравоохранение", "Госуправление", "Сельское хозяйство", "HoReCa", "Прочее"]
IND_P = [0.17, 0.13, 0.08, 0.05, 0.08, 0.08, 0.08, 0.08, 0.07, 0.04, 0.06, 0.08]

CHANNELS = ["Отделение", "Мобильное приложение", "Сайт", "Партнёр (POS)", "Зарплатный проект"]
CHANNEL_P = [0.30, 0.25, 0.15, 0.15, 0.15]
CHANNEL_RISK = np.array([0.0, 0.10, 0.20, 0.30, -0.35])

PRODUCTS = ["Потребительский кредит", "Кредитная карта", "POS-кредит", "Автокредит", "Ипотека", "Рефинансирование"]
PROD_RISK = np.array([0.0, -0.05, 0.35, -0.55, -1.40, 0.15])
PROD_BASE_RATE_SPREAD = np.array([9.0, 16.0, 14.0, 6.0, 2.0, 7.0])  # спред к ключевой ставке, п.п.
PROD_AMOUNT_MULT = np.array([6.0, 2.0, 1.2, 15.0, 60.0, 7.0])  # сумма ~ доход * множитель
PROD_TERMS = [
    [12, 24, 36, 48, 60],
    [0],
    [6, 10, 12, 18, 24],
    [36, 48, 60, 72],
    [120, 180, 240],
    [24, 36, 48, 60],
]
PROD_TERM_P = [
    [0.15, 0.25, 0.30, 0.15, 0.15],
    [1.0],
    [0.25, 0.20, 0.30, 0.15, 0.10],
    [0.20, 0.30, 0.35, 0.15],
    [0.25, 0.30, 0.45],
    [0.20, 0.35, 0.25, 0.20],
]
PROD_CUTOFF = np.array([560, 570, 520, 600, 650, 590])  # минимальный скор БКИ для одобрения

MCC = ["Супермаркеты", "Рестораны и кафе", "Транспорт", "АЗС", "Маркетплейсы", "Аптеки и здоровье",
       "Одежда и обувь", "Путешествия", "ЖКХ и связь", "Развлечения", "Электроника", "Снятие наличных",
       "Переводы"]
MCC_P = np.array([0.30, 0.11, 0.08, 0.06, 0.12, 0.05, 0.04, 0.015, 0.06, 0.03, 0.015, 0.06, 0.05])
MCC_MEDIAN = np.array([900, 1100, 120, 2200, 2100, 750, 3800, 18000, 3200, 1500, 9500, 6000, 4500])
MCC_SIGMA = np.array([0.8, 0.7, 0.6, 0.4, 0.9, 0.8, 0.7, 0.9, 0.6, 0.8, 0.9, 0.7, 1.0])


@dataclass
class GenConfig:
    n_clients: int = 40_000
    start_date: str = START_DATE
    report_date: str = REPORT_DATE
    seed: int = SEED
    out_dir: Path = RAW_DIR
    inject_quality_issues: bool = True


# ---------------------------------------------------------------------------
# Макро-окружение
# ---------------------------------------------------------------------------
def month_index(dates: pd.Series | pd.DatetimeIndex, start: pd.Timestamp) -> np.ndarray:
    d = pd.DatetimeIndex(dates)
    return ((d.year - start.year) * 12 + (d.month - start.month)).to_numpy()


def key_rate_by_month(n_months: int) -> np.ndarray:
    """Упрощённая траектория ключевой ставки ЦБ (%, помесячно с января 2019)."""
    points = {0: 7.75, 6: 7.5, 9: 7.0, 11: 6.25, 13: 6.0, 17: 4.5, 25: 4.5, 27: 5.0, 30: 6.5,
              33: 7.5, 35: 8.5, 37: 9.5, 38: 20.0, 40: 14.0, 41: 11.0, 42: 9.5, 44: 7.5,
              54: 8.5, 55: 12.0, 57: 13.0, 58: 15.0, 59: 16.0, 66: 18.0, 68: 19.0, 69: 21.0,
              77: 20.0, 78: 18.0, 80: 17.0, 81: 16.5, 83: 16.0, 86: 15.5, 88: 15.0}
    rate = np.empty(n_months)
    current = points[0]
    for t in range(n_months):
        current = points.get(t, current)
        rate[t] = current
    return rate


def macro_stress_by_month(n_months: int) -> np.ndarray:
    """Множитель к вероятности выхода в просрочку по календарным месяцам."""
    stress = np.ones(n_months)
    stress[15:21] = 1.5    # COVID: апрель–сентябрь 2020
    stress[38:46] = 1.8    # шок 2022: март–октябрь 2022
    stress[67:78] = 1.25   # высокая ставка: август 2024 – июнь 2025
    return stress


# ---------------------------------------------------------------------------
# Клиенты
# ---------------------------------------------------------------------------
def generate_clients(cfg: GenConfig, rng: np.random.Generator) -> pd.DataFrame:
    n = cfg.n_clients
    start = pd.Timestamp(cfg.start_date)
    report = pd.Timestamp(cfg.report_date)

    # Клиентская база растёт со временем: дата регистрации смещена к концу периода
    span_days = (report - pd.DateOffset(months=3) - start).days
    reg = start + pd.to_timedelta((rng.random(n) ** 0.8) * span_days, unit="D")
    reg = pd.DatetimeIndex(reg).normalize()

    age_at_reg = np.clip(rng.normal(37, 12, n), 18, 78)
    birth = reg - pd.to_timedelta(age_at_reg * 365.25, unit="D")
    age_now = (report - birth).days / 365.25

    gender = rng.choice(["М", "Ж"], n, p=[0.46, 0.54])

    reg_idx = rng.choice(len(REGIONS), n, p=np.array([r[1] for r in REGIONS]) / sum(r[1] for r in REGIONS))
    region_risk = np.array([r[2] for r in REGIONS])[reg_idx]
    region_income = np.array([r[3] for r in REGIONS])[reg_idx]

    edu = rng.choice(len(EDUCATION), n, p=EDU_P)
    marital = rng.choice(len(MARITAL), n, p=MARITAL_P)
    marital[(age_at_reg < 23) & (rng.random(n) < 0.8)] = 0
    dependents = np.clip(rng.poisson(0.8, n) * (age_at_reg > 21), 0, 5)

    emp = rng.choice(len(EMPLOYMENT), n, p=[0.58, 0.15, 0.13, 0.04, 0.04, 0.06])
    emp[(age_at_reg >= 60) & (rng.random(n) < 0.75)] = 3
    emp[(age_at_reg < 23) & (rng.random(n) < 0.35)] = 4
    emp[(emp == 4) & (age_at_reg > 27)] = 0
    emp[(emp == 3) & (age_at_reg < 55)] = 0

    industry = np.where(np.isin(emp, [0, 1, 2]), rng.choice(len(INDUSTRY), n, p=IND_P), -1)
    industry[emp == 1] = rng.choice([6, 7, 8], (emp == 1).sum())
    work_exp = np.where(np.isin(emp, [0, 1, 2]),
                        np.clip(rng.gamma(2.0, 30, n), 1, (age_at_reg - 17) * 12), 0).round().astype(int)

    # Доход: логнормальный, зависит от образования, региона, возраста и занятости
    age_curve = 1 + 0.35 * np.exp(-((age_at_reg - 42) / 14) ** 2)
    income = (52_000 * EDU_INCOME[edu] * region_income * age_curve * EMP_INCOME[emp]
              * rng.lognormal(0, 0.45, n))
    income = np.round(np.clip(income, 12_000, 3_000_000), -2)

    latent = rng.normal(0, 1, n)  # скрытый риск-фактор (не наблюдается банком)
    bureau = (650 - 48 * latent - 25 * EDU_RISK[edu] * 4 + 12 * np.log(income / 52_000)
              + rng.normal(0, 45, n))
    bureau = np.clip(bureau, 300, 850).round().astype(int)

    channel = rng.choice(len(CHANNELS), n, p=CHANNEL_P)
    channel[(emp == 1) & (rng.random(n) < 0.4)] = 4
    is_salary = (channel == 4) | (rng.random(n) < 0.08)

    segment = np.where(income >= 250_000, "Premium", np.where(income >= 110_000, "Affluent", "Mass"))

    has_deposit = rng.random(n) < np.select([segment == "Premium", segment == "Affluent"], [0.7, 0.45], 0.18)
    deposit_balance = np.where(has_deposit, np.round(income * rng.lognormal(1.6, 0.8, n), -3), 0)

    clients = pd.DataFrame({
        "client_id": np.arange(100001, 100001 + n),
        "registration_date": reg,
        "birth_date": pd.DatetimeIndex(birth).normalize(),
        "gender": gender,
        "region": np.array([r[0] for r in REGIONS])[reg_idx],
        "education": np.array(EDUCATION)[edu],
        "marital_status": np.array(MARITAL)[marital],
        "dependents": dependents,
        "employment_type": np.array(EMPLOYMENT)[emp],
        "industry": np.where(industry >= 0, np.array(INDUSTRY)[np.maximum(industry, 0)], None),
        "work_experience_months": work_exp,
        "monthly_income": income,
        "segment": segment,
        "acquisition_channel": np.array(CHANNELS)[channel],
        "is_salary_client": is_salary,
        "has_deposit": has_deposit,
        "deposit_balance": deposit_balance,
        "bureau_score": bureau,
    })
    # служебные (скрытые) поля: используются генератором, в выгрузку не попадают
    clients["_latent"] = latent
    clients["_age_reg"] = age_at_reg
    clients["_age_now"] = age_now
    clients["_risk_static"] = (EDU_RISK[edu] + MARITAL_RISK[marital] + EMP_RISK[emp] + region_risk
                               + CHANNEL_RISK[channel] - 0.25 * is_salary + 0.12 * (dependents >= 3))
    return clients


# ---------------------------------------------------------------------------
# Заявки и кредиты
# ---------------------------------------------------------------------------
def annuity_payment(principal: np.ndarray, annual_rate: np.ndarray, term: np.ndarray) -> np.ndarray:
    i = annual_rate / 100 / 12
    term = np.maximum(term, 1)
    return principal * i / (1 - (1 + i) ** (-term))


def generate_applications(cfg: GenConfig, clients: pd.DataFrame, rng: np.random.Generator) -> pd.DataFrame:
    start = pd.Timestamp(cfg.start_date)
    report = pd.Timestamp(cfg.report_date)
    n_months = month_index(pd.DatetimeIndex([report]), start)[0] + 1
    key_rate = key_rate_by_month(n_months)

    has_credit_need = rng.random(len(clients)) < 0.78
    n_apps = np.where(has_credit_need, 1 + rng.poisson(0.9, len(clients)), 0)
    idx = np.repeat(np.arange(len(clients)), n_apps)
    c = clients.iloc[idx].reset_index(drop=True)
    m = len(c)

    # дата заявки: между регистрацией и отчётной датой (первая заявка часто сразу при регистрации)
    days_avail = (report - pd.Timedelta(days=5) - c["registration_date"]).dt.days.to_numpy()
    first = np.r_[True, idx[1:] != idx[:-1]]
    frac = np.where(first & (rng.random(m) < 0.6), rng.random(m) * 0.05, rng.random(m))
    app_date = (c["registration_date"] + pd.to_timedelta((frac * days_avail).astype(int), unit="D")).to_numpy()

    age = ((pd.DatetimeIndex(app_date) - c["birth_date"]).dt.days / 365.25).to_numpy()
    income = c["monthly_income"].to_numpy()
    segment = c["segment"].to_numpy()

    # выбор продукта зависит от сегмента и возраста
    base_p = np.array([0.33, 0.27, 0.17, 0.08, 0.06, 0.09])
    prod = np.empty(m, dtype=int)
    for seg, adj in {"Mass": [1.0, 1.0, 1.3, 0.7, 0.5, 1.0],
                     "Affluent": [1.0, 1.1, 0.7, 1.5, 1.8, 1.0],
                     "Premium": [0.7, 1.2, 0.3, 2.0, 2.5, 0.8]}.items():
        mask = segment == seg
        p = base_p * np.array(adj)
        prod[mask] = rng.choice(6, mask.sum(), p=p / p.sum())
    prod[(age > 60) & np.isin(prod, [4]) & (rng.random(m) < 0.8)] = 0

    term = np.zeros(m, dtype=int)
    for k in range(6):
        mask = prod == k
        term[mask] = rng.choice(PROD_TERMS[k], mask.sum(), p=PROD_TERM_P[k])

    amount = income * PROD_AMOUNT_MULT[prod] * rng.lognormal(0, 0.45, m)
    amount = np.where(prod == 4, np.clip(amount, 1_000_000, 30_000_000), amount)
    amount = np.where(prod == 3, np.clip(amount, 300_000, 8_000_000), amount)
    amount = np.where(prod == 2, np.clip(amount, 5_000, 500_000), amount)
    amount = np.where(prod == 1, np.clip(np.round(amount, -4), 10_000, 1_500_000), amount)
    amount = np.round(np.clip(amount, 10_000, 30_000_000), -3)

    t_idx = month_index(pd.DatetimeIndex(app_date), start)
    latent = c["_latent"].to_numpy()

    # бюро-скор на дату заявки чуть «гуляет» относительно скора при регистрации
    bureau = np.clip(c["bureau_score"].to_numpy() + rng.normal(0, 18, m), 300, 850).round().astype(int)
    bki_delinq_24m = rng.poisson(np.exp(-1.2 + 0.85 * latent))
    bki_inquiries_6m = rng.poisson(np.exp(0.2 + 0.35 * latent + 0.3 * (prod == 2)))
    existing_debt_payment = income * np.clip(rng.gamma(1.4, 0.12, m) * np.exp(0.25 * latent), 0, 0.9)

    # процентная ставка: ключевая ставка + продуктовый спред + риск-премия
    risk_premium = np.clip((680 - bureau) / 25, -3, 8)
    rate = key_rate[t_idx] * 0.6 + PROD_BASE_RATE_SPREAD[prod] + risk_premium + rng.normal(0, 1.0, m)
    rate = np.where(prod == 4, np.clip(rate, 5.5, 22), rate)  # льготные программы ипотеки
    rate = np.round(np.clip(rate, 4.9, 49.9), 1)

    card_limit = np.where(prod == 1, amount, 0)
    new_payment = np.where(prod == 1, 0.05 * card_limit * 0.5, annuity_payment(amount, rate, term))
    dti = (existing_debt_payment + new_payment) / income

    # политика одобрения: cut-off по скору + лимит нагрузки; ужесточение после шока 2022
    tighten = np.where((t_idx >= 38) & (t_idx <= 50), 25, 0) + np.where(t_idx >= 66, 10, 0)
    score_ok = bureau >= PROD_CUTOFF[prod] + tighten
    dti_limit = np.where(t_idx >= 60, 0.65, 0.75)  # регуляторные ограничения ПДН
    dti_ok = dti <= dti_limit
    delinq_ok = bki_delinq_24m <= 2
    approved = score_ok & dti_ok & delinq_ok
    # ручной андеррайтинг: часть пограничных одобряется, часть «хороших» отклоняется
    approved = np.where(~approved & (rng.random(m) < 0.06), True, approved)
    approved = np.where(approved & (rng.random(m) < 0.04), False, approved)

    reject_reason = np.select(
        [approved, ~delinq_ok, ~score_ok, ~dti_ok],
        [None, "Негативная кредитная история", "Низкий скоринговый балл", "Высокая долговая нагрузка (ПДН)"],
        "Решение андеррайтера",
    )
    # не все одобренные заявки клиенты забирают
    issued = approved & (rng.random(m) < np.where(prod == 1, 0.80, 0.88))

    apps = pd.DataFrame({
        "application_id": np.arange(5_000_001, 5_000_001 + m),
        "client_id": c["client_id"].to_numpy(),
        "application_date": pd.DatetimeIndex(app_date).normalize(),
        "product_type": np.array(PRODUCTS)[prod],
        "requested_amount": amount,
        "term_months": np.where(prod == 1, None, term),
        "interest_rate": rate,
        "channel": c["acquisition_channel"].to_numpy(),
        "age_at_application": np.round(age, 1),
        "monthly_income": income,
        "existing_debt_payment": np.round(existing_debt_payment, -1),
        "dti": np.round(dti, 4),
        "bureau_score": bureau,
        "bki_delinquencies_24m": bki_delinq_24m,
        "bki_inquiries_6m": bki_inquiries_6m,
        "decision": np.where(approved, "Одобрено", "Отказ"),
        "reject_reason": reject_reason,
        "is_issued": issued,
    })
    apps["_prod"] = prod
    apps["_latent"] = latent
    apps["_risk_static"] = c["_risk_static"].to_numpy()
    apps["_t"] = t_idx
    apps["_new_payment"] = new_payment
    apps = apps.sort_values(["client_id", "application_date"]).reset_index(drop=True)
    apps["n_prev_loans_bank"] = apps.groupby("client_id")["is_issued"].cumsum() - apps["is_issued"]
    return apps


def true_risk_logit(apps: pd.DataFrame) -> np.ndarray:
    """«Истинный» лог-риск кредита: именно его пытается восстановить скоринг."""
    age = apps["age_at_application"].to_numpy()
    age_eff = np.where(age < 25, 0.45, np.where(age < 30, 0.2, np.where(age > 65, 0.15, 0.0)))
    z = (
        -0.0080 * (apps["bureau_score"].to_numpy() - 650)
        + 1.6 * np.clip(apps["dti"].to_numpy() - 0.35, -0.3, 0.8)
        - 0.22 * np.log(apps["monthly_income"].to_numpy() / 55_000)
        + 0.18 * apps["bki_delinquencies_24m"].to_numpy()
        + 0.07 * np.minimum(apps["bki_inquiries_6m"].to_numpy(), 8)
        - 0.12 * np.minimum(apps["n_prev_loans_bank"].to_numpy(), 3)
        + age_eff
        + PROD_RISK[apps["_prod"].to_numpy()]
        + apps["_risk_static"].to_numpy()
        + 0.55 * apps["_latent"].to_numpy()
    )
    return z


# ---------------------------------------------------------------------------
# Помесячная симуляция жизни кредита
# ---------------------------------------------------------------------------
def simulate_loans(cfg: GenConfig, apps: pd.DataFrame, rng: np.random.Generator):
    start = pd.Timestamp(cfg.start_date)
    report = pd.Timestamp(cfg.report_date)
    n_months = month_index(pd.DatetimeIndex([report]), start)[0] + 1
    stress = macro_stress_by_month(n_months + 1)

    loans = apps[apps["is_issued"]].copy().reset_index(drop=True)
    n = len(loans)
    loans["loan_id"] = np.arange(9_000_001, 9_000_001 + n)
    loans["issue_date"] = loans["application_date"] + pd.to_timedelta(rng.integers(0, 6, n), unit="D")
    loans["issue_date"] = loans["issue_date"].where(loans["issue_date"] <= report, report)
    issue_t = month_index(loans["issue_date"], start)

    prod = loans["_prod"].to_numpy()
    is_card = prod == 1
    term = np.where(is_card, 10_000, loans["term_months"].fillna(0).to_numpy().astype(int))
    principal = loans["requested_amount"].to_numpy().astype(float)
    rate = loans["interest_rate"].to_numpy()
    pay = annuity_payment(principal, rate, np.where(is_card, 36, term))
    i_m = rate / 100 / 12

    # индивидуальный шок (потеря работы, болезнь и т.п.) — не наблюдается ни банком, ни БКИ
    z = true_risk_logit(loans) + rng.normal(0, 1.0, n)
    r = np.exp(z)  # относительный риск
    loans["_true_r"] = r

    base01 = 0.0042                      # базовая месячная вероятность пропуска платежа
    roll = {1: 0.30, 2: 0.55, 3: 0.68, 4: 0.82, 5: 0.88, 6: 0.92}
    cure_share = {1: 0.82, 2: 0.55, 3: 0.35, 4: 0.12, 5: 0.08, 6: 0.05}

    horizon = n_months - 1 - issue_t      # сколько месяцев кредит наблюдается до отчётной даты
    max_h = int(horizon.max())

    state_m = np.zeros(n, dtype=int)      # число пропущенных платежей подряд (0 = текущий)
    paid_k = np.zeros(n, dtype=int)
    alive = np.ones(n, dtype=bool)
    status = np.full(n, "Активен", dtype=object)
    close_t = np.full(n, -1)
    first_def_mob = np.full(n, -1)
    max_dpd_bucket = np.zeros(n, dtype=int)
    writeoff_amt = np.zeros(n)
    util = np.where(is_card, np.clip(rng.beta(2, 3, n) + 0.1 * np.tanh(z), 0.05, 1.0), 0.0)
    prepay_base = np.where(prod == 4, 0.006, np.where(is_card, 0.0, 0.017)) * np.exp(-0.25 * z)

    records = []
    for mob in range(1, max_h + 1):
        act = alive & (mob <= horizon)
        if not act.any():
            continue
        ids = np.flatnonzero(act)
        cal_t = issue_t[ids] + mob
        season = 0.55 + 1.15 * (mob / 7) * np.exp(1 - mob / 7)
        m = state_m[ids]
        u = rng.random(len(ids))

        new_m = m.copy()
        paid_now = np.zeros(len(ids), dtype=int)

        cur = m == 0
        p01 = np.clip(base01 * r[ids] * season * stress[cal_t], 0, 0.6)
        miss = cur & (u < p01)
        new_m[miss] = 1
        paid_now[cur & ~miss] = 1

        dl = ~cur
        if dl.any():
            mm = m[dl]
            p_roll = np.clip(np.array([roll.get(k, 0.95) for k in mm]) * r[ids][dl] ** 0.35
                             * np.sqrt(stress[cal_t][dl]), 0, 0.97)
            p_cure = (1 - p_roll) * np.array([cure_share.get(k, 0.03) for k in mm])
            uu = u[dl]
            rolled = uu < p_roll
            cured = (~rolled) & (uu < p_roll + p_cure)
            stay = ~(rolled | cured)
            nm = mm.copy()
            nm[rolled] = mm[rolled] + 1
            nm[cured] = 0
            pn = np.zeros(len(mm), dtype=int)
            pn[cured] = mm[cured] + 1
            pn[stay] = 1
            new_m[dl] = nm
            paid_now[dl] = pn

        state_m[ids] = new_m
        paid_k[ids] = np.minimum(paid_k[ids] + paid_now, term[ids])

        # первый выход в дефолт (90+)
        newly_def = (new_m >= 4) & (first_def_mob[ids] < 0)
        first_def_mob[ids[newly_def]] = mob
        max_dpd_bucket[ids] = np.maximum(max_dpd_bucket[ids], np.minimum(new_m, 4))

        # остаток долга
        k = paid_k[ids]
        n_term = term[ids]
        ii = i_m[ids]
        bal_inst = principal[ids] * ((1 + ii) ** n_term - (1 + ii) ** k) / ((1 + ii) ** n_term - 1)
        card = is_card[ids]
        if card.any():
            drift = np.where(new_m[card] > 0, 0.04, rng.normal(0, 0.06, card.sum()))
            util[ids[card]] = np.clip(util[ids[card]] + drift, 0.0, 1.15)
        balance = np.where(card, util[ids] * principal[ids], bal_inst)
        sched = np.where(card, np.maximum(0.05 * balance, np.minimum(balance, 1000)), pay[ids])
        actual = np.where(card, np.where(paid_now > 0, sched * paid_now * rng.uniform(1, 2.5, len(ids)), 0),
                          sched * paid_now)

        # события закрытия
        # списание: часть кредитов списывается после 180+ дней, остальные — после 360+
        wo = ((new_m >= 7) & (rng.random(len(ids)) < 0.12)) | (new_m >= 13)
        closed = (~card) & (paid_k[ids] >= n_term) & ~wo
        prepay = (new_m == 0) & (rng.random(len(ids)) < prepay_base[ids]) & ~wo & ~closed
        card_close = card & (new_m == 0) & (rng.random(len(ids)) < 0.007)

        actual = np.where(prepay & ~card, actual + balance, actual)
        balance = np.where(closed | prepay | card_close, 0.0, balance)
        writeoff_amt[ids[wo]] = balance[wo]

        dpd = np.where(new_m == 0, 0, (new_m - 1) * 30 + rng.integers(1, 31, len(ids)))
        records.append(pd.DataFrame({
            "loan_id": loans["loan_id"].to_numpy()[ids],
            "_t": cal_t,
            "mob": mob,
            "dpd": dpd,
            "outstanding_principal": np.round(balance, 2),
            "overdue_amount": np.round(np.where(new_m > 0, sched * new_m, 0), 2),
            "scheduled_payment": np.round(sched, 2),
            "actual_payment": np.round(actual, 2),
            "is_written_off": wo,
        }))

        for mask, label in [(wo, "Списан"), (closed, "Погашен"), (prepay, "Досрочно погашен"),
                            (card_close, "Закрыт")]:
            if mask.any():
                alive[ids[mask]] = False
                status[ids[mask]] = label
                close_t[ids[mask]] = cal_t[mask]

    snaps = pd.concat(records, ignore_index=True)
    month_ends = pd.date_range(start, periods=n_months + 1, freq="ME")
    snaps["report_month"] = month_ends[snaps["_t"].to_numpy()]
    snaps = snaps.drop(columns="_t")

    # итоговые признаки по кредиту
    in_default_now = alive & (state_m >= 4)
    status = np.where(in_default_now, "Дефолт (90+)", status)
    status = np.where(alive & (state_m.astype(int) > 0) & (state_m < 4), "Просрочка", status)

    recov = np.array([RECOVERY_RATE[PRODUCTS[p]] for p in prod])
    recov = np.clip(recov + rng.normal(0, 0.08, n), 0, 0.95)
    loans_out = pd.DataFrame({
        "loan_id": loans["loan_id"],
        "application_id": loans["application_id"],
        "client_id": loans["client_id"],
        "product_type": loans["product_type"],
        "issue_date": loans["issue_date"].dt.normalize(),
        "amount": principal,
        "credit_limit": np.where(is_card, principal, None),
        "term_months": loans["term_months"],
        "interest_rate": rate,
        "monthly_payment": np.where(is_card, None, np.round(pay, 2)),
        "is_secured": np.isin(prod, [3, 4]),
        "status": status,
        "close_date": np.where(close_t >= 0, month_ends[np.maximum(close_t, 0)], pd.NaT),
        "first_default_mob": np.where(first_def_mob > 0, first_def_mob, None),
        "max_dpd_bucket_ever": np.array(["0", "1-30", "31-60", "61-90", "90+"])[max_dpd_bucket],
        "writeoff_amount": np.round(writeoff_amt, 2),
        "recovered_amount": np.round(writeoff_amt * recov, 2),
    })
    loans_out["close_date"] = pd.to_datetime(loans_out["close_date"])
    return loans_out, snaps, loans


# ---------------------------------------------------------------------------
# Транзакции и отток
# ---------------------------------------------------------------------------
def generate_transactions(cfg: GenConfig, clients: pd.DataFrame, rng: np.random.Generator):
    report = pd.Timestamp(cfg.report_date)
    n = len(clients)
    seg = clients["segment"].to_numpy()
    lam = np.select([seg == "Premium", seg == "Affluent"], [7.0, 4.0], 2.2) * rng.lognormal(0, 0.5, n)

    # отток: экспоненциальное время жизни, зарплатные клиенты и держатели депозитов уходят реже
    mean_life = 34 * np.where(clients["is_salary_client"], 2.2, 1.0) * np.where(clients["has_deposit"], 1.5, 1.0)
    mean_life = mean_life * np.where(clients["acquisition_channel"].isin(["Сайт", "Партнёр (POS)"]), 0.6, 1.0)
    life_m = rng.exponential(mean_life)
    churn_date = clients["registration_date"] + pd.to_timedelta(life_m * 30.4, unit="D")
    churned = churn_date < report - pd.Timedelta(days=60)
    end = churn_date.where(churned, report)
    active_months = ((end - clients["registration_date"]).dt.days / 30.4).clip(lower=0.2).to_numpy()

    n_txn = rng.poisson(lam * active_months)
    cid = np.repeat(clients["client_id"].to_numpy(), n_txn)
    reg_rep = np.repeat(clients["registration_date"].to_numpy(), n_txn)
    span = np.repeat(((end - clients["registration_date"]).dt.total_seconds()).to_numpy(), n_txn)
    ts = reg_rep + pd.to_timedelta(rng.random(len(cid)) * span, unit="s").to_numpy()
    seg_rep = np.repeat(seg, n_txn)

    cat = rng.choice(len(MCC), len(cid), p=MCC_P / MCC_P.sum())
    seg_mult = np.select([seg_rep == "Premium", seg_rep == "Affluent"], [2.6, 1.6], 1.0)
    amount = MCC_MEDIAN[cat] * seg_mult * rng.lognormal(0, MCC_SIGMA[cat])
    amount = np.round(np.clip(amount, 10, 2_000_000), 2)
    channel = np.where(cat == 11, "Банкомат",
                       np.where(np.isin(cat, [4, 8, 12]) | (rng.random(len(cid)) < 0.15), "Онлайн", "POS-терминал"))
    txn_type = np.where(cat == 11, "Снятие наличных", np.where(cat == 12, "Перевод", "Покупка"))
    refund = (txn_type == "Покупка") & (rng.random(len(cid)) < 0.012)
    txn_type = np.where(refund, "Возврат", txn_type)
    amount = np.where(refund, -amount, amount)

    tx = pd.DataFrame({
        "client_id": cid,
        "txn_datetime": pd.DatetimeIndex(ts).floor("s"),
        "amount": amount,
        "mcc_category": np.array(MCC)[cat],
        "channel": channel,
        "txn_type": txn_type,
    }).sort_values("txn_datetime", kind="stable").reset_index(drop=True)
    tx.insert(0, "txn_id", np.arange(1, len(tx) + 1))
    return tx, churned.to_numpy()


# ---------------------------------------------------------------------------
# A/B-тест маркетинговой кампании
# ---------------------------------------------------------------------------
def generate_ab_test(cfg: GenConfig, clients: pd.DataFrame, churned: np.ndarray, loans: pd.DataFrame,
                     rng: np.random.Generator) -> pd.DataFrame:
    """Кампания по кросс-продаже кредитной карты (push + персональная ставка), март 2026.

    Рандомизация 50/50 среди активных клиентов без кредитной карты. Истинный эффект:
    +1.3 п.п. к конверсии в среднем, сильнее в сегменте Mass, почти нулевой у Premium.
    """
    campaign_start = pd.Timestamp("2026-03-01")
    has_card = set(loans.loc[loans["product_type"] == "Кредитная карта", "client_id"])
    elig = clients[(~churned) & (clients["registration_date"] < campaign_start - pd.Timedelta(days=90))
                   & (~clients["client_id"].isin(has_card))].copy()
    m = len(elig)
    group = rng.choice(["control", "treatment"], m)
    seg = elig["segment"].to_numpy()
    base = np.select([seg == "Premium", seg == "Affluent"], [0.030, 0.045], 0.052)
    uplift = np.select([seg == "Premium", seg == "Affluent"], [0.002, 0.010], 0.016)
    p = base + uplift * (group == "treatment")
    converted = rng.random(m) < p
    spend = np.where(converted, np.round(rng.lognormal(9.6, 0.8, m), 2), 0.0)
    opened_push = np.where(group == "treatment", rng.random(m) < 0.42, False)
    return pd.DataFrame({
        "client_id": elig["client_id"].to_numpy(),
        "campaign_id": "CC_CROSS_SELL_2026_03",
        "assignment_date": campaign_start,
        "group": group,
        "segment": seg,
        "push_opened": opened_push,
        "converted_30d": converted,
        "card_spend_30d": spend,
    })


# ---------------------------------------------------------------------------
# Проблемы качества данных (для демонстрации очистки)
# ---------------------------------------------------------------------------
def inject_quality_issues(clients: pd.DataFrame, tx: pd.DataFrame, rng: np.random.Generator):
    clients = clients.copy()
    n = len(clients)
    # 1) пропуски дохода и образования
    clients.loc[rng.random(n) < 0.025, "monthly_income"] = np.nan
    clients.loc[rng.random(n) < 0.015, "education"] = None
    # 2) доход введён в копейках (×100) — грубые выбросы
    typo = rng.random(n) < 0.002
    clients.loc[typo, "monthly_income"] = clients.loc[typo, "monthly_income"] * 100
    # 3) разное написание регионов
    variants = {"Москва": ["москва", "г. Москва", "Москва "], "Санкт-Петербург": ["СПб", "г. Санкт-Петербург"],
                "Республика Татарстан": ["Татарстан"], "Республика Башкортостан": ["Башкортостан"]}
    for canon, alts in variants.items():
        mask = (clients["region"] == canon) & (rng.random(n) < 0.05)
        clients.loc[mask, "region"] = rng.choice(alts, mask.sum())
    # 4) дубли клиентов (повторная выгрузка из CRM)
    dups = clients.sample(150, random_state=1)
    clients = pd.concat([clients, dups], ignore_index=True)
    # 5) дубли транзакций (повторная загрузка процессинга)
    tx_dups = tx.sample(frac=0.002, random_state=2)
    tx = pd.concat([tx, tx_dups], ignore_index=True).sort_values("txn_datetime", kind="stable")
    return clients, tx.reset_index(drop=True)


# ---------------------------------------------------------------------------
def main(cfg: GenConfig) -> dict[str, pd.DataFrame]:
    t0 = time.time()
    rng = np.random.default_rng(cfg.seed)
    cfg.out_dir.mkdir(parents=True, exist_ok=True)

    clients = generate_clients(cfg, rng)
    apps = generate_applications(cfg, clients, rng)
    loans, snaps, _ = simulate_loans(cfg, apps, rng)
    tx, churned = generate_transactions(cfg, clients, rng)
    ab = generate_ab_test(cfg, clients, churned, loans, rng)

    clients_out = clients[[c for c in clients.columns if not c.startswith("_")]]
    apps_out = apps[[c for c in apps.columns if not c.startswith("_")]]
    if cfg.inject_quality_issues:
        clients_out, tx = inject_quality_issues(clients_out, tx, rng)

    tables = {
        "clients": clients_out,
        "applications": apps_out,
        "loans": loans,
        "loan_monthly_snapshots": snaps,
        "card_transactions": tx,
        "campaign_ab_test": ab,
    }
    for name, df in tables.items():
        df.to_parquet(cfg.out_dir / f"{name}.parquet", index=False)
        print(f"  {name:<24} {len(df):>10,} строк")
    print(f"Готово за {time.time() - t0:.1f} c → {cfg.out_dir}")
    return tables


def cli() -> None:
    p = argparse.ArgumentParser(description="Генерация синтетических данных банка")
    p.add_argument("--clients", type=int, default=GenConfig.n_clients)
    p.add_argument("--seed", type=int, default=SEED)
    p.add_argument("--out", type=Path, default=RAW_DIR)
    p.add_argument("--clean", action="store_true", help="не вносить проблемы качества данных")
    a = p.parse_args()
    main(GenConfig(n_clients=a.clients, seed=a.seed, out_dir=a.out, inject_quality_issues=not a.clean))


if __name__ == "__main__":
    cli()
