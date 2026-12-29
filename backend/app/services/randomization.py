from __future__ import annotations

import math
import string
from typing import Any

import numpy as np


def _generate_blinded_code(prefix: str, index: int, rng: np.random.Generator) -> str:
    letters = "".join(rng.choice(list(string.ascii_uppercase), size=2))
    num = int(rng.integers(100, 999))
    return f"{prefix}-{index:03d}-{letters}{num}"


def _permuted_block_sequence(group_ids: list[int], block_size: int, rng: np.random.Generator) -> list[int]:
    k = len(group_ids)
    reps = max(1, block_size // k)
    block = group_ids * reps
    arr = np.array(block, dtype=int)
    rng.shuffle(arr)
    return arr.tolist()


def compute_balance_metrics(
    allocations: list[dict[str, Any]],
    group_map: dict[int, dict[str, Any]],
) -> dict[str, Any]:
    """Compute descriptive baseline weight balance and pairwise standardized mean differences (SMD)."""
    by_group: dict[int, list[dict[str, Any]]] = {gid: [] for gid in group_map}
    for row in allocations:
        by_group.setdefault(row["actual_group_id"], []).append(row)

    group_summaries = []
    for gid, meta in group_map.items():
        rows = by_group.get(gid, [])
        weights = [float(r["baseline_weight_g"]) for r in rows]
        sex_counts: dict[str, int] = {}
        for r in rows:
            s = r.get("sex", "Unknown")
            sex_counts[s] = sex_counts.get(s, 0) + 1
        if weights:
            mean_w = float(np.mean(weights))
            sd_w = float(np.std(weights, ddof=1)) if len(weights) > 1 else 0.0
            min_w = float(np.min(weights))
            max_w = float(np.max(weights))
        else:
            mean_w = sd_w = min_w = max_w = 0.0
        group_summaries.append({
            "group_id": gid,
            "group_name": meta["name"],
            "group_code": meta["code"],
            "blinded_group_code": meta.get("blinded_code"),
            "color": meta.get("color", "#0f766e"),
            "n": len(weights),
            "mean_weight_g": round(mean_w, 3),
            "sd_weight_g": round(sd_w, 3),
            "min_weight_g": round(min_w, 3),
            "max_weight_g": round(max_w, 3),
            "sex_counts": sex_counts,
            "weights": [round(w, 2) for w in weights],
        })

    # Pairwise Standardized Mean Differences (SMD)
    pairwise_smd = []
    max_smd = 0.0
    for i in range(len(group_summaries)):
        for j in range(i + 1, len(group_summaries)):
            g1 = group_summaries[i]
            g2 = group_summaries[j]
            if g1["n"] == 0 or g2["n"] == 0:
                continue
            pooled_var = (g1["sd_weight_g"] ** 2 + g2["sd_weight_g"] ** 2) / 2.0
            if pooled_var > 0:
                smd = abs(g1["mean_weight_g"] - g2["mean_weight_g"]) / math.sqrt(pooled_var)
            else:
                smd = 0.0
            max_smd = max(max_smd, smd)
            pairwise_smd.append({
                "pair": f"{g1['group_code']} vs {g2['group_code']}",
                "smd": round(smd, 4),
            })

    return {
        "groups": group_summaries,
        "pairwise_smd": pairwise_smd,
        "max_smd": round(max_smd, 4),
        "note": (
            "Randomization is executed exactly once using the specified seed without repeated re-randomization "
            "or p-value selection. Standardized Mean Difference (SMD) quantifies baseline balance descriptively."
        ),
    }


def run_randomization(
    *,
    subjects: list[dict[str, Any]],
    groups: list[dict[str, Any]],
    method: str,
    seed: int,
    block_size: int | None = None,
) -> tuple[list[dict[str, Any]], dict[str, Any], dict[int, str]]:
    """
    Execute reproducible seeded randomization.

    Returns:
      - allocations: list of dicts with subject_id, blinded_animal_code, blinded_group_code, actual_group_id, stratum_label, allocation_order
      - balance_metrics: descriptive balance summary including SMD
      - blinded_group_codes: dict mapping actual_group_id -> blinded_group_code
    """
    if len(groups) < 2:
        raise ValueError("At least 2 experimental groups are required for randomization.")
    if len(subjects) < len(groups):
        raise ValueError(
            f"At least {len(groups)} active animals are required to allocate across {len(groups)} groups."
        )
    if method not in ("simple", "block", "weight_stratified", "sex_stratified"):
        raise ValueError(f"Unsupported randomization method: {method}")

    rng = np.random.Generator(np.random.PCG64(int(seed)))
    k = len(groups)
    group_ids = [int(g["id"]) for g in groups]

    # Assign reproducible blinded group codes (e.g., G-A, G-B, ...) shuffled across actual groups
    code_labels = [f"GRP-{string.ascii_uppercase[i]}" if i < 26 else f"GRP-{i+1}" for i in range(k)]
    shuffled_labels = list(code_labels)
    rng.shuffle(shuffled_labels)
    blinded_group_codes: dict[int, str] = {gid: shuffled_labels[idx] for idx, gid in enumerate(group_ids)}
    group_map = {
        int(g["id"]): {**g, "blinded_code": blinded_group_codes[int(g["id"])]}
        for g in groups
    }

    effective_block_size = block_size if (block_size and block_size >= k and block_size % k == 0) else k

    ordered_assignments: list[tuple[dict[str, Any], int, str]] = []

    if method == "simple":
        subj_copy = list(subjects)
        rng.shuffle(subj_copy)
        for idx, subj in enumerate(subj_copy):
            gid = int(rng.choice(group_ids))
            ordered_assignments.append((subj, gid, "All"))

    elif method == "block":
        subj_copy = list(subjects)
        rng.shuffle(subj_copy)
        seq: list[int] = []
        while len(seq) < len(subj_copy):
            seq.extend(_permuted_block_sequence(group_ids, effective_block_size, rng))
        for idx, subj in enumerate(subj_copy):
            b_num = (idx // effective_block_size) + 1
            ordered_assignments.append((subj, seq[idx], f"Block {b_num}"))

    elif method == "weight_stratified":
        # Sort by baseline weight and assign in randomized blocks of similar weights
        sorted_subj = sorted(subjects, key=lambda s: (float(s["baseline_weight_g"]), str(s["animal_id"])))
        seq: list[int] = []
        for start in range(0, len(sorted_subj), effective_block_size):
            chunk = sorted_subj[start : start + effective_block_size]
            block_seq = _permuted_block_sequence(group_ids, effective_block_size, rng)
            stratum_idx = (start // effective_block_size) + 1
            w_min = min(float(c["baseline_weight_g"]) for c in chunk)
            w_max = max(float(c["baseline_weight_g"]) for c in chunk)
            stratum_label = f"Weight Block {stratum_idx} ({w_min:.1f}–{w_max:.1f} g)"
            for i, subj in enumerate(chunk):
                ordered_assignments.append((subj, block_seq[i], stratum_label))

    elif method == "sex_stratified":
        by_sex: dict[str, list[dict[str, Any]]] = {}
        for subj in subjects:
            sx = str(subj.get("sex") or "Unspecified")
            by_sex.setdefault(sx, []).append(subj)
        for sx in sorted(by_sex.keys()):
            pool = sorted(by_sex[sx], key=lambda s: (float(s["baseline_weight_g"]), str(s["animal_id"])))
            for start in range(0, len(pool), effective_block_size):
                chunk = pool[start : start + effective_block_size]
                block_seq = _permuted_block_sequence(group_ids, effective_block_size, rng)
                b_num = (start // effective_block_size) + 1
                stratum_label = f"{sx} — Block {b_num}"
                for i, subj in enumerate(chunk):
                    ordered_assignments.append((subj, block_seq[i], stratum_label))

    # Generate unique blinded animal codes decoupled from original ID order
    code_indices = list(range(1, len(ordered_assignments) + 1))
    rng.shuffle(code_indices)

    allocations = []
    for order_idx, ((subj, gid, stratum), code_num) in enumerate(zip(ordered_assignments, code_indices), start=1):
        b_animal_code = _generate_blinded_code("ANM", code_num, rng)
        allocations.append({
            "subject_id": int(subj["id"]),
            "animal_id": subj["animal_id"],
            "sex": subj.get("sex", "Unknown"),
            "baseline_weight_g": float(subj["baseline_weight_g"]),
            "cage_number": subj.get("cage_number"),
            "blinded_animal_code": b_animal_code,
            "blinded_group_code": blinded_group_codes[gid],
            "actual_group_id": gid,
            "actual_group_name": group_map[gid]["name"],
            "actual_group_code": group_map[gid]["code"],
            "stratum_label": stratum,
            "allocation_order": order_idx,
        })

    # Sort blinded allocations by blinded animal code order for neutral presentation
    balance_metrics = compute_balance_metrics(allocations, group_map)
    return allocations, balance_metrics, blinded_group_codes
