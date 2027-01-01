from __future__ import annotations

import csv
import io
import re
from datetime import date, datetime, timezone
from typing import Any

from fastapi import APIRouter, Depends, File, HTTPException, Response, UploadFile, status
from openpyxl import load_workbook
from sqlalchemy.orm import Session, joinedload

from app.audit import record_audit
from app.database import get_db
from app.models import (
    AnimalObservation,
    BodyWeightRecord,
    DosePlan,
    ExperimentalGroup,
    Project,
    Subject,
    User,
)
from app.schemas import BodyWeightCreate, ObservationCreate, SubjectCreate, SubjectUpdate
from app.security import get_current_user, get_owned_project_or_404, require_roles
from app.services.dosing import calculate_dose_plan_summary
from app.services.reports import build_subject_template_xlsx, make_csv_bytes
from app.services.undo import record_undo, serialize_subject

router = APIRouter(prefix="/subjects", tags=["Subject Manager"])


def _natural_key(text: str) -> list[int | str]:
    return [int(tok) if tok.isdigit() else tok.lower() for tok in re.split(r"(\d+)", text or "")]


def _sort_subjects_by_group_order(subjects: list[Subject], is_observer: bool = False) -> list[Subject]:
    if is_observer:
        return sorted(subjects, key=lambda s: _natural_key(s.blinded_code or s.animal_id))
    return sorted(
        subjects,
        key=lambda s: (
            (0, s.group.sort_order, s.group.id) if s.group is not None else (1, 999999, 999999),
            _natural_key(s.animal_id),
        ),
    )


def _serialize_subject(s: Subject, role: str) -> dict[str, Any]:
    # Observer role receives blinded codes only — actual treatment group name is withheld
    is_observer = role == "Observer"
    group_name = None
    group_code = None
    blinded_group_code = None
    if s.group:
        blinded_group_code = s.group.blinded_code
        if is_observer:
            group_name = s.group.blinded_code or "BLINDED"
            group_code = s.group.blinded_code or "BLINDED"
        else:
            group_name = s.group.name
            group_code = s.group.code

    return {
        "id": s.id,
        "project_id": s.project_id,
        "animal_id": s.animal_id,
        "blinded_code": s.blinded_code,
        "species": s.species,
        "strain": s.strain,
        "sex": s.sex,
        "age_value": s.age_value,
        "age_unit": s.age_unit,
        "baseline_weight_g": s.baseline_weight_g,
        "latest_weight_g": s.latest_weight_g,
        "cage_number": s.cage_number,
        "group_id": None if is_observer else s.group_id,
        "group_name": group_name,
        "group_code": group_code,
        "blinded_group_code": blinded_group_code,
        "acclimatization_date": s.acclimatization_date.isoformat() if s.acclimatization_date else None,
        "health_status": s.health_status,
        "treatment_status": s.treatment_status,
        "is_dropped_out": s.is_dropped_out,
        "dropout_reason": s.dropout_reason,
        "is_deceased": s.is_deceased,
        "mortality_date": s.mortality_date.isoformat() if s.mortality_date else None,
        "mortality_cause": s.mortality_cause,
        "remarks": s.remarks,
        "updated_at": s.updated_at.isoformat() if s.updated_at else None,
    }


def _refresh_dose_plan_status(db: Session, project_id: int, group_id: int | None) -> None:
    if not group_id:
        return
    plans = db.query(DosePlan).filter(DosePlan.project_id == project_id, DosePlan.group_id == group_id).all()
    if not plans:
        return
    animals = [
        {
            "id": s.id,
            "animal_id": s.animal_id,
            "latest_weight_g": s.latest_weight_g,
            "is_dropped_out": s.is_dropped_out,
            "is_deceased": s.is_deceased,
        }
        for s in db.query(Subject).filter(Subject.project_id == project_id, Subject.group_id == group_id).all()
    ]
    for p in plans:
        summary = calculate_dose_plan_summary(
            animals=animals,
            drug_name=p.drug_name,
            prescribed_dose=p.prescribed_dose,
            dose_unit=p.dose_unit,
            concentration=p.concentration,
            concentration_unit=p.concentration_unit,
            frequency_per_day=p.frequency_per_day,
            duration_days=p.duration_days,
            max_volume_ml_per_kg=p.max_volume_ml_per_kg,
            overage_percent=p.overage_percent,
            route=p.route,
            vehicle_type=p.vehicle_type,
        )
        p.approval_status = summary["approval_status"]


@router.get("/template/xlsx")
def download_template_xlsx():
    data = build_subject_template_xlsx()
    return Response(
        content=data,
        media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        headers={"Content-Disposition": 'attachment; filename="prelab_animals_template.xlsx"'},
    )


@router.get("/template/csv")
def download_template_csv():
    headers = [
        "animal_id", "species", "strain", "sex", "age_value", "age_unit",
        "baseline_weight_g", "cage_number", "acclimatization_date", "health_status", "remarks",
    ]
    rows = [
        ["RAT-001", "Rat", "Wistar", "Male", 8, "weeks", 182.4, "C-01", "2026-12-01", "Healthy", ""],
        ["RAT-002", "Rat", "Wistar", "Female", 8, "weeks", 164.2, "C-02", "2026-12-01", "Healthy", ""],
    ]
    return Response(
        content=make_csv_bytes(headers, rows),
        media_type="text/csv",
        headers={"Content-Disposition": 'attachment; filename="prelab_animals_template.csv"'},
    )


@router.get("/project/{project_id}")
def list_subjects(
    project_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    get_owned_project_or_404(db, project_id, current_user)
    rows = _sort_subjects_by_group_order(
        db.query(Subject)
        .options(joinedload(Subject.group))
        .filter(Subject.project_id == project_id)
        .all(),
        is_observer=(current_user.role == "Observer"),
    )
    return [_serialize_subject(s, current_user.role) for s in rows]


@router.post("/project/{project_id}", status_code=status.HTTP_201_CREATED)
def create_subject(
    project_id: int,
    payload: SubjectCreate,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_roles("PI", "Researcher")),
):
    project = get_owned_project_or_404(db, project_id, current_user, require_write=True)

    aid = payload.animal_id.strip()
    dup = db.query(Subject).filter(Subject.project_id == project_id, Subject.animal_id == aid).first()
    if dup:
        raise HTTPException(status_code=409, detail=f"Duplicate Animal ID '{aid}' already exists in this project.")

    latest_w = payload.latest_weight_g if payload.latest_weight_g is not None else payload.baseline_weight_g
    subj = Subject(
        project_id=project_id,
        animal_id=aid,
        species=payload.species.strip(),
        strain=payload.strain.strip(),
        sex=payload.sex.strip(),
        age_value=payload.age_value,
        age_unit=payload.age_unit,
        baseline_weight_g=payload.baseline_weight_g,
        latest_weight_g=latest_w,
        cage_number=payload.cage_number,
        group_id=payload.group_id,
        acclimatization_date=payload.acclimatization_date,
        health_status=payload.health_status,
        treatment_status=payload.treatment_status,
        remarks=payload.remarks,
    )
    db.add(subj)
    db.flush()
    db.add(
        BodyWeightRecord(
            subject_id=subj.id,
            weight_g=latest_w,
            recorded_by_id=current_user.id,
            notes="Initial baseline weight",
        )
    )
    _refresh_dose_plan_status(db, project_id, payload.group_id)
    record_undo(
        db,
        user=current_user,
        project_id=project_id,
        tab="subjects",
        label=f"Added animal '{subj.animal_id}'",
        action_type="subject_created",
        snapshot={"subject_id": subj.id, "group_id": subj.group_id},
    )
    record_audit(
        db,
        action="SUBJECT_CREATED",
        entity_type="Subject",
        entity_id=subj.id,
        project_id=project_id,
        user=current_user,
        details={"animal_id": subj.animal_id, "baseline_weight_g": subj.baseline_weight_g},
    )
    db.commit()
    db.refresh(subj)
    return _serialize_subject(subj, current_user.role)


@router.put("/{subject_id}")
def update_subject(
    subject_id: int,
    payload: SubjectUpdate,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_roles("PI", "Researcher")),
):
    subj = db.query(Subject).filter(Subject.id == subject_id).first()
    if not subj:
        raise HTTPException(status_code=404, detail="Animal not found.")
    get_owned_project_or_404(db, subj.project_id, current_user, require_write=True)
    changes = payload.model_dump(exclude_unset=True)
    if "animal_id" in changes and changes["animal_id"]:
        new_id = changes["animal_id"].strip()
        dup = (
            db.query(Subject)
            .filter(Subject.project_id == subj.project_id, Subject.animal_id == new_id, Subject.id != subj.id)
            .first()
        )
        if dup:
            raise HTTPException(status_code=409, detail=f"Duplicate Animal ID '{new_id}' already exists.")
        changes["animal_id"] = new_id

    prev_fields = {}
    for k in changes.keys():
        cv = getattr(subj, k, None)
        prev_fields[k] = cv.isoformat() if hasattr(cv, "isoformat") else cv
    prev_fields["treatment_status"] = subj.treatment_status
    for k, v in changes.items():
        setattr(subj, k, v)
    if subj.is_deceased:
        subj.treatment_status = "Deceased"
    elif subj.is_dropped_out:
        subj.treatment_status = "Dropped Out"

    _refresh_dose_plan_status(db, subj.project_id, subj.group_id)
    record_undo(
        db,
        user=current_user,
        project_id=subj.project_id,
        tab="subjects",
        label=f"Edited animal '{subj.animal_id}'",
        action_type="subject_updated",
        snapshot={"subject_id": subj.id, "prev": prev_fields},
    )
    record_audit(
        db,
        action="SUBJECT_UPDATED",
        entity_type="Subject",
        entity_id=subj.id,
        project_id=subj.project_id,
        user=current_user,
        details={"animal_id": subj.animal_id, "fields": list(changes.keys())},
    )
    db.commit()
    db.refresh(subj)
    return _serialize_subject(subj, current_user.role)


@router.delete("/{subject_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_subject(
    subject_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_roles("PI", "Researcher")),
):
    subj = db.query(Subject).filter(Subject.id == subject_id).first()
    if not subj:
        raise HTTPException(status_code=404, detail="Animal not found.")
    get_owned_project_or_404(db, subj.project_id, current_user, require_write=True)
    pid, aid, gid = subj.project_id, subj.animal_id, subj.group_id
    subj_snap = serialize_subject(subj)
    w_snaps = [
        {
            "weight_g": w.weight_g,
            "recorded_at": w.recorded_at.isoformat() if w.recorded_at else None,
            "recorded_by_id": w.recorded_by_id,
            "notes": w.notes,
        }
        for w in db.query(BodyWeightRecord).filter(BodyWeightRecord.subject_id == subj.id).all()
    ]
    o_snaps = [
        {
            "observation_type": o.observation_type,
            "severity": o.severity,
            "description": o.description,
            "action_taken": o.action_taken,
            "observed_at": o.observed_at.isoformat() if o.observed_at else None,
            "recorded_by_id": o.recorded_by_id,
        }
        for o in db.query(AnimalObservation).filter(AnimalObservation.subject_id == subj.id).all()
    ]
    record_undo(
        db,
        user=current_user,
        project_id=pid,
        tab="subjects",
        label=f"Deleted animal '{aid}'",
        action_type="subject_deleted",
        snapshot={"subject": subj_snap, "weights": w_snaps, "observations": o_snaps},
    )
    db.delete(subj)
    db.flush()
    _refresh_dose_plan_status(db, pid, gid)
    record_audit(
        db,
        action="SUBJECT_DELETED",
        entity_type="Subject",
        entity_id=subject_id,
        project_id=pid,
        user=current_user,
        details={"animal_id": aid},
    )
    db.commit()


@router.post("/project/{project_id}/import")
async def import_subjects_bulk(
    project_id: int,
    file: UploadFile = File(...),
    db: Session = Depends(get_db),
    current_user: User = Depends(require_roles("PI", "Researcher")),
):
    project = get_owned_project_or_404(db, project_id, current_user, require_write=True)

    filename = (file.filename or "").lower()
    raw = await file.read()
    parsed_rows: list[dict[str, Any]] = []

    try:
        if filename.endswith(".csv"):
            text = raw.decode("utf-8-sig")
            reader = csv.DictReader(io.StringIO(text))
            parsed_rows = [dict(r) for r in reader]
        elif filename.endswith(".xlsx"):
            wb = load_workbook(io.BytesIO(raw), data_only=True)
            ws = wb.active
            rows_iter = ws.iter_rows(values_only=True)
            header_row = next(rows_iter, None)
            if not header_row:
                raise HTTPException(status_code=400, detail="Excel file is empty.")
            headers = [str(h).strip() if h is not None else "" for h in header_row]
            for r in rows_iter:
                if not any(cell is not None and str(cell).strip() != "" for cell in r):
                    continue
                parsed_rows.append({headers[i]: r[i] for i in range(min(len(headers), len(r)))})
        else:
            raise HTTPException(status_code=400, detail="Supported formats: .csv or .xlsx")
    except HTTPException:
        raise
    except Exception as exc:
        raise HTTPException(status_code=400, detail=f"Failed to parse uploaded file: {exc}") from exc

    existing_ids = {s.animal_id for s in db.query(Subject).filter(Subject.project_id == project_id).all()}
    imported = 0
    imported_ids: list[int] = []
    errors = []

    for idx, row in enumerate(parsed_rows, start=2):
        # Normalize keys
        norm = {str(k).strip().lower(): v for k, v in row.items() if k is not None}
        aid = str(norm.get("animal_id") or "").strip()
        if not aid:
            errors.append(f"Row {idx}: Missing animal_id.")
            continue
        if aid in existing_ids:
            errors.append(f"Row {idx}: Duplicate animal_id '{aid}' skipped.")
            continue
        try:
            bw = float(norm.get("baseline_weight_g") or 0)
            if bw <= 0:
                raise ValueError("baseline_weight_g must be > 0")
        except (ValueError, TypeError):
            errors.append(f"Row {idx} ({aid}): Invalid baseline_weight_g '{norm.get('baseline_weight_g')}'.")
            continue

        acc_date = None
        raw_date = norm.get("acclimatization_date")
        if raw_date:
            try:
                if isinstance(raw_date, datetime):
                    acc_date = raw_date.date()
                elif isinstance(raw_date, date):
                    acc_date = raw_date
                else:
                    acc_date = date.fromisoformat(str(raw_date).strip()[:10])
            except ValueError:
                errors.append(f"Row {idx} ({aid}): Invalid acclimatization_date '{raw_date}' (ignored).")

        age_val = None
        if norm.get("age_value") not in (None, ""):
            try:
                age_val = float(norm["age_value"])
            except ValueError:
                pass

        subj = Subject(
            project_id=project_id,
            animal_id=aid,
            species=str(norm.get("species") or project.species_default or "Rat").strip(),
            strain=str(norm.get("strain") or project.strain_default or "Wistar").strip(),
            sex=str(norm.get("sex") or "Male").strip(),
            age_value=age_val,
            age_unit=str(norm.get("age_unit") or "weeks").strip(),
            baseline_weight_g=bw,
            latest_weight_g=bw,
            cage_number=str(norm.get("cage_number") or "").strip() or None,
            acclimatization_date=acc_date,
            health_status=str(norm.get("health_status") or "Healthy").strip(),
            treatment_status="Active",
            remarks=str(norm.get("remarks") or "").strip() or None,
        )
        db.add(subj)
        db.flush()
        db.add(BodyWeightRecord(subject_id=subj.id, weight_g=bw, recorded_by_id=current_user.id, notes="Imported baseline weight"))
        existing_ids.add(aid)
        imported_ids.append(subj.id)
        imported += 1

    if imported_ids:
        record_undo(
            db,
            user=current_user,
            project_id=project_id,
            tab="subjects",
            label=f"Imported {imported} animal(s)",
            action_type="subjects_bulk_imported",
            snapshot={"subject_ids": imported_ids},
        )
    record_audit(
        db,
        action="SUBJECTS_BULK_IMPORTED",
        entity_type="Project",
        entity_id=project_id,
        project_id=project_id,
        user=current_user,
        details={"filename": file.filename, "imported": imported, "warnings_or_errors": len(errors)},
    )
    db.commit()
    return {"imported": imported, "errors": errors}


@router.post("/{subject_id}/weights")
def record_body_weight(
    subject_id: int,
    payload: BodyWeightCreate,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_roles("PI", "Researcher")),
):
    subj = db.query(Subject).filter(Subject.id == subject_id).first()
    if not subj:
        raise HTTPException(status_code=404, detail="Animal not found.")
    get_owned_project_or_404(db, subj.project_id, current_user, require_write=True)
    rec = BodyWeightRecord(
        subject_id=subj.id,
        weight_g=payload.weight_g,
        recorded_by_id=current_user.id,
        notes=payload.notes,
    )
    db.add(rec)
    db.flush()
    old_w = subj.latest_weight_g
    subj.latest_weight_g = payload.weight_g
    _refresh_dose_plan_status(db, subj.project_id, subj.group_id)
    record_undo(
        db,
        user=current_user,
        project_id=subj.project_id,
        tab="weights",
        label=f"Logged weight {payload.weight_g:g} g for '{subj.animal_id}'",
        action_type="weights_batch_recorded",
        snapshot={
            "record_ids": [rec.id],
            "prev_weights": [{"subject_id": subj.id, "prev_latest_weight_g": old_w}],
        },
    )
    record_audit(
        db,
        action="BODY_WEIGHT_RECORDED",
        entity_type="Subject",
        entity_id=subj.id,
        project_id=subj.project_id,
        user=current_user,
        details={"animal_id": subj.animal_id, "previous_g": old_w, "new_g": payload.weight_g},
    )
    db.commit()
    return {"id": rec.id, "subject_id": subj.id, "weight_g": rec.weight_g, "recorded_at": rec.recorded_at.isoformat()}


@router.get("/project/{project_id}/weights")
def list_project_weights(
    project_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    get_owned_project_or_404(db, project_id, current_user)
    is_obs = current_user.role == "Observer"
    subjects = _sort_subjects_by_group_order(
        db.query(Subject)
        .options(joinedload(Subject.group))
        .filter(Subject.project_id == project_id)
        .all(),
        is_observer=is_obs,
    )
    # Single batch query for ALL weight records (eliminates N+1 cross-region DB latency!)
    subj_ids = [s.id for s in subjects]
    records_by_subj: dict[int, list[BodyWeightRecord]] = {sid: [] for sid in subj_ids}
    if subj_ids:
        all_recs = (
            db.query(BodyWeightRecord)
            .filter(BodyWeightRecord.subject_id.in_(subj_ids))
            .order_by(BodyWeightRecord.recorded_at.asc())
            .all()
        )
        for r in all_recs:
            records_by_subj[r.subject_id].append(r)

    out = []
    for s in subjects:
        records = records_by_subj.get(s.id, [])
        grp_label = None
        grp_code = None
        grp_color = "#0f766e"
        if s.group:
            grp_color = s.group.color
            if is_obs:
                grp_label = s.group.blinded_code or "BLINDED"
                grp_code = s.group.blinded_code or "BLINDED"
            else:
                grp_label = s.group.name
                grp_code = s.group.code
        delta_g = round(s.latest_weight_g - s.baseline_weight_g, 2)
        pct_change = round(((s.latest_weight_g - s.baseline_weight_g) / s.baseline_weight_g) * 100.0, 2) if s.baseline_weight_g > 0 else 0.0
        out.append({
            "subject_id": s.id,
            "animal_id": s.animal_id,
            "blinded_code": s.blinded_code,
            "cage_number": s.cage_number,
            "sex": s.sex,
            "group_id": None if is_obs else s.group_id,
            "group_name": grp_label or "Unassigned",
            "group_code": grp_code or "UNAS",
            "group_color": grp_color,
            "baseline_weight_g": round(s.baseline_weight_g, 2),
            "latest_weight_g": round(s.latest_weight_g, 2),
            "delta_g": delta_g,
            "pct_change": pct_change,
            "is_dropped_out": s.is_dropped_out,
            "is_deceased": s.is_deceased,
            "records": [
                {
                    "id": r.id,
                    "weight_g": round(r.weight_g, 2),
                    "recorded_at": r.recorded_at.isoformat(),
                    "date": r.recorded_at.strftime("%Y-%m-%d"),
                    "notes": r.notes,
                }
                for r in records
            ],
        })
    return out


@router.post("/project/{project_id}/weights/batch")
def record_batch_body_weights(
    project_id: int,
    payload: dict[str, Any],
    db: Session = Depends(get_db),
    current_user: User = Depends(require_roles("PI", "Researcher")),
):
    """Save daily or weekly body weights for multiple animals in one atomic transaction."""
    get_owned_project_or_404(db, project_id, current_user, require_write=True)
    entries = payload.get("entries") or []
    notes_default = str(payload.get("notes") or "").strip() or None
    recorded_date_str = str(payload.get("recorded_date") or "").strip()
    recorded_dt = datetime.now(timezone.utc)
    if recorded_date_str:
        try:
            d_obj = date.fromisoformat(recorded_date_str[:10])
            recorded_dt = datetime(d_obj.year, d_obj.month, d_obj.day, 12, 0, 0, tzinfo=timezone.utc)
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=f"Invalid date format: {recorded_date_str}") from exc

    if not entries:
        raise HTTPException(status_code=400, detail="Provide at least one animal body weight entry.")

    # Single batch lookup for all subjects referenced in entries (eliminates N+1 Neon round-trips!)
    entry_sids = []
    for item in entries:
        sid = item.get("subject_id")
        if sid is not None and item.get("weight_g") not in (None, ""):
            entry_sids.append(int(sid))
    subj_map = (
        {
            s.id: s
            for s in db.query(Subject)
            .filter(Subject.id.in_(set(entry_sids)), Subject.project_id == project_id)
            .all()
        }
        if entry_sids
        else {}
    )

    saved = 0
    created_recs: list[BodyWeightRecord] = []
    prev_weights: list[dict[str, Any]] = []
    touched_groups: set[int] = set()
    for item in entries:
        sid = item.get("subject_id")
        raw_wt = item.get("weight_g")
        if sid is None or raw_wt in (None, ""):
            continue
        try:
            wt = float(raw_wt)
            if wt <= 0:
                raise ValueError()
        except (ValueError, TypeError) as exc:
            raise HTTPException(status_code=400, detail=f"Invalid body weight '{raw_wt}' for subject #{sid}.") from exc

        subj = subj_map.get(int(sid))
        if not subj:
            continue
        prev_weights.append({"subject_id": subj.id, "prev_latest_weight_g": subj.latest_weight_g})
        note = str(item.get("notes") or "").strip() or notes_default
        wrec = BodyWeightRecord(
            subject_id=subj.id,
            weight_g=wt,
            recorded_at=recorded_dt,
            recorded_by_id=current_user.id,
            notes=note,
        )
        db.add(wrec)
        created_recs.append(wrec)
        subj.latest_weight_g = wt
        if subj.group_id:
            touched_groups.add(subj.group_id)
        saved += 1

    # Single flush populates all IDs in one round-trip
    if created_recs:
        db.flush()
        created_rec_ids = [r.id for r in created_recs]
    else:
        created_rec_ids = []

    for gid in touched_groups:
        _refresh_dose_plan_status(db, project_id, gid)

    if created_rec_ids:
        record_undo(
            db,
            user=current_user,
            project_id=project_id,
            tab="weights",
            label=f"Saved body weights ({saved} animal{'s' if saved != 1 else ''})",
            action_type="weights_batch_recorded",
            snapshot={"record_ids": created_rec_ids, "prev_weights": prev_weights},
        )
    record_audit(
        db,
        action="BODY_WEIGHTS_BATCH_RECORDED",
        entity_type="Project",
        entity_id=project_id,
        project_id=project_id,
        user=current_user,
        details={"count": saved, "recorded_date": recorded_dt.strftime("%Y-%m-%d"), "notes": notes_default},
    )
    db.commit()
    return {"saved": saved, "recorded_date": recorded_dt.strftime("%Y-%m-%d")}


def _sync_latest_weights(db: Session, project_id: int, subject_ids: set[int]) -> None:
    if not subject_ids:
        return
    touched_groups: set[int] = set()
    for s in db.query(Subject).filter(Subject.id.in_(subject_ids), Subject.project_id == project_id).all():
        latest = (
            db.query(BodyWeightRecord)
            .filter(BodyWeightRecord.subject_id == s.id)
            .order_by(BodyWeightRecord.recorded_at.desc(), BodyWeightRecord.id.desc())
            .first()
        )
        if latest:
            s.latest_weight_g = latest.weight_g
        else:
            s.latest_weight_g = s.baseline_weight_g
        if s.group_id:
            touched_groups.add(s.group_id)
    db.flush()
    for gid in touched_groups:
        _refresh_dose_plan_status(db, project_id, gid)


@router.put("/project/{project_id}/weights/rename-date")
def rename_body_weight_date(
    project_id: int,
    payload: dict[str, Any],
    db: Session = Depends(get_db),
    current_user: User = Depends(require_roles("PI", "Researcher")),
):
    """Move all body weight records from old_date (YYYY-MM-DD) to new_date (YYYY-MM-DD)."""
    get_owned_project_or_404(db, project_id, current_user, require_write=True)
    old_str = str(payload.get("old_date") or "").strip()[:10]
    new_str = str(payload.get("new_date") or "").strip()[:10]
    try:
        old_d = date.fromisoformat(old_str)
        new_d = date.fromisoformat(new_str)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail="Invalid date format. Use YYYY-MM-DD.") from exc
    if old_d == new_d:
        return {"updated": 0, "old_date": old_str, "new_date": new_str}

    subj_ids = [r[0] for r in db.query(Subject.id).filter(Subject.project_id == project_id).all()]
    if not subj_ids:
        return {"updated": 0, "old_date": old_str, "new_date": new_str}

    day_start = datetime(old_d.year, old_d.month, old_d.day, 0, 0, 0, tzinfo=timezone.utc)
    day_end = datetime(old_d.year, old_d.month, old_d.day, 23, 59, 59, 999999, tzinfo=timezone.utc)
    recs = (
        db.query(BodyWeightRecord)
        .filter(
            BodyWeightRecord.subject_id.in_(subj_ids),
            BodyWeightRecord.recorded_at >= day_start,
            BodyWeightRecord.recorded_at <= day_end,
        )
        .all()
    )
    if not recs:
        raise HTTPException(status_code=404, detail=f"No body weight records found on {old_str}.")

    prev_records = [
        {"id": r.id, "recorded_at": r.recorded_at.isoformat(), "weight_g": r.weight_g}
        for r in recs
    ]
    target_dt = datetime(new_d.year, new_d.month, new_d.day, 12, 0, 0, tzinfo=timezone.utc)
    touched_sids: set[int] = set()
    for r in recs:
        r.recorded_at = target_dt
        touched_sids.add(r.subject_id)
    db.flush()
    _sync_latest_weights(db, project_id, touched_sids)

    record_undo(
        db,
        user=current_user,
        project_id=project_id,
        tab="weights",
        label=f"Changed weight date {old_str} → {new_str} ({len(recs)} entries)",
        action_type="weights_records_edited",
        snapshot={"prev_records": prev_records},
    )
    record_audit(
        db,
        action="BODY_WEIGHT_DATE_UPDATED",
        entity_type="Project",
        entity_id=project_id,
        project_id=project_id,
        user=current_user,
        details={"old_date": old_str, "new_date": new_str, "updated_count": len(recs)},
    )
    db.commit()
    return {"updated": len(recs), "old_date": old_str, "new_date": new_str}


@router.put("/weights/{record_id}")
def update_body_weight_record(
    record_id: int,
    payload: dict[str, Any],
    db: Session = Depends(get_db),
    current_user: User = Depends(require_roles("PI", "Researcher")),
):
    """Edit an individual body weight record's date and/or weight (g)."""
    rec = db.query(BodyWeightRecord).filter(BodyWeightRecord.id == record_id).first()
    if not rec:
        raise HTTPException(status_code=404, detail="Body weight record not found.")
    subj = db.query(Subject).filter(Subject.id == rec.subject_id).first()
    if not subj:
        raise HTTPException(status_code=404, detail="Animal not found.")
    get_owned_project_or_404(db, subj.project_id, current_user, require_write=True)

    prev = {"id": rec.id, "recorded_at": rec.recorded_at.isoformat(), "weight_g": rec.weight_g}
    old_date_str = rec.recorded_at.strftime("%Y-%m-%d")

    if payload.get("recorded_date"):
        new_str = str(payload["recorded_date"]).strip()[:10]
        try:
            nd = date.fromisoformat(new_str)
        except ValueError as exc:
            raise HTTPException(status_code=400, detail="Invalid date format. Use YYYY-MM-DD.") from exc
        rec.recorded_at = datetime(nd.year, nd.month, nd.day, 12, 0, 0, tzinfo=timezone.utc)

    if payload.get("weight_g") not in (None, ""):
        try:
            wt = float(payload["weight_g"])
            if wt <= 0:
                raise ValueError()
        except (ValueError, TypeError) as exc:
            raise HTTPException(status_code=400, detail="Weight must be greater than 0 g.") from exc
        rec.weight_g = wt

    if "notes" in payload:
        rec.notes = str(payload["notes"] or "").strip() or None

    db.flush()
    _sync_latest_weights(db, subj.project_id, {subj.id})

    new_date_str = rec.recorded_at.strftime("%Y-%m-%d")
    record_undo(
        db,
        user=current_user,
        project_id=subj.project_id,
        tab="weights",
        label=f"Edited weight for '{subj.animal_id}' ({old_date_str} → {new_date_str})",
        action_type="weights_records_edited",
        snapshot={"prev_records": [prev]},
    )
    record_audit(
        db,
        action="BODY_WEIGHT_RECORD_UPDATED",
        entity_type="BodyWeightRecord",
        entity_id=rec.id,
        project_id=subj.project_id,
        user=current_user,
        details={
            "animal_id": subj.animal_id,
            "previous": prev,
            "new_date": new_date_str,
            "new_weight_g": rec.weight_g,
        },
    )
    db.commit()
    return {
        "id": rec.id,
        "subject_id": subj.id,
        "weight_g": rec.weight_g,
        "date": new_date_str,
    }


@router.delete("/project/{project_id}/weights/date/{target_date}")
def delete_body_weight_date(
    project_id: int,
    target_date: str,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_roles("PI", "Researcher")),
):
    """Delete all body weight records on target_date (YYYY-MM-DD) with 1-minute Undo support."""
    get_owned_project_or_404(db, project_id, current_user, require_write=True)
    d_str = str(target_date or "").strip()[:10]
    try:
        d_obj = date.fromisoformat(d_str)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail="Invalid date format. Use YYYY-MM-DD.") from exc

    subj_ids = [r[0] for r in db.query(Subject.id).filter(Subject.project_id == project_id).all()]
    if not subj_ids:
        raise HTTPException(status_code=404, detail=f"No body weight records found on {d_str}.")

    day_start = datetime(d_obj.year, d_obj.month, d_obj.day, 0, 0, 0, tzinfo=timezone.utc)
    day_end = datetime(d_obj.year, d_obj.month, d_obj.day, 23, 59, 59, 999999, tzinfo=timezone.utc)
    recs = (
        db.query(BodyWeightRecord)
        .filter(
            BodyWeightRecord.subject_id.in_(subj_ids),
            BodyWeightRecord.recorded_at >= day_start,
            BodyWeightRecord.recorded_at <= day_end,
        )
        .all()
    )
    if not recs:
        raise HTTPException(status_code=404, detail=f"No body weight records found on {d_str}.")

    deleted_snap = [
        {
            "subject_id": r.subject_id,
            "weight_g": r.weight_g,
            "recorded_at": r.recorded_at.isoformat(),
            "recorded_by_id": r.recorded_by_id,
            "notes": r.notes,
        }
        for r in recs
    ]
    touched_sids = {r.subject_id for r in recs}
    for r in recs:
        db.delete(r)
    db.flush()
    _sync_latest_weights(db, project_id, touched_sids)

    record_undo(
        db,
        user=current_user,
        project_id=project_id,
        tab="weights",
        label=f"Deleted weight date {d_str} ({len(deleted_snap)} entries)",
        action_type="weights_records_deleted",
        snapshot={"deleted_records": deleted_snap},
    )
    record_audit(
        db,
        action="BODY_WEIGHT_DATE_DELETED",
        entity_type="Project",
        entity_id=project_id,
        project_id=project_id,
        user=current_user,
        details={"date": d_str, "deleted_count": len(deleted_snap)},
    )
    db.commit()
    return {"deleted": len(deleted_snap), "date": d_str}


@router.delete("/weights/{record_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_body_weight_record(
    record_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_roles("PI", "Researcher")),
):
    """Delete a single body weight record with 1-minute Undo support."""
    rec = db.query(BodyWeightRecord).filter(BodyWeightRecord.id == record_id).first()
    if not rec:
        raise HTTPException(status_code=404, detail="Body weight record not found.")
    subj = db.query(Subject).filter(Subject.id == rec.subject_id).first()
    if not subj:
        raise HTTPException(status_code=404, detail="Animal not found.")
    get_owned_project_or_404(db, subj.project_id, current_user, require_write=True)

    d_str = rec.recorded_at.strftime("%Y-%m-%d")
    deleted_snap = [
        {
            "subject_id": rec.subject_id,
            "weight_g": rec.weight_g,
            "recorded_at": rec.recorded_at.isoformat(),
            "recorded_by_id": rec.recorded_by_id,
            "notes": rec.notes,
        }
    ]
    pid, sid, aid, wt = subj.project_id, subj.id, subj.animal_id, rec.weight_g
    db.delete(rec)
    db.flush()
    _sync_latest_weights(db, pid, {sid})

    record_undo(
        db,
        user=current_user,
        project_id=pid,
        tab="weights",
        label=f"Deleted weight {wt:g} g for '{aid}' ({d_str})",
        action_type="weights_records_deleted",
        snapshot={"deleted_records": deleted_snap},
    )
    record_audit(
        db,
        action="BODY_WEIGHT_RECORD_DELETED",
        entity_type="BodyWeightRecord",
        entity_id=record_id,
        project_id=pid,
        user=current_user,
        details={"animal_id": aid, "date": d_str, "weight_g": wt},
    )
    db.commit()


@router.get("/{subject_id}/history")
def get_subject_history(
    subject_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    subj = db.query(Subject).filter(Subject.id == subject_id).first()
    if not subj:
        raise HTTPException(status_code=404, detail="Animal not found.")
    get_owned_project_or_404(db, subj.project_id, current_user)
    weights = (
        db.query(BodyWeightRecord)
        .filter(BodyWeightRecord.subject_id == subject_id)
        .order_by(BodyWeightRecord.recorded_at.asc())
        .all()
    )
    obs = (
        db.query(AnimalObservation)
        .filter(AnimalObservation.subject_id == subject_id)
        .order_by(AnimalObservation.observed_at.desc())
        .all()
    )
    return {
        "weights": [
            {"id": w.id, "weight_g": w.weight_g, "recorded_at": w.recorded_at.isoformat(), "notes": w.notes}
            for w in weights
        ],
        "observations": [
            {
                "id": o.id,
                "observation_type": o.observation_type,
                "severity": o.severity,
                "description": o.description,
                "action_taken": o.action_taken,
                "observed_at": o.observed_at.isoformat(),
            }
            for o in obs
        ],
    }


@router.post("/{subject_id}/observations")
def add_observation(
    subject_id: int,
    payload: ObservationCreate,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_roles("PI", "Researcher", "Observer")),
):
    subj = db.query(Subject).filter(Subject.id == subject_id).first()
    if not subj:
        raise HTTPException(status_code=404, detail="Animal not found.")
    get_owned_project_or_404(db, subj.project_id, current_user, require_write=True)
    obs = AnimalObservation(
        subject_id=subj.id,
        observation_type=payload.observation_type,
        severity=payload.severity,
        description=payload.description,
        action_taken=payload.action_taken,
        recorded_by_id=current_user.id,
    )
    prev_subj = {
        "is_dropped_out": subj.is_dropped_out,
        "dropout_reason": subj.dropout_reason,
        "is_deceased": subj.is_deceased,
        "mortality_date": subj.mortality_date.isoformat() if subj.mortality_date else None,
        "mortality_cause": subj.mortality_cause,
        "health_status": subj.health_status,
        "treatment_status": subj.treatment_status,
    }
    db.add(obs)
    db.flush()
    if payload.observation_type == "dropout":
        subj.is_dropped_out = True
        subj.dropout_reason = payload.description
        subj.treatment_status = "Dropped Out"
    elif payload.observation_type == "mortality":
        subj.is_deceased = True
        subj.mortality_date = datetime.now(timezone.utc).date()
        subj.mortality_cause = payload.description
        subj.treatment_status = "Deceased"
    elif payload.observation_type == "humane_endpoint":
        subj.health_status = "Humane Endpoint Reached"
        subj.treatment_status = "Endpoint Review"

    _refresh_dose_plan_status(db, subj.project_id, subj.group_id)
    record_undo(
        db,
        user=current_user,
        project_id=subj.project_id,
        tab="subjects",
        label=f"Added {payload.observation_type} note for '{subj.animal_id}'",
        action_type="observation_added",
        snapshot={"observation_id": obs.id, "subject_id": subj.id, "prev_subject": prev_subj},
    )
    record_audit(
        db,
        action=f"OBSERVATION_{payload.observation_type.upper()}",
        entity_type="Subject",
        entity_id=subj.id,
        project_id=subj.project_id,
        user=current_user,
        details={"animal_id": subj.animal_id, "severity": payload.severity, "description": payload.description},
    )
    db.commit()
    return {"id": obs.id, "observation_type": obs.observation_type, "observed_at": obs.observed_at.isoformat()}
