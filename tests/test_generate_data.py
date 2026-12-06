"""Проверки целостности синтетических данных (небольшой прогон генератора)."""
import pandas as pd
import pytest

from bankanalytics.generate_data import GenConfig, main


@pytest.fixture(scope="module")
def tables(tmp_path_factory):
    out = tmp_path_factory.mktemp("raw")
    return main(GenConfig(n_clients=3000, seed=1, out_dir=out, inject_quality_issues=False))


def test_primary_keys_unique(tables):
    assert tables["clients"]["client_id"].is_unique
    assert tables["applications"]["application_id"].is_unique
    assert tables["loans"]["loan_id"].is_unique
    assert not tables["loan_monthly_snapshots"].duplicated(["loan_id", "report_month"]).any()


def test_foreign_keys(tables):
    assert tables["loans"]["client_id"].isin(tables["clients"]["client_id"]).all()
    assert tables["loans"]["application_id"].isin(tables["applications"]["application_id"]).all()
    assert tables["loan_monthly_snapshots"]["loan_id"].isin(tables["loans"]["loan_id"]).all()
    assert tables["card_transactions"]["client_id"].isin(tables["clients"]["client_id"]).all()


def test_only_approved_applications_issued(tables):
    apps = tables["applications"]
    assert (apps.loc[apps["is_issued"], "decision"] == "Одобрено").all()
    assert apps.loc[apps["decision"] == "Отказ", "reject_reason"].notna().all()


def test_dates_are_consistent(tables):
    clients, loans, apps = tables["clients"], tables["loans"], tables["applications"]
    m = loans.merge(apps[["application_id", "application_date"]], on="application_id")
    assert (m["issue_date"] >= m["application_date"]).all()
    reg = apps.merge(clients[["client_id", "registration_date"]], on="client_id")
    assert (reg["application_date"] >= reg["registration_date"]).all()
    assert tables["loan_monthly_snapshots"]["report_month"].max() <= pd.Timestamp("2026-06-30")


def test_snapshots_are_sane(tables):
    s = tables["loan_monthly_snapshots"]
    assert (s["dpd"] >= 0).all()
    assert (s["outstanding_principal"] >= -1e-6).all()
    assert (s["mob"] >= 1).all()
    # у дефолтных кредитов в истории должен быть DPD > 90
    loans = tables["loans"]
    defaulted = loans.loc[loans["first_default_mob"].notna(), "loan_id"]
    max_dpd = s[s["loan_id"].isin(defaulted)].groupby("loan_id")["dpd"].max()
    assert (max_dpd > 90).all()


def test_default_rate_plausible(tables):
    loans = tables["loans"]
    bad = loans["first_default_mob"].notna().mean()
    assert 0.02 < bad < 0.25


def test_ab_test_is_randomized(tables):
    ab = tables["campaign_ab_test"]
    assert ab["client_id"].is_unique
    share_treatment = (ab["group"] == "treatment").mean()
    assert 0.45 < share_treatment < 0.55
    # рандомизация: доли сегментов в группах почти одинаковые
    seg = pd.crosstab(ab["group"], ab["segment"], normalize="index")
    assert (seg.max() - seg.min()).max() < 0.05
