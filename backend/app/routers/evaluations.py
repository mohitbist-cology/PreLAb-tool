from __future__ import annotations

import statistics
from datetime import date
from typing import Any

from fastapi import APIRouter, Depends, HTTPException, Response, status
from sqlalchemy.orm import Session, joinedload

from app.audit import record_audit
from app.database import get_db
from app.models import EvaluationRecord, ExperimentalGroup, Project, Subject, User
from app.routers.subjects import _sort_subjects_by_group_order
from app.security import get_current_user, get_owned_project_or_404, require_roles
from app.services.evaluation_catalog import (
    DISEASE_CATALOG,
    compute_trapezoidal_auc,
    detect_diseases_from_title,
)
from app.services.reports import build_generic_xlsx
from app.services.undo import record_undo, serialize_eval_record

router = APIRouter(prefix="/evaluations", tags=["Evaluation Parameters"])
EXCEL_MIME = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"


@router.get("/catalog")
def get_disease_catalog():
    """Return full library of preclinical disease models and suggested evaluation parameters."""
    return DISEASE_CATALOG


@router.get("/suggest")
def suggest_parameters_for_title(title: str = ""):
    """Detect matching preclinical disease model(s) from a project title and return clickable parameter suggestions."""
    matches = detect_diseases_from_title(title)
    if not matches:
        return {"detected": False, "models": [], "suggested_parameters": []}

    seen_keys: set[str] = set()
    merged_params: list[dict[str, Any]] = []
    for m in matches:
        for param in m["parameters"]:
            if param["key"] not in seen_keys:
                seen_keys.add(param["key"])
                merged_params.append({**param, "model_id": m["id"], "model_label": m["short_label"]})

    return {
        "detected": True,
        "primary_model": {
            "id": matches[0]["id"],
            "short_label": matches[0]["short_label"],
            "name": matches[0]["name"],
            "source": matches[0]["source"],
        },
        "models": [
            {
                "id": m["id"],
                "short_label": m["short_label"],
                "name": m["name"],
                "source": m["source"],
            }
            for m in matches
        ],
        "suggested_parameters": merged_params,
    }


@router.get("/project/{project_id}/records")
def list_evaluation_records(
    project_id: int,
    parameter_key: str | None = None,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    project = get_owned_project_or_404(db, project_id, current_user)
    is_obs = current_user.role == "Observer"

    subjects = _sort_subjects_by_group_order(
        db.query(Subject).options(joinedload(Subject.group)).filter(Subject.project_id == project_id).all(),
        is_observer=is_obs,
    )
    groups = (
        db.query(ExperimentalGroup)
        .filter(ExperimentalGroup.project_id == project_id)
        .order_by(ExperimentalGroup.sort_order.asc(), ExperimentalGroup.id.asc())
        .all()
    )

    q = db.query(EvaluationRecord).filter(EvaluationRecord.project_id == project_id)
    if parameter_key:
        q = q.filter(EvaluationRecord.parameter_key == parameter_key)
    records = q.order_by(EvaluationRecord.recorded_date.asc(), EvaluationRecord.id.asc()).all()

    subj_map = {s.id: s for s in subjects}

    def _grp_label(s: Subject | None) -> tuple[str, str, str]:
        if not s or not s.group:
            return ("UNAS", "Unassigned", "#64748b")
        if is_obs:
            code = s.group.blinded_code or "BLINDED"
            return (code, code, s.group.color)
        return (s.group.code, s.group.name, s.group.color)

    out_records = []
    for r in records:
        s = subj_map.get(r.subject_id)
        g_code, g_name, g_color = _grp_label(s)
        out_records.append({
            "id": r.id,
            "subject_id": r.subject_id,
            "animal_id": s.animal_id if s else f"#{r.subject_id}",
            "blinded_code": s.blinded_code if s else None,
            "group_code": g_code,
            "group_name": g_name,
            "group_color": g_color,
            "parameter_key": r.parameter_key,
            "parameter_label": r.parameter_label,
            "unit": r.unit,
            "recorded_date": r.recorded_date.isoformat(),
            "day_label": r.day_label,
            "value_numeric": r.value_numeric,
            "value_text": r.value_text,
            "timepoint_values": r.timepoint_values_json,
            "computed_auc": r.computed_auc,
            "notes": r.notes,
            "created_at": r.created_at.isoformat() if r.created_at else None,
        })

    out_subjects = []
    for s in subjects:
        g_code, g_name, g_color = _grp_label(s)
        out_subjects.append({
            "id": s.id,
            "animal_id": s.animal_id,
            "blinded_code": s.blinded_code,
            "sex": s.sex,
            "latest_weight_g": round(s.latest_weight_g, 2),
            "group_code": g_code,
            "group_name": g_name,
            "group_color": g_color,
            "is_dropped_out": s.is_dropped_out,
            "is_deceased": s.is_deceased,
        })

    out_groups = [
        {
            "id": g.id,
            "code": (g.blinded_code or "BLINDED") if is_obs else g.code,
            "name": (g.blinded_code or "BLINDED") if is_obs else g.name,
            "color": g.color,
        }
        for g in groups
    ]

    return {
        "project_id": project.id,
        "detected_disease": project.detected_disease,
        "parameters": project.evaluation_parameters_json or [],
        "groups": out_groups,
        "subjects": out_subjects,
        "records": out_records,
    }


FBG_KEYS = {"fbg", "fasting_blood_glucose", "fasting_glucose", "blood_glucose_fasting"}
INSULIN_KEYS = {"serum_insulin", "fasting_insulin", "fi", "insulin"}


def _is_fbg_param(key: str, label: str = "") -> bool:
    k = (key or "").lower().strip()
    l = (label or "").lower()
    return k in FBG_KEYS or "fasting blood glucose" in l or "fasting glucose" in l or l == "fbg"


def _is_insulin_param(key: str, label: str = "") -> bool:
    k = (key or "").lower().strip()
    l = (label or "").lower()
    return k in INSULIN_KEYS or "fasting insulin" in l or "serum insulin" in l or "(fi)" in l


def _to_mg_dl(val: float, unit: str) -> float:
    return val * 18.0182 if "mmol" in (unit or "").lower() else val


def _auto_compute_homa_ir(
    db: Session,
    project: Project,
    user: User,
    subject_ids: list[int] | None = None,
    target_date: date | None = None,
    day_label: str | None = None,
) -> int:
    """Auto-calculate HOMA-IR = (FBG [mg/dL] × Fasting Insulin [µIU/mL]) / 405 from saved records."""
    all_recs = (
        db.query(EvaluationRecord)
        .filter(EvaluationRecord.project_id == project.id)
        .order_by(EvaluationRecord.recorded_date.asc(), EvaluationRecord.id.asc())
        .all()
    )
    fbg_by_subj_date: dict[tuple[int, date], EvaluationRecord] = {}
    ins_by_subj_date: dict[tuple[int, date], EvaluationRecord] = {}
    latest_fbg: dict[int, EvaluationRecord] = {}
    latest_ins: dict[int, EvaluationRecord] = {}

    for r in all_recs:
        if r.value_numeric is None:
            continue
        if _is_fbg_param(r.parameter_key, r.parameter_label):
            fbg_by_subj_date[(r.subject_id, r.recorded_date)] = r
            latest_fbg[r.subject_id] = r
        elif _is_insulin_param(r.parameter_key, r.parameter_label):
            ins_by_subj_date[(r.subject_id, r.recorded_date)] = r
            latest_ins[r.subject_id] = r

    if subject_ids is None:
        candidate_sids = sorted(set(latest_fbg.keys()) & set(latest_ins.keys()))
    else:
        candidate_sids = sorted(set(subject_ids))

    computed = 0
    for sid in candidate_sids:
        if target_date is not None:
            fbg_rec = fbg_by_subj_date.get((sid, target_date)) or latest_fbg.get(sid)
            ins_rec = ins_by_subj_date.get((sid, target_date)) or latest_ins.get(sid)
            rec_dt = target_date
        else:
            fbg_rec = latest_fbg.get(sid)
            ins_rec = latest_ins.get(sid)
            rec_dt = max(fbg_rec.recorded_date, ins_rec.recorded_date) if (fbg_rec and ins_rec) else date.today()

        if not fbg_rec or not ins_rec or fbg_rec.value_numeric is None or ins_rec.value_numeric is None:
            continue
        # Guard: skip if insulin unit is explicitly ng/mL (conversion requires kit-specific factor)
        ins_unit = (ins_rec.unit or "").lower()
        if "ng/ml" in ins_unit:
            continue

        fbg_mgdl = _to_mg_dl(float(fbg_rec.value_numeric), fbg_rec.unit)
        ins_val = float(ins_rec.value_numeric)
        if fbg_mgdl < 0 or ins_val < 0:
            continue
        homa = round((fbg_mgdl * ins_val) / 405.0, 4)

        note_txt = (
            f"Auto-calculated: ({fbg_mgdl:.2f} mg/dL × {ins_val:.2f} {ins_rec.unit or 'µIU/mL'}) ÷ 405"
        )
        eff_day = day_label or fbg_rec.day_label or ins_rec.day_label

        existing = (
            db.query(EvaluationRecord)
            .filter(
                EvaluationRecord.project_id == project.id,
                EvaluationRecord.subject_id == sid,
                EvaluationRecord.parameter_key == "homa_ir",
                EvaluationRecord.recorded_date == rec_dt,
            )
            .first()
        )
        if existing:
            existing.value_numeric = homa
            existing.notes = note_txt
            if eff_day:
                existing.day_label = eff_day
        else:
            db.add(
                EvaluationRecord(
                    project_id=project.id,
                    subject_id=sid,
                    parameter_key="homa_ir",
                    parameter_label="HOMA-IR (Auto: FBG×FI÷405)",
                    unit="index",
                    recorded_date=rec_dt,
                    day_label=eff_day,
                    value_numeric=homa,
                    notes=note_txt,
                    recorded_by_id=user.id,
                )
            )
        computed += 1

    # Ensure homa_ir appears in project parameter tabs automatically when computed
    if computed > 0:
        params = list(project.evaluation_parameters_json or [])
        if not any(p.get("key") == "homa_ir" for p in params):
            params.append({
                "key": "homa_ir",
                "label": "HOMA-IR (Auto: FBG×FI÷405)",
                "unit": "index",
                "category": "Glycemic",
                "input_type": "numeric",
                "timepoints": [],
            })
            project.evaluation_parameters_json = params
    return computed


@router.post("/project/{project_id}/records/batch", status_code=status.HTTP_201_CREATED)
def batch_save_evaluation_records(
    project_id: int,
    payload: dict[str, Any],
    db: Session = Depends(get_db),
    current_user: User = Depends(require_roles("PI", "Researcher", "Observer")),
):
    project = get_owned_project_or_404(db, project_id, current_user, require_write=True)
    param_key = str(payload.get("parameter_key") or "").strip()
    param_label = str(payload.get("parameter_label") or param_key).strip()
    unit = str(payload.get("unit") or "").strip()
    day_label = str(payload.get("day_label") or "").strip() or None
    notes_default = str(payload.get("notes") or "").strip() or None
    raw_date = str(payload.get("recorded_date") or "").strip()
    entries = payload.get("entries") or []

    if not param_key:
        raise HTTPException(status_code=400, detail="parameter_key is required.")
    if not entries:
        raise HTTPException(status_code=400, detail="Provide at least one reading to save.")

    try:
        rec_date = date.fromisoformat(raw_date[:10]) if raw_date else date.today()
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=f"Invalid date format: {raw_date}") from exc

    valid_subj_ids = {
        s.id for s in db.query(Subject.id).filter(Subject.project_id == project_id).all()
    }

    saved = 0
    created_recs: list[EvaluationRecord] = []
    saved_sids: list[int] = []
    for item in entries:
        sid = item.get("subject_id")
        if sid is None or int(sid) not in valid_subj_ids:
            continue
        val_num_raw = item.get("value_numeric")
        val_txt_raw = item.get("value_text")
        tp_raw = item.get("timepoint_values")

        val_num: float | None = None
        if val_num_raw not in (None, ""):
            try:
                val_num = float(val_num_raw)
            except (ValueError, TypeError) as exc:
                raise HTTPException(status_code=400, detail=f"Invalid numeric value '{val_num_raw}'.") from exc

        val_txt = str(val_txt_raw).strip() if val_txt_raw not in (None, "") else None
        tp_clean: dict[str, float] | None = None
        auc_val: float | None = None
        if isinstance(tp_raw, dict):
            tp_clean = {}
            for k, v in tp_raw.items():
                if v not in (None, ""):
                    try:
                        tp_clean[str(k)] = float(v)
                    except (ValueError, TypeError):
                        continue
            if tp_clean:
                auc_val = compute_trapezoidal_auc(tp_clean)
                if val_num is None and auc_val is not None:
                    val_num = auc_val
            else:
                tp_clean = None

        if val_num is None and val_txt is None and tp_clean is None:
            continue

        er = EvaluationRecord(
            project_id=project_id,
            subject_id=int(sid),
            parameter_key=param_key,
            parameter_label=param_label,
            unit=unit,
            recorded_date=rec_date,
            day_label=day_label,
            value_numeric=val_num,
            value_text=val_txt,
            timepoint_values_json=tp_clean,
            computed_auc=auc_val,
            notes=str(item.get("notes") or "").strip() or notes_default,
            recorded_by_id=current_user.id,
        )
        db.add(er)
        created_recs.append(er)
        saved += 1
        saved_sids.append(int(sid))

    if saved == 0:
        raise HTTPException(status_code=400, detail="No valid non-empty readings were provided.")

    db.flush()
    created_ids = [r.id for r in created_recs]

    is_glycemic_homa_trigger = _is_fbg_param(param_key, param_label) or _is_insulin_param(param_key, param_label)
    prev_homa_rows: list[dict[str, Any]] = []
    prev_params: list[dict[str, Any]] | None = None
    auto_homa_count = 0
    new_homa_ids: list[int] = []

    if is_glycemic_homa_trigger:
        prev_homa_rows = [
            {"id": h.id, "value_numeric": h.value_numeric, "notes": h.notes, "day_label": h.day_label}
            for h in db.query(EvaluationRecord).filter(
                EvaluationRecord.project_id == project_id,
                EvaluationRecord.parameter_key == "homa_ir",
            ).all()
        ]
        prev_homa_ids = {h["id"] for h in prev_homa_rows}
        prev_params = list(project.evaluation_parameters_json or [])

        auto_homa_count = _auto_compute_homa_ir(
            db,
            project,
            current_user,
            subject_ids=saved_sids,
            target_date=rec_date,
            day_label=day_label,
        )
        if auto_homa_count > 0:
            db.flush()
            new_homa_ids = [
                h[0]
                for h in db.query(EvaluationRecord.id).filter(
                    EvaluationRecord.project_id == project_id,
                    EvaluationRecord.parameter_key == "homa_ir",
                ).all()
                if h[0] not in prev_homa_ids
            ]

    all_created = created_ids + new_homa_ids
    record_undo(
        db,
        user=current_user,
        project_id=project_id,
        tab="evaluations",
        label=f"Saved {saved} {param_label} reading(s)",
        action_type="eval_records_saved",
        snapshot={
            "record_ids": all_created,
            "updated_homa": prev_homa_rows if auto_homa_count > 0 else [],
            "prev_project_params": prev_params if auto_homa_count > 0 else None,
        },
    )
    record_audit(
        db,
        action="EVALUATION_RECORDS_SAVED",
        entity_type="EvaluationRecord",
        project_id=project_id,
        user=current_user,
        details={
            "parameter": param_label,
            "count": saved,
            "date": rec_date.isoformat(),
            "day_label": day_label,
            "auto_homa_ir_computed": auto_homa_count,
        },
    )
    db.commit()
    return {"saved": saved, "recorded_date": rec_date.isoformat(), "auto_homa_ir": auto_homa_count}


@router.post("/project/{project_id}/calculate-homa-ir")
def recalculate_homa_ir(
    project_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_roles("PI", "Researcher", "Observer")),
):
    """Manually trigger HOMA-IR = (FBG [mg/dL] × Fasting Insulin [µIU/mL]) / 405 from all saved FBG & FI data."""
    project = get_owned_project_or_404(db, project_id, current_user, require_write=True)
    prev_homa_rows = [
        {"id": h.id, "value_numeric": h.value_numeric, "notes": h.notes, "day_label": h.day_label}
        for h in db.query(EvaluationRecord).filter(
            EvaluationRecord.project_id == project_id,
            EvaluationRecord.parameter_key == "homa_ir",
        ).all()
    ]
    prev_homa_ids = {h["id"] for h in prev_homa_rows}
    prev_params = list(project.evaluation_parameters_json or [])
    count = _auto_compute_homa_ir(db, project, current_user)
    if count == 0:
        raise HTTPException(
            status_code=400,
            detail="No matched FBG (mg/dL or mmol/L) and Fasting/Serum Insulin (µIU/mL) readings found for the same animal(s) yet.",
        )
    db.flush()
    new_homa_ids = [
        h[0]
        for h in db.query(EvaluationRecord.id).filter(
            EvaluationRecord.project_id == project_id,
            EvaluationRecord.parameter_key == "homa_ir",
        ).all()
        if h[0] not in prev_homa_ids
    ]
    record_undo(
        db,
        user=current_user,
        project_id=project_id,
        tab="evaluations",
        label=f"Calculated HOMA-IR ({count} animal(s))",
        action_type="eval_records_saved",
        snapshot={
            "record_ids": new_homa_ids,
            "updated_homa": prev_homa_rows,
            "prev_project_params": prev_params,
        },
    )
    record_audit(
        db,
        action="HOMA_IR_AUTO_CALCULATED",
        entity_type="EvaluationRecord",
        project_id=project_id,
        user=current_user,
        details={"computed_count": count, "formula": "(FBG_mg_dL * FI_uIU_mL) / 405"},
    )
    db.commit()
    return {"computed": count, "formula": "(FBG [mg/dL] × FI [µIU/mL]) ÷ 405"}


@router.delete("/records/{record_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_evaluation_record(
    record_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_roles("PI", "Researcher")),
):
    rec = db.query(EvaluationRecord).filter(EvaluationRecord.id == record_id).first()
    if not rec:
        raise HTTPException(status_code=404, detail="Evaluation record not found.")
    get_owned_project_or_404(db, rec.project_id, current_user, require_write=True)
    pid, label = rec.project_id, rec.parameter_label
    record_undo(
        db,
        user=current_user,
        project_id=pid,
        tab="evaluations",
        label=f"Deleted '{label}' reading",
        action_type="eval_record_deleted",
        snapshot={"record": serialize_eval_record(rec)},
    )
    db.delete(rec)
    record_audit(
        db,
        action="EVALUATION_RECORD_DELETED",
        entity_type="EvaluationRecord",
        entity_id=record_id,
        project_id=pid,
        user=current_user,
        details={"parameter": label},
    )
    db.commit()


@router.get("/project/{project_id}/export/xlsx")
def export_evaluations_xlsx(
    project_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    project = get_owned_project_or_404(db, project_id, current_user)
    is_obs = current_user.role == "Observer"
    subjects = _sort_subjects_by_group_order(
        db.query(Subject).options(joinedload(Subject.group)).filter(Subject.project_id == project_id).all(),
        is_observer=is_obs,
    )
    subj_map = {s.id: s for s in subjects}
    records = (
        db.query(EvaluationRecord)
        .filter(EvaluationRecord.project_id == project_id)
        .order_by(EvaluationRecord.recorded_date.asc(), EvaluationRecord.id.asc())
        .all()
    )

    def _g(s: Subject | None) -> str:
        if not s or not s.group:
            return "Unassigned"
        return (s.group.blinded_code or "BLINDED") if is_obs else s.group.code

    # Group summary stats sheet (Mean ± SD by parameter & group)
    buckets: dict[tuple[str, str, str, str], list[float]] = {}
    all_rows = []
    by_param: dict[str, list[EvaluationRecord]] = {}
    for r in records:
        s = subj_map.get(r.subject_id)
        gcode = _g(s)
        aid = s.animal_id if s else f"#{r.subject_id}"
        bcode = (s.blinded_code or "") if s else ""
        tp_str = (
            ", ".join(f"{k}m:{v}" for k, v in sorted(r.timepoint_values_json.items(), key=lambda x: float(x[0])))
            if r.timepoint_values_json
            else ""
        )
        all_rows.append([
            r.parameter_label, r.recorded_date.isoformat(), r.day_label or "",
            aid, bcode, gcode,
            r.value_numeric if r.value_numeric is not None else "",
            r.value_text or "", r.unit, tp_str,
            r.computed_auc if r.computed_auc is not None else "",
            r.notes or "",
        ])
        by_param.setdefault(r.parameter_label, []).append(r)
        if r.value_numeric is not None:
            buckets.setdefault((r.parameter_label, r.unit, r.day_label or r.recorded_date.isoformat(), gcode), []).append(float(r.value_numeric))

    summary_rows = []
    for (plabel, unit, dlabel, gcode), vals in buckets.items():
        mean = round(statistics.mean(vals), 3)
        sd = round(statistics.stdev(vals), 3) if len(vals) > 1 else 0.0
        summary_rows.append([plabel, unit, dlabel, gcode, len(vals), mean, sd, min(vals), max(vals)])

    sheets: list[tuple[str, list[str], list[list[Any]]]] = [
        ("Summary_Mean_SD", ["Parameter", "Unit", "Timepoint / Date", "Group", "n", "Mean", "SD", "Min", "Max"], summary_rows),
        ("All_Readings_Log", ["Parameter", "Date", "Day Label", "Animal ID", "Blinded Code", "Group", "Value", "Text Value", "Unit", "Timepoints", "OGTT AUC", "Notes"], all_rows),
    ]
    for plabel, plist in list(by_param.items())[:10]:
        p_rows = []
        for r in plist:
            s = subj_map.get(r.subject_id)
            p_rows.append([
                r.recorded_date.isoformat(),
                r.day_label or "",
                s.animal_id if s else f"#{r.subject_id}",
                _g(s),
                r.value_numeric if r.value_numeric is not None else (r.value_text or ""),
                r.unit,
                r.computed_auc if r.computed_auc is not None else "",
                r.notes or "",
            ])
        sheets.append((plabel[:28], ["Date", "Day Label", "Animal ID", "Group", "Value", "Unit", "OGTT AUC", "Notes"], p_rows))

    data = build_generic_xlsx(sheets)
    return Response(
        content=data,
        media_type=EXCEL_MIME,
        headers={"Content-Disposition": f'attachment; filename="evaluation_parameters_project_{project.id}.xlsx"'},
    )
