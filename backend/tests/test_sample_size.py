from __future__ import annotations

import pytest
from statsmodels.stats.power import FTestAnovaPower, TTestIndPower, TTestPower

from app.services.sample_size import (
    calculate_sample_size,
    compute_effect_size_helper,
    generate_iaec_justification,
)


def test_independent_t_matches_statsmodels():
    res = calculate_sample_size({
        "test_type": "independent_t",
        "mode": "a_priori",
        "effect_size": 0.8,
        "alpha": 0.05,
        "power": 0.80,
        "tails": "two",
        "allocation_ratio": 1.0,
        "attrition_rate": 0.15,
    })
    sm = TTestIndPower().solve_power(effect_size=0.8, alpha=0.05, power=0.80, ratio=1.0, alternative="two-sided")
    assert abs(res["min_sample_size_per_group"] - int(round(sm + 0.4999))) <= 0
    # Power check at solved n matches statsmodels closely
    sm_pwr = TTestIndPower().power(effect_size=0.8, nobs1=res["min_sample_size_per_group"], alpha=0.05, ratio=1.0, alternative="two-sided")
    assert abs(res["achieved_power"] - sm_pwr) < 1e-4
    # 15% attrition on 26 -> ceil(26 / 0.85) = 31
    assert res["attrition_adjusted_per_group"] == 31


def test_paired_and_one_sample_t_match_statsmodels():
    paired = calculate_sample_size({
        "test_type": "paired_t",
        "mode": "power",
        "effect_size": 0.7,
        "n_per_group": 20,
        "alpha": 0.05,
        "tails": "two",
    })
    sm_pwr = TTestPower().power(effect_size=0.7, nobs=20, alpha=0.05, alternative="two-sided")
    assert abs(paired["achieved_power"] - sm_pwr) < 1e-4

    one_s = calculate_sample_size({
        "test_type": "one_sample_t",
        "mode": "a_priori",
        "effect_size": 0.65,
        "alpha": 0.05,
        "power": 0.90,
        "tails": "one",
    })
    assert one_s["achieved_power"] >= 0.90


def test_one_way_anova_matches_statsmodels():
    res = calculate_sample_size({
        "test_type": "one_way_anova",
        "mode": "power",
        "effect_size": 0.5,
        "n_per_group": 10,
        "num_groups": 4,
        "alpha": 0.05,
    })
    # statsmodels FTestAnovaPower uses total nobs = k * n_per_group
    sm_pwr = FTestAnovaPower().power(effect_size=0.5, nobs=40, alpha=0.05, k_groups=4)
    assert abs(res["achieved_power"] - sm_pwr) < 1e-4
    assert res["df1"] == 3
    assert res["df2"] == 36


def test_two_way_anova_and_sensitivity():
    res = calculate_sample_size({
        "test_type": "two_way_anova",
        "mode": "a_priori",
        "effect_size": 0.45,
        "factor_a_levels": 2,
        "factor_b_levels": 3,
        "two_way_effect": "interaction",
        "alpha": 0.05,
        "power": 0.80,
    })
    assert res["df1"] == 2
    assert res["num_groups_or_cells"] == 6
    assert res["achieved_power"] >= 0.80

    sens = calculate_sample_size({
        "test_type": "independent_t",
        "mode": "sensitivity",
        "n_per_group": 12,
        "alpha": 0.05,
        "power": 0.80,
        "tails": "two",
    })
    assert sens["effect_size_used"] > 1.0
    assert abs(sens["achieved_power"] - 0.80) < 0.005


def test_effect_size_helpers():
    d = compute_effect_size_helper({"kind": "two_groups", "mean1": 10, "mean2": 14, "sd1": 4, "sd2": 4, "n1": 10, "n2": 10})
    assert d["value"] == 1.0

    dz = compute_effect_size_helper({"kind": "paired", "mean_diff": 5, "sd_diff": 10})
    assert dz["value"] == 0.5

    f = compute_effect_size_helper({"kind": "anova", "group_means": [10, 12, 14], "sd_within": 2})
    assert f["value"] > 0.8


def test_justification_requires_source():
    res = calculate_sample_size({
        "test_type": "one_way_anova",
        "mode": "a_priori",
        "effect_size": 0.6,
        "num_groups": 4,
        "alpha": 0.05,
        "power": 0.80,
    })
    with pytest.raises(ValueError):
        generate_iaec_justification(res, primary_outcome="Open arm time", effect_size_source="")
    txt = generate_iaec_justification(res, primary_outcome="Open arm time", effect_size_source="Internal pilot study (2025)")
    assert "Reduction" in txt
    assert "Internal pilot study (2025)" in txt
    assert "does not constitute ethical approval" in txt
