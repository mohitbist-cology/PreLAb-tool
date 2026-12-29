from __future__ import annotations

import pytest

from app.services.dosing import calculate_dilution_c1v1, calculate_dose_plan_summary, convert_unit


def test_unit_conversions():
    assert convert_unit(180, "g", "kg") == pytest.approx(0.18)
    assert convert_unit(500, "µg", "mg") == pytest.approx(0.5)
    assert convert_unit(250, "µL", "mL") == pytest.approx(0.25)
    assert convert_unit(1000, "µg/kg", "mg/kg") == pytest.approx(1.0)
    with pytest.raises(ValueError):
        convert_unit(10, "mg", "mL")


def test_prompt_exact_example_180g_400mg_per_kg():
    res = calculate_dose_plan_summary(
        animals=[{"id": 1, "animal_id": "RAT-1", "latest_weight_g": 180.0}],
        drug_name="Extract X",
        prescribed_dose=400.0,
        dose_unit="mg/kg",
        concentration=50.0,
        concentration_unit="mg/mL",
        frequency_per_day=1,
        duration_days=10,
        max_volume_ml_per_kg=10.0,
        overage_percent=10.0,
    )
    row = res["animal_doses"][0]
    assert row["drug_dose_mg"] == pytest.approx(72.0)
    assert row["admin_volume_ml"] == pytest.approx(1.44)
    assert row["max_allowable_volume_ml"] == pytest.approx(1.8)
    assert row["exceeds_limit"] is False
    assert res["safety_warning"] is False
    assert res["totals"]["drug_total_study_mg"] == pytest.approx(720.0)
    assert res["totals"]["drug_total_study_with_overage_mg"] == pytest.approx(792.0)


def test_volume_threshold_warning_blocks_approval():
    res = calculate_dose_plan_summary(
        animals=[
            {"id": 1, "animal_id": "RAT-OK", "latest_weight_g": 200.0},
            {"id": 2, "animal_id": "RAT-FLAG", "latest_weight_g": 250.0},
        ],
        drug_name="Test Drug",
        prescribed_dose=200.0,
        concentration=15.0,  # 200 / 15 = 13.33 mL/kg > 10 mL/kg
        max_volume_ml_per_kg=10.0,
    )
    assert res["safety_warning"] is True
    assert res["approval_status"] == "NOT APPROVED FOR ADMINISTRATION"
    assert len(res["flagged_animals"]) == 2
    assert res["min_concentration_required_mg_per_ml"] == pytest.approx(20.0)


def test_dilution_c1v1():
    out = calculate_dilution_c1v1(c1=100.0, v1=None, c2=20.0, v2=10.0)
    assert out["solved_for"] == "V1"
    assert out["v1"] == pytest.approx(2.0)
    assert out["vehicle_to_add"] == pytest.approx(8.0)
