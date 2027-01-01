from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, Response, status
from sqlalchemy.orm import Session

from app.audit import record_audit
from app.database import get_db
from app.models import BodyWeightRecord, DosePlan, ExperimentalGroup, Project, Subject, User
from app.routers.subjects import _natural_key
from app.schemas import DilutionRequest, DosePlanCreate, UnitConvertRequest
from app.security import get_current_user, get_owned_project_or_404, require_roles
from app.services.dosing import calculate_dilution_c1v1, calculate_dose_plan_summary, convert_unit
from app.services.reports import build_dosing_worksheet_pdf, build_dosing_worksheet_xlsx
from app.services.undo import record_undo, serialize_dose_plan

router = APIRouter(prefix="/doses", tags=["Dose Calculation Engine"])


def _fetch_weight_history(db: Session, subject_ids: list[int]) -> dict[int, list[tuple[str, float]]]:
    if not subject_ids:
        return {}
    recs = (
        db.query(BodyWeightRecord.subject_id, BodyWeightRecord.recorded_at, BodyWeightRecord.weight_g)
        .filter(BodyWeightRecord.subject_id.in_(subject_ids))
        .order_by(BodyWeightRecord.recorded_at.asc())
        .all()
    )
    out: dict[int, list[tuple[str, float]]] = {}
    for sid, rec_at, wt_g in recs:
        out.setdefault(sid, []).append((rec_at.strftime("%Y-%m-%d"), float(wt_g)))
    return out


def _compute_plan_payload(db: Session, plan: DosePlan, role: str) -> dict:
    animals = sorted(
        db.query(Subject)
        .filter(Subject.project_id == plan.project_id, Subject.group_id == plan.group_id)
        .all(),
        key=lambda s: _natural_key(s.blinded_code or s.animal_id) if role == "Observer" else _natural_key(s.animal_id),
    )
    wh_map = _fetch_weight_history(db, [s.id for s in animals])
    summary = calculate_dose_plan_summary(
        animals=[
            {
                "id": s.id,
                "animal_id": s.animal_id,
                "blinded_code": s.blinded_code,
                "cage_number": s.cage_number,
                "sex": s.sex,
                "latest_weight_g": s.latest_weight_g,
                "is_dropped_out": s.is_dropped_out,
                "is_deceased": s.is_deceased,
            }
            for s in animals
        ],
        drug_name=plan.drug_name,
        prescribed_dose=plan.prescribed_dose,
        dose_unit=plan.dose_unit,
        concentration=plan.concentration,
        concentration_unit=plan.concentration_unit,
        frequency_per_day=plan.frequency_per_day,
        duration_days=plan.duration_days,
        max_volume_ml_per_kg=plan.max_volume_ml_per_kg,
        overage_percent=plan.overage_percent,
        route=plan.route,
        vehicle_type=plan.vehicle_type,
        weight_history_by_subject=wh_map,
    )
    # Keep persisted status synced with live body weights
    if plan.approval_status != summary["approval_status"]:
        plan.approval_status = summary["approval_status"]
        db.commit()

    group = db.query(ExperimentalGroup).filter(ExperimentalGroup.id == plan.group_id).first()
    group_label = (group.blinded_code if (role == "Observer" and group and group.blinded_code) else (group.name if group else f"Group {plan.group_id}"))
    return {
        "id": plan.id,
        "project_id": plan.project_id,
        "group_id": plan.group_id,
        "group_name": group_label,
        "group_code": (group.blinded_code if (role == "Observer" and group and group.blinded_code) else (group.code if group else "")),
        "notes": plan.notes,
        "updated_at": plan.updated_at.isoformat() if plan.updated_at else None,
        "summary": summary,
    }


@router.post("/quick-calculate")
def quick_calculate(
    body_weight_g: float,
    prescribed_dose: float,
    dose_unit: str = "mg/kg",
    concentration: float | None = None,
    concentration_unit: str = "mg/mL",
    vehicle_volume_ml: float | None = None,
    vehicle_volume_ml_per_kg: float | None = None,
    max_volume_ml_per_kg: float = 10.0,
    frequency_per_day: int = 1,
    duration_days: int = 1,
    overage_percent: float = 0.0,
    vehicle_type: str = "0.9% Normal Saline",
    current_user: User = Depends(get_current_user),
):
    if body_weight_g <= 0:
        raise HTTPException(status_code=400, detail="Body weight must be greater than 0 g.")
    if prescribed_dose < 0:
        raise HTTPException(status_code=400, detail="Prescribed dose cannot be negative.")
    if max_volume_ml_per_kg <= 0:
        raise HTTPException(status_code=400, detail="Max volume limit (mL/kg) must be greater than 0.")

    bw_kg = body_weight_g / 1000.0
    dose_mg_per_kg = convert_unit(prescribed_dose, dose_unit, "mg/kg")
    dose_mg = bw_kg * dose_mg_per_kg

    # Resolve concentration from direct vehicle volume when researcher specifies how much vehicle to dissolve in
    if vehicle_volume_ml is None and vehicle_volume_ml_per_kg is None and concentration is None:
        # Pure dose-only calculation: Dose (mg) = Std Dose (mg/kg) * Body Weight (kg)
        return {
            "mode": "dose_only",
            "drug_name": "Extract / Drug",
            "prescribed_dose": prescribed_dose,
            "dose_unit": dose_unit,
            "dose_mg_per_kg": round(dose_mg_per_kg, 6),
            "body_weight_g": round(body_weight_g, 2),
            "body_weight_kg": round(bw_kg, 6),
            "drug_dose_mg": round(dose_mg, 4),
            "drug_dose_ug": round(dose_mg * 1000.0, 2),
            "formula": f"{prescribed_dose} {dose_unit} × {bw_kg:.4f} kg = {dose_mg:.4f} mg",
            "max_volume_ml_per_kg": max_volume_ml_per_kg,
            "max_allowable_volume_ml": round(bw_kg * max_volume_ml_per_kg, 4),
            "safety_warning": False,
        }

    if vehicle_volume_ml is not None:
        if vehicle_volume_ml <= 0:
            raise HTTPException(status_code=400, detail="Vehicle volume (mL) must be greater than 0.")
        if dose_mg == 0:
            eff_conc = 1.0
            eff_conc_unit = "mg/mL"
            summary = calculate_dose_plan_summary(
                animals=[{"id": None, "animal_id": "SINGLE-ANIMAL", "latest_weight_g": body_weight_g}],
                drug_name="Extract / Drug",
                prescribed_dose=0.0,
                dose_unit=dose_unit,
                concentration=eff_conc,
                concentration_unit=eff_conc_unit,
                frequency_per_day=frequency_per_day,
                duration_days=duration_days,
                max_volume_ml_per_kg=max_volume_ml_per_kg,
                overage_percent=overage_percent,
                vehicle_type=vehicle_type,
            )
            summary["animal_doses"][0]["admin_volume_ml"] = round(vehicle_volume_ml, 4)
            summary["animal_doses"][0]["admin_volume_ul"] = round(vehicle_volume_ml * 1000.0, 2)
            summary["resulting_concentration_mg_per_ml"] = 0.0
            return summary
        eff_conc = dose_mg / vehicle_volume_ml
        eff_conc_unit = "mg/mL"
    elif vehicle_volume_ml_per_kg is not None:
        if vehicle_volume_ml_per_kg <= 0:
            raise HTTPException(status_code=400, detail="Vehicle dosing volume (mL/kg) must be greater than 0.")
        vol_ml = bw_kg * vehicle_volume_ml_per_kg
        eff_conc = (dose_mg / vol_ml) if vol_ml > 0 and dose_mg > 0 else 1.0
        eff_conc_unit = "mg/mL"
        summary = calculate_dose_plan_summary(
            animals=[{"id": None, "animal_id": "SINGLE-ANIMAL", "latest_weight_g": body_weight_g}],
            drug_name="Extract / Drug",
            prescribed_dose=prescribed_dose,
            dose_unit=dose_unit,
            concentration=eff_conc,
            concentration_unit=eff_conc_unit,
            frequency_per_day=frequency_per_day,
            duration_days=duration_days,
            max_volume_ml_per_kg=max_volume_ml_per_kg,
            overage_percent=overage_percent,
            vehicle_type=vehicle_type,
        )
        if dose_mg == 0:
            summary["animal_doses"][0]["admin_volume_ml"] = round(vol_ml, 4)
            summary["animal_doses"][0]["admin_volume_ul"] = round(vol_ml * 1000.0, 2)
            summary["resulting_concentration_mg_per_ml"] = 0.0
        else:
            summary["resulting_concentration_mg_per_ml"] = round(eff_conc, 4)
        return summary
    else:
        if concentration is None or concentration <= 0:
            raise HTTPException(status_code=400, detail="Enter either a Vehicle Volume to dissolve in, or a valid Concentration (> 0).")
        eff_conc = concentration
        eff_conc_unit = concentration_unit

    try:
        summary = calculate_dose_plan_summary(
            animals=[{"id": None, "animal_id": "SINGLE-ANIMAL", "latest_weight_g": body_weight_g}],
            drug_name="Extract / Drug",
            prescribed_dose=prescribed_dose,
            dose_unit=dose_unit,
            concentration=eff_conc,
            concentration_unit=eff_conc_unit,
            frequency_per_day=frequency_per_day,
            duration_days=duration_days,
            max_volume_ml_per_kg=max_volume_ml_per_kg,
            overage_percent=overage_percent,
            vehicle_type=vehicle_type,
        )
        summary["resulting_concentration_mg_per_ml"] = round(convert_unit(eff_conc, eff_conc_unit, "mg/mL"), 4)
        return summary
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.post("/dilution")
def solve_dilution(payload: DilutionRequest, current_user: User = Depends(get_current_user)):
    try:
        return calculate_dilution_c1v1(
            c1=payload.c1,
            v1=payload.v1,
            c2=payload.c2,
            v2=payload.v2,
            conc_unit=payload.conc_unit,
            vol_unit=payload.vol_unit,
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.post("/convert-unit")
def convert_units_endpoint(payload: UnitConvertRequest, current_user: User = Depends(get_current_user)):
    try:
        res = convert_unit(payload.value, payload.from_unit, payload.to_unit)
        return {"input": payload.value, "from_unit": payload.from_unit, "to_unit": payload.to_unit, "result": round(res, 8)}
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.get("/project/{project_id}")
def list_dose_plans(
    project_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    get_owned_project_or_404(db, project_id, current_user)
    plans = db.query(DosePlan).filter(DosePlan.project_id == project_id).order_by(DosePlan.group_id.asc()).all()
    if not plans:
        return []

    # Batch-fetch all subjects, weight history, and groups once (avoids N+1 remote DB roundtrips!)
    groups_map = {
        g.id: g for g in db.query(ExperimentalGroup).filter(ExperimentalGroup.project_id == project_id).all()
    }
    plans = sorted(
        plans,
        key=lambda p: (
            (groups_map[p.group_id].sort_order, groups_map[p.group_id].id) if p.group_id in groups_map else (999999, 999999),
            p.id,
        ),
    )
    all_animals = sorted(
        db.query(Subject).filter(Subject.project_id == project_id).all(),
        key=lambda s: _natural_key(s.blinded_code or s.animal_id) if current_user.role == "Observer" else _natural_key(s.animal_id),
    )
    wh_map = _fetch_weight_history(db, [s.id for s in all_animals])
    animals_by_group: dict[int, list[dict]] = {}
    for s in all_animals:
        if s.group_id is None:
            continue
        animals_by_group.setdefault(s.group_id, []).append({
            "id": s.id,
            "animal_id": s.animal_id,
            "blinded_code": s.blinded_code,
            "cage_number": s.cage_number,
            "sex": s.sex,
            "latest_weight_g": s.latest_weight_g,
            "is_dropped_out": s.is_dropped_out,
            "is_deceased": s.is_deceased,
        })

    dirty = False
    results = []
    for plan in plans:
        summary = calculate_dose_plan_summary(
            animals=animals_by_group.get(plan.group_id, []),
            drug_name=plan.drug_name,
            prescribed_dose=plan.prescribed_dose,
            dose_unit=plan.dose_unit,
            concentration=plan.concentration,
            concentration_unit=plan.concentration_unit,
            frequency_per_day=plan.frequency_per_day,
            duration_days=plan.duration_days,
            max_volume_ml_per_kg=plan.max_volume_ml_per_kg,
            overage_percent=plan.overage_percent,
            route=plan.route,
            vehicle_type=plan.vehicle_type,
            weight_history_by_subject=wh_map,
        )
        if plan.approval_status != summary["approval_status"]:
            plan.approval_status = summary["approval_status"]
            dirty = True
        group = groups_map.get(plan.group_id)
        group_label = (
            group.blinded_code
            if (current_user.role == "Observer" and group and group.blinded_code)
            else (group.name if group else f"Group {plan.group_id}")
        )
        group_code = (
            group.blinded_code
            if (current_user.role == "Observer" and group and group.blinded_code)
            else (group.code if group else "")
        )
        results.append({
            "id": plan.id,
            "project_id": plan.project_id,
            "group_id": plan.group_id,
            "group_name": group_label,
            "group_code": group_code,
            "notes": plan.notes,
            "updated_at": plan.updated_at.isoformat() if plan.updated_at else None,
            "summary": summary,
        })
    if dirty:
        db.commit()
    return results


@router.post("/plans", status_code=status.HTTP_201_CREATED)
def create_or_update_dose_plan(
    payload: DosePlanCreate,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_roles("PI", "Researcher")),
):
    from app.models import BodyWeightRecord, Project

    get_owned_project_or_404(db, payload.project_id, current_user, require_write=True)
    group = (
        db.query(ExperimentalGroup)
        .filter(ExperimentalGroup.id == payload.group_id, ExperimentalGroup.project_id == payload.project_id)
        .first()
    )
    if not group:
        raise HTTPException(status_code=404, detail="Experimental group not found in this project.")

    # Optional: allow researcher to enter individual animal body weights right while creating the group dose plan
    manual_subject_ids: list[int] = []
    if payload.manual_weights_g:
        project = db.query(Project).filter(Project.id == payload.project_id).first()
        existing_in_grp = db.query(Subject).filter(Subject.project_id == payload.project_id, Subject.group_id == payload.group_id).count()
        existing_ids = {s.animal_id for s in db.query(Subject).filter(Subject.project_id == payload.project_id).all()}
        for idx, wt in enumerate(payload.manual_weights_g, start=existing_in_grp + 1):
            if wt <= 0:
                continue
            seq = idx
            candidate_id = f"{group.code}-{seq:02d}"
            while candidate_id in existing_ids:
                seq += 1
                candidate_id = f"{group.code}-{seq:02d}"
            existing_ids.add(candidate_id)
            subj = Subject(
                project_id=payload.project_id,
                animal_id=candidate_id,
                species=(project.species_default if project and project.species_default else "Rat"),
                strain=(project.strain_default if project and project.strain_default else "Wistar"),
                sex="Unspecified",
                baseline_weight_g=float(wt),
                latest_weight_g=float(wt),
                group_id=group.id,
                health_status="Healthy",
                treatment_status="Active",
                remarks="Added via Extract Dose Calculator",
            )
            db.add(subj)
            db.flush()
            manual_subject_ids.append(subj.id)
            db.add(BodyWeightRecord(subject_id=subj.id, weight_g=float(wt), recorded_by_id=current_user.id, notes="Initial weight from Group Dose Plan"))

    conc_val = float(payload.concentration) if (payload.concentration is not None and payload.concentration > 0) else 0.0
    plan = DosePlan(
        project_id=payload.project_id,
        group_id=payload.group_id,
        drug_name=payload.drug_name.strip(),
        prescribed_dose=payload.prescribed_dose,
        dose_unit=payload.dose_unit,
        concentration=conc_val,
        concentration_unit=payload.concentration_unit,
        route=payload.route,
        frequency_per_day=payload.frequency_per_day,
        duration_days=payload.duration_days,
        vehicle_type=payload.vehicle_type,
        max_volume_ml_per_kg=payload.max_volume_ml_per_kg,
        overage_percent=payload.overage_percent,
        notes=payload.notes,
        updated_by_id=current_user.id,
    )
    db.add(plan)
    db.flush()
    out = _compute_plan_payload(db, plan, current_user.role)
    plan.approval_status = out["summary"]["approval_status"]

    record_undo(
        db,
        user=current_user,
        project_id=plan.project_id,
        tab="dosing",
        label=f"Created dose plan '{plan.drug_name}' ({group.code})",
        action_type="dose_plan_created",
        snapshot={"plan_id": plan.id, "manual_subject_ids": manual_subject_ids},
    )
    record_audit(
        db,
        action="DOSE_PLAN_CREATED",
        entity_type="DosePlan",
        entity_id=plan.id,
        project_id=plan.project_id,
        user=current_user,
        details={
            "drug_name": plan.drug_name,
            "group": group.name,
            "dose": f"{plan.prescribed_dose} {plan.dose_unit}",
            "concentration": "Dose-only" if conc_val == 0 else f"{plan.concentration} {plan.concentration_unit}",
            "manual_animals_added": len(payload.manual_weights_g or []),
            "approval_status": plan.approval_status,
        },
    )
    db.commit()
    return out


@router.put("/plans/{plan_id}")
def update_dose_plan(
    plan_id: int,
    payload: DosePlanCreate,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_roles("PI", "Researcher")),
):
    plan = db.query(DosePlan).filter(DosePlan.id == plan_id).first()
    if not plan:
        raise HTTPException(status_code=404, detail="Dose plan not found.")
    get_owned_project_or_404(db, plan.project_id, current_user, require_write=True)
    data = payload.model_dump(exclude={"manual_weights_g"})
    data["concentration"] = float(data["concentration"]) if (data.get("concentration") is not None and data["concentration"] > 0) else 0.0
    prev_plan = {k: getattr(plan, k) for k in data.keys()}
    prev_plan["approval_status"] = plan.approval_status
    for k, v in data.items():
        setattr(plan, k, v)
    plan.updated_by_id = current_user.id
    out = _compute_plan_payload(db, plan, current_user.role)
    plan.approval_status = out["summary"]["approval_status"]
    record_undo(
        db,
        user=current_user,
        project_id=plan.project_id,
        tab="dosing",
        label=f"Updated dose plan '{plan.drug_name}'",
        action_type="dose_plan_updated",
        snapshot={"plan_id": plan.id, "prev": prev_plan},
    )
    record_audit(
        db,
        action="DOSE_PLAN_UPDATED",
        entity_type="DosePlan",
        entity_id=plan.id,
        project_id=plan.project_id,
        user=current_user,
        details={"drug_name": plan.drug_name, "approval_status": plan.approval_status},
    )
    db.commit()
    return out


@router.delete("/plans/{plan_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_dose_plan(
    plan_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_roles("PI", "Researcher")),
):
    plan = db.query(DosePlan).filter(DosePlan.id == plan_id).first()
    if not plan:
        raise HTTPException(status_code=404, detail="Dose plan not found.")
    get_owned_project_or_404(db, plan.project_id, current_user, require_write=True)
    pid, drug = plan.project_id, plan.drug_name
    record_undo(
        db,
        user=current_user,
        project_id=pid,
        tab="dosing",
        label=f"Deleted dose plan '{drug}'",
        action_type="dose_plan_deleted",
        snapshot={"plan": serialize_dose_plan(plan)},
    )
    db.delete(plan)
    record_audit(
        db,
        action="DOSE_PLAN_DELETED",
        entity_type="DosePlan",
        entity_id=plan_id,
        project_id=pid,
        user=current_user,
        details={"drug_name": drug},
    )
    db.commit()


@router.get("/plans/{plan_id}/export/xlsx")
def export_dose_plan_xlsx(
    plan_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    plan = db.query(DosePlan).filter(DosePlan.id == plan_id).first()
    if not plan:
        raise HTTPException(status_code=404, detail="Dose plan not found.")
    project = get_owned_project_or_404(db, plan.project_id, current_user)
    data = _compute_plan_payload(db, plan, current_user.role)
    xlsx = build_dosing_worksheet_xlsx(
        project_title=project.title if project else "Study",
        researcher_name=current_user.full_name,
        group_name=data["group_name"],
        summary=data["summary"],
    )
    return Response(
        content=xlsx,
        media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        headers={"Content-Disposition": f'attachment; filename="dosing_worksheet_plan_{plan_id}.xlsx"'},
    )


@router.get("/plans/{plan_id}/export/pdf")
def export_dose_plan_pdf(
    plan_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    plan = db.query(DosePlan).filter(DosePlan.id == plan_id).first()
    if not plan:
        raise HTTPException(status_code=404, detail="Dose plan not found.")
    project = get_owned_project_or_404(db, plan.project_id, current_user)
    data = _compute_plan_payload(db, plan, current_user.role)
    pdf = build_dosing_worksheet_pdf(
        project_title=project.title if project else "Study",
        researcher_name=current_user.full_name,
        group_name=data["group_name"],
        summary=data["summary"],
    )
    return Response(
        content=pdf,
        media_type="application/pdf",
        headers={"Content-Disposition": f'attachment; filename="dosing_worksheet_plan_{plan_id}.pdf"'},
    )
