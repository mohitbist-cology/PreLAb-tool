from __future__ import annotations

import pytest

from app.security import decrypt_master_key, encrypt_master_key
from app.services.randomization import run_randomization


def _sample_subjects():
    weights = [150, 152, 155, 160, 162, 165, 170, 172, 175, 180, 182, 185, 190, 192, 195, 200]
    return [
        {"id": i + 1, "animal_id": f"R-{i+1:02d}", "sex": "Male" if i % 2 == 0 else "Female", "baseline_weight_g": w, "cage_number": f"C-{(i//2)+1}"}
        for i, w in enumerate(weights)
    ]


def _sample_groups():
    return [
        {"id": 1, "name": "Control", "code": "CTL", "color": "#64748b"},
        {"id": 2, "name": "Model", "code": "MOD", "color": "#dc2626"},
        {"id": 3, "name": "Low Dose", "code": "LOW", "color": "#0284c7"},
        {"id": 4, "name": "High Dose", "code": "HIGH", "color": "#0f766e"},
    ]


def test_seeded_randomization_is_reproducible():
    s, g = _sample_subjects(), _sample_groups()
    a1, b1, c1 = run_randomization(subjects=s, groups=g, method="weight_stratified", seed=4242, block_size=4)
    a2, b2, c2 = run_randomization(subjects=s, groups=g, method="weight_stratified", seed=4242, block_size=4)
    assert [(x["subject_id"], x["actual_group_id"], x["blinded_animal_code"]) for x in a1] == [
        (x["subject_id"], x["actual_group_id"], x["blinded_animal_code"]) for x in a2
    ]
    assert c1 == c2
    assert b1["max_smd"] == b2["max_smd"]
    # Equal group counts with 16 animals / 4 groups
    assert all(gs["n"] == 4 for gs in b1["groups"])


def test_sex_stratified_balances_sex():
    s, g = _sample_subjects(), _sample_groups()
    allocs, bal, _ = run_randomization(subjects=s, groups=g, method="sex_stratified", seed=123, block_size=4)
    assert len(allocs) == 16
    for grp in bal["groups"]:
        assert grp["sex_counts"]["Male"] == 2
        assert grp["sex_counts"]["Female"] == 2


def test_master_key_encryption_and_wrong_password():
    payload = {"seed": 99, "allocations": [{"animal_id": "R-01", "group": "CTL"}]}
    ct, salt = encrypt_master_key(payload, "strong-secret-99")
    assert "R-01" not in ct
    decoded = decrypt_master_key(ct, salt, "strong-secret-99")
    assert decoded == payload
    with pytest.raises(ValueError):
        decrypt_master_key(ct, salt, "wrong-password")
