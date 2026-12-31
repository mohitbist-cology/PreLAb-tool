from __future__ import annotations

from typing import Any

MASS_TO_MG = {
    "µg": 1e-3,
    "ug": 1e-3,
    "mcg": 1e-3,
    "mg": 1.0,
    "g": 1e3,
    "kg": 1e6,
}

VOLUME_TO_ML = {
    "µL": 1e-3,
    "uL": 1e-3,
    "mL": 1.0,
    "ml": 1.0,
}

CONC_TO_MG_PER_ML = {
    "mg/mL": 1.0,
    "mg/ml": 1.0,
    "µg/mL": 1e-3,
    "ug/mL": 1e-3,
    "g/mL": 1e3,
}

DOSE_TO_MG_PER_KG = {
    "mg/kg": 1.0,
    "µg/kg": 1e-3,
    "ug/kg": 1e-3,
}


def convert_unit(value: float, from_unit: str, to_unit: str) -> float:
    if value < 0:
        raise ValueError("Value for unit conversion cannot be negative.")
    if from_unit in MASS_TO_MG and to_unit in MASS_TO_MG:
        return value * MASS_TO_MG[from_unit] / MASS_TO_MG[to_unit]
    if from_unit in VOLUME_TO_ML and to_unit in VOLUME_TO_ML:
        return value * VOLUME_TO_ML[from_unit] / VOLUME_TO_ML[to_unit]
    if from_unit in CONC_TO_MG_PER_ML and to_unit in CONC_TO_MG_PER_ML:
        return value * CONC_TO_MG_PER_ML[from_unit] / CONC_TO_MG_PER_ML[to_unit]
    if from_unit in DOSE_TO_MG_PER_KG and to_unit in DOSE_TO_MG_PER_KG:
        return value * DOSE_TO_MG_PER_KG[from_unit] / DOSE_TO_MG_PER_KG[to_unit]
    raise ValueError(f"Incompatible units for conversion: '{from_unit}' → '{to_unit}'.")


def calculate_dilution_c1v1(
    c1: float | None = None,
    v1: float | None = None,
    c2: float | None = None,
    v2: float | None = None,
    conc_unit: str = "mg/mL",
    vol_unit: str = "mL",
) -> dict[str, Any]:
    """Solve C1 * V1 = C2 * V2 for whichever single variable is None."""
    provided = [c1, v1, c2, v2]
    none_count = sum(1 for x in provided if x is None)
    if none_count != 1:
        raise ValueError("Provide exactly 3 of the 4 values (C1, V1, C2, V2) to solve the missing variable.")
    for val in provided:
        if val is not None and val <= 0:
            raise ValueError("All concentrations and volumes must be strictly greater than 0.")

    if c1 is None:
        assert v1 is not None and c2 is not None and v2 is not None
        c1 = (c2 * v2) / v1
        solved_for = "C1"
    elif v1 is None:
        assert c1 is not None and c2 is not None and v2 is not None
        v1 = (c2 * v2) / c1
        solved_for = "V1"
    elif c2 is None:
        assert c1 is not None and v1 is not None and v2 is not None
        c2 = (c1 * v1) / v2
        solved_for = "C2"
    else:
        assert c1 is not None and v1 is not None and c2 is not None
        v2 = (c1 * v1) / c2
        solved_for = "V2"

    vehicle_to_add = v2 - v1 if v2 >= v1 else None
    warning = None
    if v1 > v2:
        warning = "Stock volume V1 exceeds final volume V2; check whether concentration C2 is greater than stock C1."

    return {
        "solved_for": solved_for,
        "c1": round(c1, 6),
        "v1": round(v1, 6),
        "c2": round(c2, 6),
        "v2": round(v2, 6),
        "conc_unit": conc_unit,
        "vol_unit": vol_unit,
        "vehicle_to_add": round(vehicle_to_add, 6) if vehicle_to_add is not None else None,
        "formula": "C₁ × V₁ = C₂ × V₂",
        "warning": warning,
    }


def calculate_dose_plan_summary(
    *,
    animals: list[dict[str, Any]],
    drug_name: str,
    prescribed_dose: float,
    dose_unit: str = "mg/kg",
    concentration: float | None = None,
    concentration_unit: str = "mg/mL",
    frequency_per_day: int = 1,
    duration_days: int = 1,
    max_volume_ml_per_kg: float = 10.0,
    overage_percent: float = 0.0,
    route: str = "Oral (p.o.)",
    vehicle_type: str = "0.9% Normal Saline",
    weight_history_by_subject: dict[int, list[tuple[str, float]]] | None = None,
) -> dict[str, Any]:
    if prescribed_dose < 0:
        raise ValueError("Prescribed dose cannot be negative.")
    dose_only_mode = concentration is None or concentration <= 0
    if frequency_per_day < 1:
        raise ValueError("Dosing frequency per day must be at least 1.")
    if duration_days < 1:
        raise ValueError("Treatment duration must be at least 1 day.")
    if max_volume_ml_per_kg <= 0:
        raise ValueError("Maximum administration volume limit (mL/kg) must be strictly greater than 0.")
    if overage_percent < 0 or overage_percent > 200:
        raise ValueError("Overage percentage must be between 0% and 200%.")

    dose_mg_per_kg = convert_unit(prescribed_dose, dose_unit, "mg/kg")
    conc_mg_per_ml = 0.0 if dose_only_mode else convert_unit(float(concentration), concentration_unit, "mg/mL")
    min_conc_required = dose_mg_per_kg / max_volume_ml_per_kg

    rows = []
    flagged_animals = []
    total_drug_per_admin_mg = 0.0
    total_vol_per_admin_ml = 0.0
    total_bw_g = 0.0
    total_cumulative_mg = 0.0
    all_logged_dates: set[str] = set()

    for a in animals:
        if a.get("is_dropped_out") or a.get("is_deceased"):
            continue
        bw_g = float(a["latest_weight_g"])
        if bw_g <= 0:
            raise ValueError(f"Animal {a.get('animal_id')} has an invalid body weight ({bw_g} g).")
        bw_kg = bw_g / 1000.0
        drug_mg = bw_kg * dose_mg_per_kg
        drug_today_animal_mg = drug_mg * frequency_per_day

        # Cumulative actual drug for this animal using latest recorded weight per unique weigh-in date
        sid = a.get("id")
        hist = weight_history_by_subject.get(sid, []) if (weight_history_by_subject and sid is not None) else []
        if hist:
            latest_by_date: dict[str, float] = {}
            for d_str, w_val in hist:
                if w_val > 0:
                    latest_by_date[d_str] = float(w_val)
                    all_logged_dates.add(d_str)
            cum_animal_mg = sum((w / 1000.0) * dose_mg_per_kg * frequency_per_day for w in latest_by_date.values())
            logged_days = len(latest_by_date)
        else:
            cum_animal_mg = drug_today_animal_mg
            logged_days = 1 if sid is not None else 0

        if dose_only_mode:
            vol_ml = 0.0
            vol_ul = 0.0
            max_vol_ml = bw_kg * max_volume_ml_per_kg
            exceeds = False
        else:
            vol_ml = drug_mg / conc_mg_per_ml
            vol_ul = vol_ml * 1000.0
            max_vol_ml = bw_kg * max_volume_ml_per_kg
            exceeds = vol_ml > (max_vol_ml + 1e-9)

        total_bw_g += bw_g
        total_drug_per_admin_mg += drug_mg
        total_vol_per_admin_ml += vol_ml
        total_cumulative_mg += cum_animal_mg

        item = {
            "subject_id": sid,
            "animal_id": a["animal_id"],
            "blinded_code": a.get("blinded_code"),
            "cage_number": a.get("cage_number"),
            "sex": a.get("sex"),
            "body_weight_g": round(bw_g, 2),
            "body_weight_kg": round(bw_kg, 4),
            "drug_dose_mg": round(drug_mg, 4),
            "drug_today_mg": round(drug_today_animal_mg, 4),
            "drug_cumulative_mg": round(cum_animal_mg, 4),
            "logged_days": logged_days,
            "drug_dose_ug": round(drug_mg * 1000.0, 2),
            "admin_volume_ml": round(vol_ml, 4),
            "admin_volume_ul": round(vol_ul, 2),
            "max_allowable_volume_ml": round(max_vol_ml, 4),
            "volume_percent_of_limit": round((vol_ml / max_vol_ml) * 100.0, 1) if (not dose_only_mode and max_vol_ml > 0) else 0.0,
            "exceeds_limit": exceeds,
        }
        rows.append(item)
        if exceeds:
            flagged_animals.append({
                "animal_id": a["animal_id"],
                "blinded_code": a.get("blinded_code"),
                "calculated_volume_ml": round(vol_ml, 4),
                "permitted_volume_ml": round(max_vol_ml, 4),
                "excess_ml": round(vol_ml - max_vol_ml, 4),
            })

    total_drug_per_day_mg = total_drug_per_admin_mg * frequency_per_day
    total_drug_study_mg = total_drug_per_day_mg * duration_days
    overage_factor = 1.0 + (overage_percent / 100.0)

    total_vol_per_day_ml = total_vol_per_admin_ml * frequency_per_day
    total_vol_study_ml = total_vol_per_day_ml * duration_days

    if dose_only_mode:
        approval_status = "Dose-Only Calculation"
    elif flagged_animals:
        approval_status = "NOT APPROVED FOR ADMINISTRATION"
    else:
        approval_status = "Within Configured Volume Limit"

    return {
        "dose_only_mode": dose_only_mode,
        "drug_name": drug_name,
        "prescribed_dose": prescribed_dose,
        "dose_unit": dose_unit,
        "dose_mg_per_kg": round(dose_mg_per_kg, 6),
        "concentration": 0.0 if dose_only_mode else float(concentration),
        "concentration_unit": concentration_unit,
        "concentration_mg_per_ml": round(conc_mg_per_ml, 6),
        "route": route,
        "vehicle_type": vehicle_type,
        "frequency_per_day": frequency_per_day,
        "duration_days": duration_days,
        "total_administrations": frequency_per_day * duration_days,
        "max_volume_ml_per_kg": max_volume_ml_per_kg,
        "overage_percent": overage_percent,
        "min_concentration_required_mg_per_ml": round(min_conc_required, 4),
        "active_animal_count": len(rows),
        "animal_doses": rows,
        "totals": {
            "total_body_weight_g": round(total_bw_g, 2),
            "total_body_weight_kg": round(total_bw_g / 1000.0, 4),
            "drug_per_admin_mg": round(total_drug_per_admin_mg, 4),
            "drug_per_admin_with_overage_mg": round(total_drug_per_admin_mg * overage_factor, 4),
            "drug_per_day_mg": round(total_drug_per_day_mg, 4),
            "drug_per_day_with_overage_mg": round(total_drug_per_day_mg * overage_factor, 4),
            "drug_today_avg_per_animal_mg": round(total_drug_per_day_mg / len(rows), 4) if rows else 0.0,
            "drug_cumulative_group_mg": round(total_cumulative_mg, 4),
            "drug_cumulative_group_with_overage_mg": round(total_cumulative_mg * overage_factor, 4),
            "logged_weigh_in_days": len(all_logged_dates),
            "drug_total_study_mg": round(total_drug_study_mg, 4),
            "drug_total_study_with_overage_mg": round(total_drug_study_mg * overage_factor, 4),
            "volume_per_admin_ml": round(total_vol_per_admin_ml, 4),
            "volume_per_admin_with_overage_ml": round(total_vol_per_admin_ml * overage_factor, 4),
            "volume_per_day_ml": round(total_vol_per_day_ml, 4),
            "volume_per_day_with_overage_ml": round(total_vol_per_day_ml * overage_factor, 4),
            "volume_total_study_ml": round(total_vol_study_ml, 4),
            "volume_total_study_with_overage_ml": round(total_vol_study_ml * overage_factor, 4),
        },
        "safety_warning": bool(flagged_animals),
        "flagged_animals": flagged_animals,
        "approval_status": approval_status,
        "safety_disclaimer": (
            f"The configured ceiling ({max_volume_ml_per_kg} mL/kg per administration) is an application limit, "
            "NOT a universally safe volume for all species, routes, or formulations. Verify against institutional "
            "IAEC/IACUC SOPs before dosing. This tool never automatically reduces a prescribed dose."
        ),
        "formulas": {
            "individual_dose": "Dose (mg) = Body Weight (kg) × Prescribed Dose (mg/kg)",
            "admin_volume": "Volume (mL) = Individual Dose (mg) ÷ Concentration (mg/mL)",
            "min_concentration": "C_min (mg/mL) = Prescribed Dose (mg/kg) ÷ Max Volume Limit (mL/kg)",
        },
    }
