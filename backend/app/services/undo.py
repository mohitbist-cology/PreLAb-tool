from __future__ import annotations

from datetime import date, datetime, timezone
from typing import Any

from sqlalchemy.orm import Session

from app.audit import record_audit
from app.models import (
    AnimalObservation,
    BehavioralAssay,
    BehavioralEvent,
    BehavioralEventRevision,
    BehavioralSession,
    BodyWeightRecord,
    DosePlan,
    EvaluationRecord,
    ExperimentalGroup,
    Project,
    ProjectTask,
    RandomizationRun,
    Subject,
    UndoEntry,
    User,
)
from app.services.behavior import summarize_session_events

MAX_UNDO_PER_USER = 30
UNDO_WINDOW_SECONDS = 60


def _iso(val: Any) -> str | None:
    if val is None:
        return None
    if isinstance(val, (datetime, date)):
        return val.isoformat()
    return str(val)


def _parse_date(val: str | None) -> date | None:
    if not val:
        return None
    return date.fromisoformat(str(val)[:10])


def _parse_dt(val: str | None) -> datetime:
    if not val:
        return datetime.now(timezone.utc)
    try:
        dt = datetime.fromisoformat(str(val).replace("Z", "+00:00"))
        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=timezone.utc)
        return dt
    except ValueError:
        return datetime.now(timezone.utc)


def serialize_group(g: ExperimentalGroup) -> dict[str, Any]:
    return {
        "id": g.id,
        "project_id": g.project_id,
        "name": g.name,
        "code": g.code,
        "blinded_code": g.blinded_code,
        "description": g.description,
        "target_sample_size": g.target_sample_size,
        "color": g.color,
        "sort_order": g.sort_order,
    }


def serialize_subject(s: Subject) -> dict[str, Any]:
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
        "group_id": s.group_id,
        "acclimatization_date": _iso(s.acclimatization_date),
        "health_status": s.health_status,
        "treatment_status": s.treatment_status,
        "is_dropped_out": s.is_dropped_out,
        "dropout_reason": s.dropout_reason,
        "is_deceased": s.is_deceased,
        "mortality_date": _iso(s.mortality_date),
        "mortality_cause": s.mortality_cause,
        "remarks": s.remarks,
    }


def serialize_dose_plan(p: DosePlan) -> dict[str, Any]:
    return {
        "id": p.id,
        "project_id": p.project_id,
        "group_id": p.group_id,
        "drug_name": p.drug_name,
        "prescribed_dose": p.prescribed_dose,
        "dose_unit": p.dose_unit,
        "concentration": p.concentration,
        "concentration_unit": p.concentration_unit,
        "route": p.route,
        "frequency_per_day": p.frequency_per_day,
        "duration_days": p.duration_days,
        "vehicle_type": p.vehicle_type,
        "max_volume_ml_per_kg": p.max_volume_ml_per_kg,
        "overage_percent": p.overage_percent,
        "notes": p.notes,
        "approval_status": p.approval_status,
    }


def serialize_eval_record(r: EvaluationRecord) -> dict[str, Any]:
    return {
        "id": r.id,
        "project_id": r.project_id,
        "subject_id": r.subject_id,
        "parameter_key": r.parameter_key,
        "parameter_label": r.parameter_label,
        "unit": r.unit,
        "recorded_date": _iso(r.recorded_date),
        "day_label": r.day_label,
        "value_numeric": r.value_numeric,
        "value_text": r.value_text,
        "timepoint_values_json": r.timepoint_values_json,
        "computed_auc": r.computed_auc,
        "notes": r.notes,
        "recorded_by_id": r.recorded_by_id,
    }


def record_undo(
    db: Session,
    *,
    user: User,
    project_id: int | None,
    tab: str,
    label: str,
    action_type: str,
    snapshot: dict[str, Any],
) -> UndoEntry:
    """Persist a reversible undo snapshot scoped strictly to the acting user.

    Adds the row in the caller's existing transaction with zero extra flush/SELECT
    round-trips so cross-region PostgreSQL saves stay fast.
    """
    entry = UndoEntry(
        user_id=user.id,
        project_id=project_id,
        tab=tab,
        label=label[:250],
        action_type=action_type,
        snapshot_json=snapshot,
        is_undone=False,
    )
    db.add(entry)
    return entry


def prune_undo_stack(db: Session, user_id: int) -> None:
    """Trim old undo entries beyond MAX_UNDO_PER_USER (called lazily, not on every save)."""
    active_ids = [
        row[0]
        for row in db.query(UndoEntry.id)
        .filter(UndoEntry.user_id == user_id, UndoEntry.is_undone.is_(False))
        .order_by(UndoEntry.id.desc())
        .all()
    ]
    if len(active_ids) > MAX_UNDO_PER_USER:
        stale = active_ids[MAX_UNDO_PER_USER:]
        db.query(UndoEntry).filter(UndoEntry.id.in_(stale)).delete(synchronize_session=False)


def clear_user_undo_stack(db: Session, user_id: int) -> None:
    """Expire all active undo entries for a user (used on fresh login, logout, or reopening web app)."""
    db.query(UndoEntry).filter(
        UndoEntry.user_id == user_id,
        UndoEntry.is_undone.is_(False),
    ).update(
        {UndoEntry.is_undone: True, UndoEntry.undone_at: datetime.now(timezone.utc)},
        synchronize_session=False,
    )


def _restore_dose_plan_statuses(db: Session, project_id: int | None, group_ids: set[int]) -> None:
    if not project_id:
        return
    from app.routers.subjects import _refresh_dose_plan_status

    for gid in group_ids:
        if gid:
            _refresh_dose_plan_status(db, project_id, gid)


def execute_undo(db: Session, entry: UndoEntry, user: User) -> dict[str, Any]:
    """Reverse an UndoEntry atomically and record an ALCOA+ UNDO_ACTION audit event."""
    t = entry.action_type
    snap = entry.snapshot_json or {}
    restored_project_id = entry.project_id

    if t == "task_created":
        row = db.query(ProjectTask).filter(ProjectTask.id == snap["task_id"]).first()
        if row:
            db.delete(row)

    elif t == "task_toggled":
        row = db.query(ProjectTask).filter(ProjectTask.id == snap["task_id"]).first()
        if not row:
            raise ValueError("Task no longer exists.")
        row.status = snap["prev_status"]

    elif t == "project_created":
        proj = db.query(Project).filter(Project.id == snap["project_id"]).first()
        if proj:
            db.delete(proj)
        restored_project_id = None

    elif t == "project_updated":
        proj = db.query(Project).filter(Project.id == snap["project_id"]).first()
        if not proj:
            raise ValueError("Project no longer exists.")
        prev = snap.get("prev", {})
        for k, v in prev.items():
            if k in ("start_date", "end_date"):
                setattr(proj, k, _parse_date(v))
            else:
                setattr(proj, k, v)

    elif t == "project_deleted":
        p_data = snap["project"]
        proj = Project(
            title=p_data["title"],
            objectives=p_data.get("objectives"),
            pi_name=p_data["pi_name"],
            researcher_name=p_data.get("researcher_name"),
            institution=p_data.get("institution"),
            department=p_data.get("department"),
            iaec_reference=p_data.get("iaec_reference"),
            species_default=p_data.get("species_default"),
            strain_default=p_data.get("strain_default"),
            start_date=_parse_date(p_data.get("start_date")),
            end_date=_parse_date(p_data.get("end_date")),
            status=p_data.get("status") or "Active",
            is_demo=bool(p_data.get("is_demo")),
            detected_disease=p_data.get("detected_disease"),
            evaluation_parameters_json=p_data.get("evaluation_parameters_json") or [],
            owner_id=user.id,
        )
        db.add(proj)
        db.flush()
        restored_project_id = proj.id

        grp_id_map: dict[int, int] = {}
        for g in snap.get("groups", []):
            ng = ExperimentalGroup(
                project_id=proj.id,
                name=g["name"],
                code=g["code"],
                blinded_code=g.get("blinded_code"),
                description=g.get("description"),
                target_sample_size=g.get("target_sample_size", 6),
                color=g.get("color", "#0f766e"),
                sort_order=g.get("sort_order", 0),
            )
            db.add(ng)
            db.flush()
            grp_id_map[g["id"]] = ng.id

        subj_id_map: dict[int, int] = {}
        for s in snap.get("subjects", []):
            ns = Subject(
                project_id=proj.id,
                animal_id=s["animal_id"],
                blinded_code=s.get("blinded_code"),
                species=s["species"],
                strain=s["strain"],
                sex=s["sex"],
                age_value=s.get("age_value"),
                age_unit=s.get("age_unit", "weeks"),
                baseline_weight_g=s["baseline_weight_g"],
                latest_weight_g=s["latest_weight_g"],
                cage_number=s.get("cage_number"),
                group_id=grp_id_map.get(s["group_id"]) if s.get("group_id") in grp_id_map else None,
                acclimatization_date=_parse_date(s.get("acclimatization_date")),
                health_status=s.get("health_status", "Healthy"),
                treatment_status=s.get("treatment_status", "Active"),
                is_dropped_out=bool(s.get("is_dropped_out")),
                dropout_reason=s.get("dropout_reason"),
                is_deceased=bool(s.get("is_deceased")),
                mortality_date=_parse_date(s.get("mortality_date")),
                mortality_cause=s.get("mortality_cause"),
                remarks=s.get("remarks"),
            )
            db.add(ns)
            db.flush()
            subj_id_map[s["id"]] = ns.id

        for w in snap.get("weights", []):
            new_sid = subj_id_map.get(w["subject_id"])
            if new_sid:
                db.add(BodyWeightRecord(
                    subject_id=new_sid,
                    weight_g=w["weight_g"],
                    recorded_at=_parse_dt(w.get("recorded_at")),
                    recorded_by_id=w.get("recorded_by_id"),
                    notes=w.get("notes"),
                ))

        for o in snap.get("observations", []):
            new_sid = subj_id_map.get(o["subject_id"])
            if new_sid:
                db.add(AnimalObservation(
                    subject_id=new_sid,
                    observation_type=o["observation_type"],
                    severity=o.get("severity", "Low"),
                    description=o["description"],
                    action_taken=o.get("action_taken"),
                    observed_at=_parse_dt(o.get("observed_at")),
                    recorded_by_id=o.get("recorded_by_id"),
                ))

        for dp in snap.get("dose_plans", []):
            new_gid = grp_id_map.get(dp["group_id"])
            if new_gid:
                db.add(DosePlan(
                    project_id=proj.id,
                    group_id=new_gid,
                    drug_name=dp["drug_name"],
                    prescribed_dose=dp["prescribed_dose"],
                    dose_unit=dp.get("dose_unit", "mg/kg"),
                    concentration=dp.get("concentration", 0.0),
                    concentration_unit=dp.get("concentration_unit", "mg/mL"),
                    route=dp.get("route", "Oral (p.o.)"),
                    frequency_per_day=dp.get("frequency_per_day", 1),
                    duration_days=dp.get("duration_days", 14),
                    vehicle_type=dp.get("vehicle_type", "0.9% Normal Saline"),
                    max_volume_ml_per_kg=dp.get("max_volume_ml_per_kg", 10.0),
                    overage_percent=dp.get("overage_percent", 10.0),
                    notes=dp.get("notes"),
                    approval_status=dp.get("approval_status", "Pending Review"),
                    updated_by_id=user.id,
                ))

        for er in snap.get("evaluations", []):
            new_sid = subj_id_map.get(er["subject_id"])
            if new_sid:
                db.add(EvaluationRecord(
                    project_id=proj.id,
                    subject_id=new_sid,
                    parameter_key=er["parameter_key"],
                    parameter_label=er["parameter_label"],
                    unit=er.get("unit", ""),
                    recorded_date=_parse_date(er.get("recorded_date")) or date.today(),
                    day_label=er.get("day_label"),
                    value_numeric=er.get("value_numeric"),
                    value_text=er.get("value_text"),
                    timepoint_values_json=er.get("timepoint_values_json"),
                    computed_auc=er.get("computed_auc"),
                    notes=er.get("notes"),
                    recorded_by_id=user.id,
                ))

        for tk in snap.get("tasks", []):
            db.add(ProjectTask(
                project_id=proj.id,
                title=tk["title"],
                module=tk.get("module", "General"),
                due_date=_parse_date(tk.get("due_date")),
                status=tk.get("status", "pending"),
            ))

    elif t == "group_added":
        g = db.query(ExperimentalGroup).filter(ExperimentalGroup.id == snap["group_id"]).first()
        if g:
            db.delete(g)

    elif t == "group_updated":
        g = db.query(ExperimentalGroup).filter(ExperimentalGroup.id == snap["group_id"]).first()
        if not g:
            raise ValueError("Experimental group no longer exists.")
        for k, v in (snap.get("prev") or {}).items():
            setattr(g, k, v)

    elif t == "group_deleted":
        gd = snap["group"]
        proj = db.query(Project).filter(Project.id == gd["project_id"]).first()
        if not proj:
            raise ValueError("Parent project no longer exists.")
        ng = ExperimentalGroup(
            project_id=gd["project_id"],
            name=gd["name"],
            code=gd["code"],
            blinded_code=gd.get("blinded_code"),
            description=gd.get("description"),
            target_sample_size=gd.get("target_sample_size", 6),
            color=gd.get("color", "#0f766e"),
            sort_order=gd.get("sort_order", 0),
        )
        db.add(ng)
        db.flush()
        sids = snap.get("subject_ids", [])
        if sids:
            db.query(Subject).filter(Subject.id.in_(sids), Subject.project_id == gd["project_id"]).update(
                {Subject.group_id: ng.id}, synchronize_session=False
            )
        for dp in snap.get("dose_plans", []):
            db.add(DosePlan(
                project_id=gd["project_id"],
                group_id=ng.id,
                drug_name=dp["drug_name"],
                prescribed_dose=dp["prescribed_dose"],
                dose_unit=dp.get("dose_unit", "mg/kg"),
                concentration=dp.get("concentration", 0.0),
                concentration_unit=dp.get("concentration_unit", "mg/mL"),
                route=dp.get("route", "Oral (p.o.)"),
                frequency_per_day=dp.get("frequency_per_day", 1),
                duration_days=dp.get("duration_days", 14),
                vehicle_type=dp.get("vehicle_type", "0.9% Normal Saline"),
                max_volume_ml_per_kg=dp.get("max_volume_ml_per_kg", 10.0),
                overage_percent=dp.get("overage_percent", 10.0),
                notes=dp.get("notes"),
                approval_status=dp.get("approval_status", "Pending Review"),
                updated_by_id=user.id,
            ))

    elif t == "subject_created":
        s = db.query(Subject).filter(Subject.id == snap["subject_id"]).first()
        gid = s.group_id if s else snap.get("group_id")
        if s:
            db.delete(s)
            db.flush()
        if gid:
            _restore_dose_plan_statuses(db, entry.project_id, {gid})

    elif t == "subject_updated":
        s = db.query(Subject).filter(Subject.id == snap["subject_id"]).first()
        if not s:
            raise ValueError("Animal no longer exists.")
        old_gid = s.group_id
        for k, v in (snap.get("prev") or {}).items():
            if k in ("acclimatization_date", "mortality_date"):
                setattr(s, k, _parse_date(v))
            else:
                setattr(s, k, v)
        db.flush()
        _restore_dose_plan_statuses(db, s.project_id, {g for g in (old_gid, s.group_id) if g})

    elif t == "subject_deleted":
        sd = snap["subject"]
        proj = db.query(Project).filter(Project.id == sd["project_id"]).first()
        if not proj:
            raise ValueError("Parent project no longer exists.")
        gid = sd.get("group_id")
        if gid and not db.query(ExperimentalGroup.id).filter(ExperimentalGroup.id == gid).first():
            gid = None
        dup = db.query(Subject).filter(Subject.project_id == sd["project_id"], Subject.animal_id == sd["animal_id"]).first()
        if dup:
            raise ValueError(f"Cannot restore '{sd['animal_id']}' because an animal with that ID already exists.")
        ns = Subject(
            project_id=sd["project_id"],
            animal_id=sd["animal_id"],
            blinded_code=sd.get("blinded_code"),
            species=sd["species"],
            strain=sd["strain"],
            sex=sd["sex"],
            age_value=sd.get("age_value"),
            age_unit=sd.get("age_unit", "weeks"),
            baseline_weight_g=sd["baseline_weight_g"],
            latest_weight_g=sd["latest_weight_g"],
            cage_number=sd.get("cage_number"),
            group_id=gid,
            acclimatization_date=_parse_date(sd.get("acclimatization_date")),
            health_status=sd.get("health_status", "Healthy"),
            treatment_status=sd.get("treatment_status", "Active"),
            is_dropped_out=bool(sd.get("is_dropped_out")),
            dropout_reason=sd.get("dropout_reason"),
            is_deceased=bool(sd.get("is_deceased")),
            mortality_date=_parse_date(sd.get("mortality_date")),
            mortality_cause=sd.get("mortality_cause"),
            remarks=sd.get("remarks"),
        )
        db.add(ns)
        db.flush()
        for w in snap.get("weights", []):
            db.add(BodyWeightRecord(
                subject_id=ns.id,
                weight_g=w["weight_g"],
                recorded_at=_parse_dt(w.get("recorded_at")),
                recorded_by_id=w.get("recorded_by_id"),
                notes=w.get("notes"),
            ))
        for o in snap.get("observations", []):
            db.add(AnimalObservation(
                subject_id=ns.id,
                observation_type=o["observation_type"],
                severity=o.get("severity", "Low"),
                description=o["description"],
                action_taken=o.get("action_taken"),
                observed_at=_parse_dt(o.get("observed_at")),
                recorded_by_id=o.get("recorded_by_id"),
            ))
        if gid:
            _restore_dose_plan_statuses(db, ns.project_id, {gid})

    elif t == "subjects_bulk_imported":
        sids = snap.get("subject_ids", [])
        if sids:
            db.query(Subject).filter(Subject.id.in_(sids)).delete(synchronize_session=False)

    elif t == "observation_added":
        obs = db.query(AnimalObservation).filter(AnimalObservation.id == snap["observation_id"]).first()
        if obs:
            db.delete(obs)
        s = db.query(Subject).filter(Subject.id == snap["subject_id"]).first()
        if s and snap.get("prev_subject"):
            for k, v in snap["prev_subject"].items():
                if k == "mortality_date":
                    setattr(s, k, _parse_date(v))
                else:
                    setattr(s, k, v)
            db.flush()
            if s.group_id:
                _restore_dose_plan_statuses(db, s.project_id, {s.group_id})

    elif t == "weights_batch_recorded":
        rec_ids = snap.get("record_ids", [])
        if rec_ids:
            db.query(BodyWeightRecord).filter(BodyWeightRecord.id.in_(rec_ids)).delete(synchronize_session=False)
        touched_gids: set[int] = set()
        for item in snap.get("prev_weights", []):
            s = db.query(Subject).filter(Subject.id == item["subject_id"]).first()
            if s:
                s.latest_weight_g = item["prev_latest_weight_g"]
                if s.group_id:
                    touched_gids.add(s.group_id)
        db.flush()
        _restore_dose_plan_statuses(db, entry.project_id, touched_gids)

    elif t == "weights_records_edited":
        touched_gids: set[int] = set()
        touched_sids: set[int] = set()
        for item in snap.get("prev_records", []):
            rec = db.query(BodyWeightRecord).filter(BodyWeightRecord.id == item["id"]).first()
            if rec:
                rec.recorded_at = _parse_dt(item["recorded_at"])
                rec.weight_g = item["weight_g"]
                touched_sids.add(rec.subject_id)
        if touched_sids:
            db.flush()
            for s in db.query(Subject).filter(Subject.id.in_(touched_sids)).all():
                latest = (
                    db.query(BodyWeightRecord)
                    .filter(BodyWeightRecord.subject_id == s.id)
                    .order_by(BodyWeightRecord.recorded_at.desc(), BodyWeightRecord.id.desc())
                    .first()
                )
                if latest:
                    s.latest_weight_g = latest.weight_g
                if s.group_id:
                    touched_gids.add(s.group_id)
        db.flush()
        _restore_dose_plan_statuses(db, entry.project_id, touched_gids)

    elif t == "weights_records_deleted":
        touched_gids: set[int] = set()
        touched_sids: set[int] = set()
        for item in snap.get("deleted_records", []):
            subj = db.query(Subject).filter(Subject.id == item["subject_id"]).first()
            if not subj:
                continue
            db.add(BodyWeightRecord(
                subject_id=item["subject_id"],
                weight_g=item["weight_g"],
                recorded_at=_parse_dt(item["recorded_at"]),
                recorded_by_id=item.get("recorded_by_id"),
                notes=item.get("notes"),
            ))
            touched_sids.add(item["subject_id"])
        if touched_sids:
            db.flush()
            for s in db.query(Subject).filter(Subject.id.in_(touched_sids)).all():
                latest = (
                    db.query(BodyWeightRecord)
                    .filter(BodyWeightRecord.subject_id == s.id)
                    .order_by(BodyWeightRecord.recorded_at.desc(), BodyWeightRecord.id.desc())
                    .first()
                )
                s.latest_weight_g = latest.weight_g if latest else s.baseline_weight_g
                if s.group_id:
                    touched_gids.add(s.group_id)
        db.flush()
        _restore_dose_plan_statuses(db, entry.project_id, touched_gids)

    elif t == "dose_plan_created":
        plan = db.query(DosePlan).filter(DosePlan.id == snap["plan_id"]).first()
        if plan:
            db.delete(plan)
        manual_sids = snap.get("manual_subject_ids", [])
        if manual_sids:
            db.query(Subject).filter(Subject.id.in_(manual_sids)).delete(synchronize_session=False)

    elif t == "dose_plan_updated":
        plan = db.query(DosePlan).filter(DosePlan.id == snap["plan_id"]).first()
        if not plan:
            raise ValueError("Dose plan no longer exists.")
        for k, v in (snap.get("prev") or {}).items():
            setattr(plan, k, v)

    elif t == "dose_plan_deleted":
        dp = snap["plan"]
        grp = db.query(ExperimentalGroup).filter(ExperimentalGroup.id == dp["group_id"]).first()
        if not grp:
            raise ValueError("Parent experimental group no longer exists.")
        db.add(DosePlan(
            project_id=dp["project_id"],
            group_id=dp["group_id"],
            drug_name=dp["drug_name"],
            prescribed_dose=dp["prescribed_dose"],
            dose_unit=dp.get("dose_unit", "mg/kg"),
            concentration=dp.get("concentration", 0.0),
            concentration_unit=dp.get("concentration_unit", "mg/mL"),
            route=dp.get("route", "Oral (p.o.)"),
            frequency_per_day=dp.get("frequency_per_day", 1),
            duration_days=dp.get("duration_days", 14),
            vehicle_type=dp.get("vehicle_type", "0.9% Normal Saline"),
            max_volume_ml_per_kg=dp.get("max_volume_ml_per_kg", 10.0),
            overage_percent=dp.get("overage_percent", 10.0),
            notes=dp.get("notes"),
            approval_status=dp.get("approval_status", "Pending Review"),
            updated_by_id=user.id,
        ))

    elif t == "eval_records_saved":
        rids = snap.get("record_ids", [])
        if rids:
            db.query(EvaluationRecord).filter(EvaluationRecord.id.in_(rids)).delete(synchronize_session=False)
        for upd in snap.get("updated_homa", []):
            hr = db.query(EvaluationRecord).filter(EvaluationRecord.id == upd["id"]).first()
            if hr:
                hr.value_numeric = upd.get("value_numeric")
                hr.notes = upd.get("notes")
                hr.day_label = upd.get("day_label")
        if snap.get("prev_project_params") is not None:
            proj = db.query(Project).filter(Project.id == entry.project_id).first()
            if proj:
                proj.evaluation_parameters_json = snap["prev_project_params"]

    elif t == "eval_record_deleted":
        er = snap["record"]
        subj = db.query(Subject).filter(Subject.id == er["subject_id"]).first()
        if not subj:
            raise ValueError("Parent animal no longer exists.")
        db.add(EvaluationRecord(
            project_id=er["project_id"],
            subject_id=er["subject_id"],
            parameter_key=er["parameter_key"],
            parameter_label=er["parameter_label"],
            unit=er.get("unit", ""),
            recorded_date=_parse_date(er.get("recorded_date")) or date.today(),
            day_label=er.get("day_label"),
            value_numeric=er.get("value_numeric"),
            value_text=er.get("value_text"),
            timepoint_values_json=er.get("timepoint_values_json"),
            computed_auc=er.get("computed_auc"),
            notes=er.get("notes"),
            recorded_by_id=user.id,
        ))

    elif t == "randomization_executed":
        run = db.query(RandomizationRun).filter(RandomizationRun.id == snap["run_id"]).first()
        if run:
            db.delete(run)
        for gprev in snap.get("prev_groups", []):
            g = db.query(ExperimentalGroup).filter(ExperimentalGroup.id == gprev["id"]).first()
            if g:
                g.blinded_code = gprev.get("blinded_code")
        for sprev in snap.get("prev_subjects", []):
            s = db.query(Subject).filter(Subject.id == sprev["id"]).first()
            if s:
                s.group_id = sprev.get("group_id")
                s.blinded_code = sprev.get("blinded_code")

    elif t == "behavioral_assay_created":
        a = db.query(BehavioralAssay).filter(BehavioralAssay.id == snap["assay_id"]).first()
        if a and not a.is_builtin:
            db.delete(a)

    elif t == "behavioral_session_saved":
        s = db.query(BehavioralSession).filter(BehavioralSession.id == snap["session_id"]).first()
        if s:
            db.delete(s)

    elif t == "behavioral_event_amended":
        ev = db.query(BehavioralEvent).filter(BehavioralEvent.id == snap["event_id"]).first()
        if not ev:
            raise ValueError("Behavioral event no longer exists.")
        prev = snap["prev"]
        ev.start_time_sec = prev["start_time_sec"]
        ev.end_time_sec = prev["end_time_sec"]
        ev.duration_sec = prev["duration_sec"]
        ev.is_deleted = prev["is_deleted"]
        ev.is_original = prev["is_original"]
        ev.correction_note = prev.get("correction_note")
        if snap.get("revision_id"):
            rev = db.query(BehavioralEventRevision).filter(BehavioralEventRevision.id == snap["revision_id"]).first()
            if rev:
                db.delete(rev)
        sess = ev.session
        if sess:
            sess.status = snap.get("prev_session_status", "completed")
            all_evs = [
                {
                    "event_key": e.event_key,
                    "event_label": e.event_label,
                    "event_type": e.event_type,
                    "start_time_sec": e.start_time_sec,
                    "duration_sec": e.duration_sec,
                    "is_deleted": e.is_deleted,
                }
                for e in sess.events
            ]
            sess.summary_json = summarize_session_events(all_evs, sess.elapsed_sec or sess.duration_sec)

    else:
        raise ValueError(f"Unsupported undo action type: {t}")

    entry.is_undone = True
    entry.undone_at = datetime.now(timezone.utc)

    record_audit(
        db,
        action="UNDO_ACTION",
        entity_type=entry.tab,
        entity_id=entry.id,
        project_id=restored_project_id,
        user=user,
        details={"undone_label": entry.label, "action_type": entry.action_type},
    )
    db.commit()
    return {
        "ok": True,
        "id": entry.id,
        "tab": entry.tab,
        "label": entry.label,
        "project_id": restored_project_id,
        "message": f"Undone: {entry.label}",
    }
