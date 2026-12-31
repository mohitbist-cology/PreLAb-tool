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
from app.routers.subjects import _sort_subjects_by_group_order
from app.security import accessible_projects_query, get_current_user, get_owned_project_or_404, require_roles
from app.services.reports import build_consolidated_study_pdf, build_generic_xlsx, make_csv_bytes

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
    is_obs = current_user.role == "Observer"
    rows_db = _sort_subjects_by_group_order(
        db.query(Subject).filter(Subject.project_id == project_id).all(),
        is_observer=is_obs,
    )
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


XLSX_MIME = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"


@router.get("/project/{project_id}/projects/xlsx")
def export_project_groups_xlsx(
    project_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    project = get_owned_project_or_404(db, project_id, current_user)
    is_obs = current_user.role == "Observer"
    groups = db.query(ExperimentalGroup).filter(ExperimentalGroup.project_id == project_id).order_by(ExperimentalGroup.sort_order.asc()).all()
    subjects = db.query(Subject).filter(Subject.project_id == project_id).all()
    proj_rows = [
        ["Project Title", project.title],
        ["Principal Investigator", project.pi_name],
        ["Researcher", project.researcher_name or ""],
        ["Institution", project.institution or ""],
        ["Department", project.department or ""],
        ["IAEC Reference", project.iaec_reference or ""],
        ["Species / Strain", f"{project.species_default or ''} / {project.strain_default or ''}"],
        ["Start Date", str(project.start_date or "")],
        ["End Date", str(project.end_date or "")],
        ["Status", project.status],
        ["Objectives", project.objectives or ""],
    ]
    grp_rows = [
        [
            g.blinded_code if (is_obs and g.blinded_code) else g.code,
            g.blinded_code if (is_obs and g.blinded_code) else g.name,
            g.blinded_code or "",
            g.target_sample_size,
            sum(1 for s in subjects if s.group_id == g.id),
            "" if is_obs else (g.description or ""),
        ]
        for g in groups
    ]
    data = build_generic_xlsx([
        ("Project_Details", ["Field", "Value"], proj_rows),
        ("Experimental_Groups", ["Code", "Group Name", "Blinded Code", "Target n", "Enrolled n", "Description"], grp_rows),
    ])
    return Response(content=data, media_type=XLSX_MIME, headers={"Content-Disposition": f'attachment; filename="project_{project_id}_groups.xlsx"'})


@router.get("/project/{project_id}/subjects/xlsx")
def export_subjects_xlsx(
    project_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    from app.models import AnimalObservation

    get_owned_project_or_404(db, project_id, current_user)
    is_obs = current_user.role == "Observer"
    rows_db = _sort_subjects_by_group_order(
        db.query(Subject).filter(Subject.project_id == project_id).all(),
        is_observer=is_obs,
    )
    subj_map = {s.id: s for s in rows_db}
    subj_rows = [
        [
            s.animal_id,
            s.blinded_code or "",
            (s.group.blinded_code if is_obs else s.group.name) if s.group else "Unassigned",
            (s.group.blinded_code if is_obs else s.group.code) if s.group else "UNAS",
            s.species,
            s.strain,
            s.sex,
            s.age_value if s.age_value is not None else "",
            s.age_unit,
            s.baseline_weight_g,
            s.latest_weight_g,
            s.cage_number or "",
            str(s.acclimatization_date or ""),
            s.health_status,
            s.treatment_status,
            s.remarks or "",
        ]
        for s in rows_db
    ]
    obs_rows = []
    if rows_db:
        obs_db = (
            db.query(AnimalObservation)
            .filter(AnimalObservation.subject_id.in_(list(subj_map.keys())))
            .order_by(AnimalObservation.observed_at.desc())
            .all()
        )
        for o in obs_db:
            obs_rows.append([
                subj_map[o.subject_id].animal_id,
                o.observed_at.strftime("%Y-%m-%d %H:%M"),
                o.observation_type,
                o.severity,
                o.description,
                o.action_taken or "",
            ])
    data = build_generic_xlsx([
        ("Groups_and_Animals", ["Animal ID", "Blinded Code", "Group", "Group Code", "Species", "Strain", "Sex", "Age", "Age Unit", "Baseline Wt (g)", "Latest Wt (g)", "Cage", "Acclimatization", "Health", "Status", "Remarks"], subj_rows),
        ("Observations", ["Animal ID", "Timestamp (UTC)", "Type", "Severity", "Description", "Action Taken"], obs_rows),
    ])
    return Response(content=data, media_type=XLSX_MIME, headers={"Content-Disposition": f'attachment; filename="groups_animals_project_{project_id}.xlsx"'})


@router.get("/project/{project_id}/weights/xlsx")
def export_weights_xlsx(
    project_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    from app.models import BodyWeightRecord

    get_owned_project_or_404(db, project_id, current_user)
    is_obs = current_user.role == "Observer"
    subjects = _sort_subjects_by_group_order(
        db.query(Subject).filter(Subject.project_id == project_id).all(),
        is_observer=is_obs,
    )
    sids = [s.id for s in subjects]
    recs = (
        db.query(BodyWeightRecord)
        .filter(BodyWeightRecord.subject_id.in_(sids))
        .order_by(BodyWeightRecord.recorded_at.asc())
        .all()
        if sids
        else []
    )
    by_subj: dict[int, dict[str, float]] = {s.id: {} for s in subjects}
    all_dates: set[str] = set()
    long_rows = []
    subj_map = {s.id: s for s in subjects}
    for r in recs:
        d = r.recorded_at.strftime("%Y-%m-%d")
        all_dates.add(d)
        by_subj[r.subject_id][d] = round(r.weight_g, 2)
        s = subj_map[r.subject_id]
        long_rows.append([
            s.animal_id,
            s.blinded_code or "",
            (s.group.blinded_code if is_obs else s.group.code) if s.group else "UNAS",
            d,
            round(r.weight_g, 2),
            r.notes or "",
        ])

    sorted_dates = sorted(all_dates)
    matrix_headers = ["Animal ID", "Blinded Code", "Group", "Baseline (g)", "Latest (g)", "Change (g)", "% Change"] + sorted_dates
    matrix_rows = []
    for s in subjects:
        delta = round(s.latest_weight_g - s.baseline_weight_g, 2)
        pct = round((delta / s.baseline_weight_g) * 100.0, 2) if s.baseline_weight_g > 0 else 0.0
        row = [
            s.animal_id,
            s.blinded_code or "",
            (s.group.blinded_code if is_obs else s.group.code) if s.group else "UNAS",
            round(s.baseline_weight_g, 2),
            round(s.latest_weight_g, 2),
            delta,
            pct,
        ]
        for d in sorted_dates:
            row.append(by_subj[s.id].get(d, ""))
        matrix_rows.append(row)

    data = build_generic_xlsx([
        ("Body_Weights_Matrix", matrix_headers, matrix_rows),
        ("Body_Weights_Log", ["Animal ID", "Blinded Code", "Group", "Date", "Weight (g)", "Notes"], long_rows),
    ])
    return Response(content=data, media_type=XLSX_MIME, headers={"Content-Disposition": f'attachment; filename="body_weights_project_{project_id}.xlsx"'})


@router.get("/project/{project_id}/doses/xlsx")
def export_all_doses_xlsx(
    project_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    from app.services.dosing import calculate_dose_plan_summary

    get_owned_project_or_404(db, project_id, current_user)
    is_obs = current_user.role == "Observer"
    groups_map = {g.id: g for g in db.query(ExperimentalGroup).filter(ExperimentalGroup.project_id == project_id).all()}
    plans = sorted(
        db.query(DosePlan).filter(DosePlan.project_id == project_id).all(),
        key=lambda p: (
            (groups_map[p.group_id].sort_order, groups_map[p.group_id].id) if p.group_id in groups_map else (999999, 999999),
            p.id,
        ),
    )
    all_animals = _sort_subjects_by_group_order(
        db.query(Subject).filter(Subject.project_id == project_id).all(),
        is_observer=is_obs,
    )

    summary_rows = []
    animal_rows = []
    for p in plans:
        grp = groups_map.get(p.group_id)
        g_name = (grp.blinded_code if (is_obs and grp and grp.blinded_code) else (grp.name if grp else f"Group {p.group_id}"))
        grp_animals = [
            {"id": s.id, "animal_id": s.animal_id, "blinded_code": s.blinded_code, "latest_weight_g": s.latest_weight_g, "is_dropped_out": s.is_dropped_out, "is_deceased": s.is_deceased}
            for s in all_animals if s.group_id == p.group_id
        ]
        s = calculate_dose_plan_summary(
            animals=grp_animals,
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
        summary_rows.append([
            g_name, p.drug_name, p.prescribed_dose, p.dose_unit,
            "Dose-only" if s["dose_only_mode"] else p.concentration,
            "" if s["dose_only_mode"] else p.concentration_unit,
            p.frequency_per_day, p.duration_days, p.overage_percent,
            s["totals"]["drug_per_admin_mg"], s["totals"]["drug_per_day_mg"],
            s["totals"]["drug_total_study_mg"], s["totals"]["drug_total_study_with_overage_mg"],
            s["approval_status"],
        ])
        for a in s["animal_doses"]:
            animal_rows.append([
                g_name, p.drug_name, a["animal_id"], a.get("blinded_code") or "",
                a["body_weight_g"], a["body_weight_kg"], a["drug_dose_mg"],
                "" if s["dose_only_mode"] else a["admin_volume_ml"],
                "" if s["dose_only_mode"] else a["max_allowable_volume_ml"],
                "Dose-only" if s["dose_only_mode"] else ("EXCEEDS LIMIT" if a["exceeds_limit"] else "OK"),
            ])

    data = build_generic_xlsx([
        ("Dose_Plans_Summary", ["Group", "Drug/Extract", "Std Dose", "Unit", "Concentration", "Conc Unit", "Freq/day", "Days", "Overage %", "Total/Admin (mg)", "Total/Day (mg)", "Study Total (mg)", "Study + Overage (mg)", "Status"], summary_rows),
        ("Individual_Animal_Doses", ["Group", "Drug/Extract", "Animal ID", "Blinded Code", "BW (g)", "BW (kg)", "Drug (mg)", "Volume (mL)", "Max Allowed (mL)", "Status"], animal_rows),
    ])
    return Response(content=data, media_type=XLSX_MIME, headers={"Content-Disposition": f'attachment; filename="dose_plans_project_{project_id}.xlsx"'})


@router.get("/audit/xlsx")
def export_audit_xlsx(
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
    rows = [
        [l.id, l.timestamp.strftime("%Y-%m-%d %H:%M:%S"), l.project_id or "", l.user_name, l.user_role, l.action, l.entity_type, l.entity_id or "", json.dumps(l.details_json or {})]
        for l in logs
    ]
    data = build_generic_xlsx([
        ("Audit_Trail", ["ID", "Timestamp (UTC)", "Project ID", "User", "Role", "Action", "Entity Type", "Entity ID", "Details"], rows),
    ])
    return Response(content=data, media_type=XLSX_MIME, headers={"Content-Disposition": 'attachment; filename="prelab_audit_trail.xlsx"'})


@router.get("/project/{project_id}/consolidated/xlsx")
def export_consolidated_study_xlsx(
    project_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    from app.models import BodyWeightRecord
    from app.services.dosing import calculate_dose_plan_summary

    project = get_owned_project_or_404(db, project_id, current_user)
    is_obs = current_user.role == "Observer"
    groups = db.query(ExperimentalGroup).filter(ExperimentalGroup.project_id == project_id).order_by(ExperimentalGroup.sort_order.asc(), ExperimentalGroup.id.asc()).all()
    subjects = _sort_subjects_by_group_order(
        db.query(Subject).filter(Subject.project_id == project_id).all(),
        is_observer=is_obs,
    )
    sids = [s.id for s in subjects]
    weights = db.query(BodyWeightRecord).filter(BodyWeightRecord.subject_id.in_(sids)).order_by(BodyWeightRecord.recorded_at.asc()).all() if sids else []
    plans = db.query(DosePlan).filter(DosePlan.project_id == project_id).all()
    sessions = db.query(BehavioralSession).filter(BehavioralSession.project_id == project_id).all()
    groups_map = {g.id: g for g in groups}
    subj_map = {s.id: s for s in subjects}

    proj_rows = [
        ["Title", project.title],
        ["PI", project.pi_name],
        ["Researcher", project.researcher_name or ""],
        ["Institution", project.institution or ""],
        ["IAEC Reference", project.iaec_reference or ""],
        ["Status", project.status],
    ]
    grp_rows = [
        [g.blinded_code if (is_obs and g.blinded_code) else g.code, g.blinded_code if (is_obs and g.blinded_code) else g.name, g.target_sample_size, sum(1 for s in subjects if s.group_id == g.id)]
        for g in groups
    ]
    anim_rows = [
        [s.animal_id, s.blinded_code or "", (s.group.blinded_code if is_obs else s.group.name) if s.group else "Unassigned", s.sex, s.baseline_weight_g, s.latest_weight_g, s.cage_number or "", s.treatment_status]
        for s in subjects
    ]
    wt_rows = [
        [subj_map[w.subject_id].animal_id, w.recorded_at.strftime("%Y-%m-%d"), round(w.weight_g, 2), w.notes or ""]
        for w in weights
    ]
    dose_rows = []
    for p in plans:
        grp = groups_map.get(p.group_id)
        gn = (grp.blinded_code if (is_obs and grp and grp.blinded_code) else (grp.name if grp else ""))
        ga = [{"id": s.id, "animal_id": s.animal_id, "latest_weight_g": s.latest_weight_g, "is_dropped_out": s.is_dropped_out, "is_deceased": s.is_deceased} for s in subjects if s.group_id == p.group_id]
        sm = calculate_dose_plan_summary(animals=ga, drug_name=p.drug_name, prescribed_dose=p.prescribed_dose, dose_unit=p.dose_unit, concentration=p.concentration, concentration_unit=p.concentration_unit, frequency_per_day=p.frequency_per_day, duration_days=p.duration_days, max_volume_ml_per_kg=p.max_volume_ml_per_kg, overage_percent=p.overage_percent)
        dose_rows.append([gn, p.drug_name, p.prescribed_dose, p.dose_unit, sm["totals"]["drug_per_admin_mg"], sm["totals"]["drug_total_study_mg"], sm["approval_status"]])
    behav_rows = [
        [b.session_code, b.assay.name if b.assay else "", b.blinded_animal_code or (b.subject.animal_id if b.subject else ""), b.blinded_group_code or "", b.elapsed_sec, b.status]
        for b in sessions
    ]

    data = build_generic_xlsx([
        ("Project", ["Field", "Value"], proj_rows),
        ("Groups", ["Code", "Name", "Target n", "Enrolled n"], grp_rows),
        ("Animals", ["Animal ID", "Blinded Code", "Group", "Sex", "Baseline (g)", "Latest (g)", "Cage", "Status"], anim_rows),
        ("Body_Weights", ["Animal ID", "Date", "Weight (g)", "Notes"], wt_rows),
        ("Dose_Plans", ["Group", "Drug/Extract", "Std Dose", "Unit", "Total/Admin (mg)", "Study Total (mg)", "Status"], dose_rows),
        ("Behavioral_Sessions", ["Session Code", "Assay", "Animal", "Group Code", "Elapsed (s)", "Status"], behav_rows),
    ])
    return Response(content=data, media_type=XLSX_MIME, headers={"Content-Disposition": f'attachment; filename="prelab_full_study_{project_id}.xlsx"'})
