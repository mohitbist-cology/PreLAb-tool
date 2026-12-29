from __future__ import annotations

import json
from datetime import datetime, timezone

from fastapi import APIRouter, Depends, HTTPException, Response
from sqlalchemy.orm import Session

from app.audit import record_audit
from app.config import settings
from app.database import get_db
from app.models import (
    AuditLog,
    BehavioralSession,
    DosePlan,
    ExperimentalGroup,
    Project,
    SampleSizeCalculation,
    Subject,
    User,
)
from app.security import accessible_projects_query, get_current_user, get_owned_project_or_404, require_roles
from app.services.reports import build_consolidated_study_pdf, make_csv_bytes

router = APIRouter(prefix="/reports", tags=["Reports, Backups & Exports"])


@router.get("/project/{project_id}/consolidated/pdf")
def consolidated_study_pdf(
    project_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    project = get_owned_project_or_404(db, project_id, current_user)
    groups = db.query(ExperimentalGroup).filter(ExperimentalGroup.project_id == project_id).order_by(ExperimentalGroup.sort_order.asc()).all()
    subjects = db.query(Subject).filter(Subject.project_id == project_id).all()
    calcs = db.query(SampleSizeCalculation).filter(SampleSizeCalculation.project_id == project_id).all()
    dose_plans = db.query(DosePlan).filter(DosePlan.project_id == project_id).all()
    sessions = db.query(BehavioralSession).filter(BehavioralSession.project_id == project_id).all()
    audit_count = db.query(AuditLog).filter(AuditLog.project_id == project_id).count()

    pdf = build_consolidated_study_pdf(
        project={
            "title": project.title,
            "objectives": project.objectives,
            "pi_name": project.pi_name,
            "researcher_name": project.researcher_name,
            "institution": project.institution,
            "iaec_reference": project.iaec_reference,
            "status": project.status,
            "is_demo": project.is_demo,
        },
        groups=[
            {"id": g.id, "code": g.code, "name": g.blinded_code if (current_user.role == "Observer" and g.blinded_code) else g.name, "blinded_code": g.blinded_code, "target_sample_size": g.target_sample_size}
            for g in groups
        ],
        subjects=[{"id": s.id, "group_id": s.group_id} for s in subjects],
        calcs=[{"id": c.id} for c in calcs],
        dose_plans=[{"id": d.id} for d in dose_plans],
        sessions=[{"id": s.id} for s in sessions],
        audit_count=audit_count,
    )
    record_audit(
        db,
        action="CONSOLIDATED_REPORT_EXPORTED",
        entity_type="Project",
        entity_id=project_id,
        project_id=project_id,
        user=current_user,
        details={"format": "pdf"},
    )
    db.commit()
    return Response(
        content=pdf,
        media_type="application/pdf",
        headers={"Content-Disposition": f'attachment; filename="prelab_study_report_{project_id}.pdf"'},
    )


@router.get("/project/{project_id}/subjects/csv")
def export_subjects_csv(
    project_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    get_owned_project_or_404(db, project_id, current_user)
    rows_db = db.query(Subject).filter(Subject.project_id == project_id).order_by(Subject.animal_id.asc()).all()
    is_obs = current_user.role == "Observer"
    headers = [
        "animal_id", "blinded_code", "species", "strain", "sex", "age_value", "age_unit",
        "baseline_weight_g", "latest_weight_g", "cage_number", "group_or_blinded_code",
        "health_status", "treatment_status", "is_dropped_out", "is_deceased", "remarks",
    ]
    rows = [
        [
            s.animal_id,
            s.blinded_code or "",
            s.species,
            s.strain,
            s.sex,
            s.age_value or "",
            s.age_unit,
            s.baseline_weight_g,
            s.latest_weight_g,
            s.cage_number or "",
            (s.group.blinded_code if is_obs else s.group.name) if s.group else "",
            s.health_status,
            s.treatment_status,
            s.is_dropped_out,
            s.is_deceased,
            s.remarks or "",
        ]
        for s in rows_db
    ]
    return Response(
        content=make_csv_bytes(headers, rows),
        media_type="text/csv",
        headers={"Content-Disposition": f'attachment; filename="animals_body_weights_project_{project_id}.csv"'},
    )


@router.get("/project/{project_id}/backup/json")
def export_project_backup_json(
    project_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_roles("PI", "Researcher")),
):
    project = get_owned_project_or_404(db, project_id, current_user)
    backup = {
        "application": settings.APP_NAME,
        "version": settings.APP_VERSION,
        "exported_at": datetime.now(timezone.utc).isoformat(),
        "project": {
            "id": project.id,
            "title": project.title,
            "objectives": project.objectives,
            "pi_name": project.pi_name,
            "researcher_name": project.researcher_name,
            "institution": project.institution,
            "department": project.department,
            "iaec_reference": project.iaec_reference,
            "is_demo": project.is_demo,
            "status": project.status,
        },
        "groups": [
            {"id": g.id, "name": g.name, "code": g.code, "blinded_code": g.blinded_code, "target_sample_size": g.target_sample_size}
            for g in project.groups
        ],
        "subjects": [
            {
                "animal_id": s.animal_id,
                "blinded_code": s.blinded_code,
                "species": s.species,
                "strain": s.strain,
                "sex": s.sex,
                "baseline_weight_g": s.baseline_weight_g,
                "latest_weight_g": s.latest_weight_g,
                "cage_number": s.cage_number,
                "health_status": s.health_status,
                "treatment_status": s.treatment_status,
                "is_dropped_out": s.is_dropped_out,
                "is_deceased": s.is_deceased,
            }
            for s in project.subjects
        ],
        "sample_size_calculations": [
            {"title": c.title, "test_type": c.test_type, "parameters": c.parameters_json, "results": c.results_json, "justification": c.justification_text}
            for c in project.sample_size_calculations
        ],
        "dose_plans": [
            {
                "drug_name": d.drug_name,
                "prescribed_dose": d.prescribed_dose,
                "dose_unit": d.dose_unit,
                "concentration": d.concentration,
                "concentration_unit": d.concentration_unit,
                "route": d.route,
                "frequency_per_day": d.frequency_per_day,
                "duration_days": d.duration_days,
                "max_volume_ml_per_kg": d.max_volume_ml_per_kg,
                "approval_status": d.approval_status,
            }
            for d in project.dose_plans
        ],
        "behavioral_sessions": [
            {
                "session_code": b.session_code,
                "blinded_animal_code": b.blinded_animal_code,
                "blinded_group_code": b.blinded_group_code,
                "duration_sec": b.duration_sec,
                "elapsed_sec": b.elapsed_sec,
                "status": b.status,
                "summary": b.summary_json,
                "events": [
                    {
                        "event_key": e.event_key,
                        "start_time_sec": e.start_time_sec,
                        "end_time_sec": e.end_time_sec,
                        "duration_sec": e.duration_sec,
                        "is_original": e.is_original,
                        "is_deleted": e.is_deleted,
                        "correction_note": e.correction_note,
                    }
                    for e in b.events
                ],
            }
            for b in project.behavioral_sessions
        ],
    }
    record_audit(
        db,
        action="PROJECT_BACKUP_EXPORTED",
        entity_type="Project",
        entity_id=project_id,
        project_id=project_id,
        user=current_user,
    )
    db.commit()
    return Response(
        content=json.dumps(backup, indent=2).encode("utf-8"),
        media_type="application/json",
        headers={"Content-Disposition": f'attachment; filename="prelab_backup_project_{project_id}.json"'},
    )


@router.get("/audit/csv")
def export_audit_csv(
    project_id: int | None = None,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_roles("PI", "Researcher")),
):
    if project_id is not None:
        get_owned_project_or_404(db, project_id, current_user)
        q = db.query(AuditLog).filter(AuditLog.project_id == project_id)
    else:
        owned_ids = [p.id for p in accessible_projects_query(db, current_user).all()]
        q = db.query(AuditLog).filter(
            (AuditLog.user_id == current_user.id)
            | (AuditLog.project_id.in_(owned_ids) if owned_ids else False)
        )
    logs = q.order_by(AuditLog.timestamp.desc()).limit(2000).all()
    headers = ["id", "timestamp", "project_id", "user_name", "user_role", "action", "entity_type", "entity_id", "details_json"]
    rows = [
        [l.id, l.timestamp.isoformat(), l.project_id or "", l.user_name, l.user_role, l.action, l.entity_type, l.entity_id or "", json.dumps(l.details_json or {})]
        for l in logs
    ]
    return Response(
        content=make_csv_bytes(headers, rows),
        media_type="text/csv",
        headers={"Content-Disposition": 'attachment; filename="prelab_audit_trail.csv"'},
    )
