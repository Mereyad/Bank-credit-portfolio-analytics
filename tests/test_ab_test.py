"""Unit tests for the A/B test statistics."""
import numpy as np
import pytest
from statsmodels.stats.proportion import proportions_ztest

from bankanalytics.ab_test import (
    bootstrap_diff_ci,
    mde_for_proportion,
    required_n_per_group,
    srm_test,
    standardized_mean_difference,
    two_proportion_ztest,
)


def test_ztest_matches_known_values():
    r = two_proportion_ztest(x_c=100, n_c=1000, x_t=130, n_t=1000)
    assert r["abs_diff"] == pytest.approx(0.03)
    assert r["rel_lift"] == pytest.approx(0.3)
    # reference: statsmodels pooled two-proportion z-test
    z_ref, p_ref = proportions_ztest([130, 100], [1000, 1000])
    assert r["z"] == pytest.approx(z_ref)
    assert r["p_value"] == pytest.approx(p_ref)
    assert r["ci_low"] < 0.03 < r["ci_high"]


def test_ztest_no_difference():
    r = two_proportion_ztest(50, 1000, 50, 1000)
    assert r["abs_diff"] == 0
    assert r["p_value"] == pytest.approx(1.0)


def test_srm_detects_broken_split():
    assert srm_test(5000, 5050) > 0.05
    assert srm_test(5000, 5600) < 0.001


def test_bootstrap_ci_contains_true_difference():
    rng = np.random.default_rng(0)
    control = rng.binomial(1, 0.10, 20000).astype(float)
    treatment = rng.binomial(1, 0.12, 20000).astype(float)
    low, high = bootstrap_diff_ci(control, treatment, n_boot=1000)
    assert low < 0.02 < high


def test_smd_balanced_groups():
    rng = np.random.default_rng(1)
    a, b = rng.normal(0, 1, 5000), rng.normal(0, 1, 5000)
    assert abs(standardized_mean_difference(a, b)) < 0.1


def test_power_helpers_are_consistent():
    # with n from required_n_per_group, the MDE must be close to the planned effect
    n = required_n_per_group(0.05, 0.06)
    assert 7000 < n < 9000
    assert mde_for_proportion(0.05, int(n)) == pytest.approx(0.01, abs=0.001)
