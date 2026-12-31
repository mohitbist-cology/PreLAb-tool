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


@router.post("/project/{project_id}/records/batch", status_code=status.HTTP_201_CREATED)
def batch_save_evaluation_records(
    project_id: int,
    payload: dict[str, Any],
    db: Session = Depends(get_db),
    current_user: User = Depends(require_roles("PI", "Researcher", "Observer")),
):
    get_owned_project_or_404(db, project_id, current_user)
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

        db.add(
            EvaluationRecord(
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
        )
        saved += 1

    if saved == 0:
        raise HTTPException(status_code=400, detail="No valid non-empty readings were provided.")

    record_audit(
        db,
        action="EVALUATION_RECORDS_SAVED",
        entity_type="EvaluationRecord",
        project_id=project_id,
        user=current_user,
        details={"parameter": param_label, "count": saved, "date": rec_date.isoformat(), "day_label": day_label},
    )
    db.commit()
    return {"saved": saved, "recorded_date": rec_date.isoformat()}


@router.delete("/records/{record_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_evaluation_record(
    record_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_roles("PI", "Researcher")),
):
    rec = db.query(EvaluationRecord).filter(EvaluationRecord.id == record_id).first()
    if not rec:
        raise HTTPException(status_code=404, detail="Evaluation record not found.")
    get_owned_project_or_404(db, rec.project_id, current_user)
    pid, label = rec.project_id, rec.parameter_label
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
