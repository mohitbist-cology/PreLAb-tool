from __future__ import annotations

import secrets
from datetime import datetime, timezone
from typing import Any

from fastapi import APIRouter, Depends, HTTPException, Response, status
from sqlalchemy.orm import Session

from app.audit import record_audit
from app.database import get_db
from app.models import (
    BehavioralAssay,
    BehavioralEvent,
    BehavioralEventRevision,
    BehavioralSession,
    Subject,
    User,
)
from app.schemas import BehavioralAssayCreate, BehavioralEventAmendRequest, BehavioralSessionCreate
from app.security import accessible_projects_query, get_current_user, get_owned_project_or_404, require_roles
from app.services.behavior import summarize_session_events
from app.services.reports import build_behavioral_export_xlsx, make_csv_bytes
from app.services.undo import record_undo

router = APIRouter(prefix="/behavior", tags=["Behavioral Arena"])


@router.get("/assays")
def list_assays(
    project_id: int | None = None,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    q = db.query(BehavioralAssay)
    if project_id is not None:
        get_owned_project_or_404(db, project_id, current_user)
        q = q.filter((BehavioralAssay.is_builtin.is_(True)) | (BehavioralAssay.project_id == project_id))
    else:
        owned_ids = [p.id for p in accessible_projects_query(db, current_user).all()]
        q = q.filter(
            (BehavioralAssay.is_builtin.is_(True))
            | (BehavioralAssay.project_id.in_(owned_ids) if owned_ids else False)
        )
    rows = q.order_by(BehavioralAssay.is_builtin.desc(), BehavioralAssay.name.asc()).all()
    return [
        {
            "id": a.id,
            "project_id": a.project_id,
            "name": a.name,
            "code": a.code,
            "description": a.description,
            "default_duration_sec": a.default_duration_sec,
            "parameters": a.parameters_json,
            "is_builtin": a.is_builtin,
        }
        for a in rows
    ]


@router.post("/assays", status_code=status.HTTP_201_CREATED)
def create_custom_assay(
    payload: BehavioralAssayCreate,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_roles("PI", "Researcher")),
):
    if payload.project_id is not None:
        get_owned_project_or_404(db, payload.project_id, current_user, require_write=True)
    assay = BehavioralAssay(
        project_id=payload.project_id,
        name=payload.name.strip(),
        code=payload.code.strip().upper(),
        description=payload.description,
        default_duration_sec=payload.default_duration_sec,
        parameters_json=[p.model_dump() for p in payload.parameters],
        is_builtin=False,
    )
    db.add(assay)
    db.flush()
    record_undo(
        db,
        user=current_user,
        project_id=payload.project_id,
        tab="behavior",
        label=f"Created assay '{assay.name}'",
        action_type="behavioral_assay_created",
        snapshot={"assay_id": assay.id},
    )
    record_audit(
        db,
        action="BEHAVIORAL_ASSAY_CREATED",
        entity_type="BehavioralAssay",
        entity_id=assay.id,
        project_id=payload.project_id,
        user=current_user,
        details={"name": assay.name, "code": assay.code},
    )
    db.commit()
    return {
        "id": assay.id,
        "name": assay.name,
        "code": assay.code,
        "default_duration_sec": assay.default_duration_sec,
        "parameters": assay.parameters_json,
        "is_builtin": assay.is_builtin,
    }


@router.post("/sessions", status_code=status.HTTP_201_CREATED)
def save_session(
    payload: BehavioralSessionCreate,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    get_owned_project_or_404(db, payload.project_id, current_user, require_write=True)
    assay = db.query(BehavioralAssay).filter(BehavioralAssay.id == payload.assay_id).first()
    if not assay:
        raise HTTPException(status_code=404, detail="Behavioral assay not found.")

    subj = None
    b_animal = None
    b_group = None
    if payload.subject_id:
        subj = db.query(Subject).filter(Subject.id == payload.subject_id).first()
        if subj:
            b_animal = subj.blinded_code
            b_group = subj.group.blinded_code if subj.group else None

    code = f"{assay.code}-{datetime.now(timezone.utc).strftime('%Y%m%d%H%M%S')}-{secrets.token_hex(2).upper()}"
    event_dicts = [e.model_dump() for e in payload.events]
    summary = summarize_session_events(event_dicts, payload.elapsed_sec or payload.duration_sec)

    sess = BehavioralSession(
        project_id=payload.project_id,
        assay_id=payload.assay_id,
        subject_id=payload.subject_id,
        session_code=code,
        blinded_animal_code=b_animal,
        blinded_group_code=b_group,
        duration_sec=payload.duration_sec,
        elapsed_sec=payload.elapsed_sec,
        status="completed",
        started_at=payload.started_at or datetime.now(timezone.utc),
        ended_at=payload.ended_at or datetime.now(timezone.utc),
        observer_id=current_user.id,
        notes=payload.notes,
        summary_json=summary,
    )
    db.add(sess)
    db.flush()

    for ev in payload.events:
        dur = ev.duration_sec if ev.event_type == "state" else 0.0
        db.add(
            BehavioralEvent(
                session_id=sess.id,
                event_key=ev.event_key,
                event_label=ev.event_label,
                event_type=ev.event_type,
                start_time_sec=round(ev.start_time_sec, 3),
                end_time_sec=round(ev.end_time_sec, 3),
                duration_sec=round(dur, 3),
                is_original=True,
                is_deleted=False,
                created_by_id=current_user.id,
            )
        )

    record_undo(
        db,
        user=current_user,
        project_id=payload.project_id,
        tab="behavior",
        label=f"Saved session {code}",
        action_type="behavioral_session_saved",
        snapshot={"session_id": sess.id},
    )
    record_audit(
        db,
        action="BEHAVIORAL_SESSION_SAVED",
        entity_type="BehavioralSession",
        entity_id=sess.id,
        project_id=payload.project_id,
        user=current_user,
        details={"session_code": code, "assay": assay.code, "event_count": len(payload.events)},
    )
    db.commit()
    return {"id": sess.id, "session_code": sess.session_code, "summary": summary}


@router.get("/project/{project_id}/sessions")
def list_sessions(
    project_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    get_owned_project_or_404(db, project_id, current_user)
    sessions = (
        db.query(BehavioralSession)
        .filter(BehavioralSession.project_id == project_id)
        .order_by(BehavioralSession.started_at.desc())
        .all()
    )
    out = []
    for s in sessions:
        out.append({
            "id": s.id,
            "session_code": s.session_code,
            "assay_id": s.assay_id,
            "assay_name": s.assay.name if s.assay else "",
            "assay_code": s.assay.code if s.assay else "",
            "subject_id": s.subject_id,
            "animal_id": s.subject.animal_id if s.subject else "Unassigned",
            "blinded_animal_code": s.blinded_animal_code,
            "blinded_group_code": s.blinded_group_code,
            "duration_sec": s.duration_sec,
            "elapsed_sec": s.elapsed_sec,
            "status": s.status,
            "started_at": s.started_at.isoformat(),
            "notes": s.notes,
            "summary": s.summary_json,
            "event_count": len(s.events),
        })
    return out


@router.get("/sessions/{session_id}")
def get_session_detail(
    session_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    s = db.query(BehavioralSession).filter(BehavioralSession.id == session_id).first()
    if not s:
        raise HTTPException(status_code=404, detail="Session not found.")
    get_owned_project_or_404(db, s.project_id, current_user)
    events = (
        db.query(BehavioralEvent)
        .filter(BehavioralEvent.session_id == session_id)
        .order_by(BehavioralEvent.start_time_sec.asc())
        .all()
    )
    return {
        "id": s.id,
        "session_code": s.session_code,
        "assay_name": s.assay.name if s.assay else "",
        "animal_id": s.subject.animal_id if s.subject else "Unassigned",
        "blinded_animal_code": s.blinded_animal_code,
        "blinded_group_code": s.blinded_group_code,
        "duration_sec": s.duration_sec,
        "elapsed_sec": s.elapsed_sec,
        "status": s.status,
        "notes": s.notes,
        "summary": s.summary_json,
        "events": [
            {
                "id": e.id,
                "event_key": e.event_key,
                "event_label": e.event_label,
                "event_type": e.event_type,
                "start_time_sec": e.start_time_sec,
                "end_time_sec": e.end_time_sec,
                "duration_sec": e.duration_sec,
                "is_original": e.is_original,
                "is_deleted": e.is_deleted,
                "correction_note": e.correction_note,
                "revision_count": len(e.revisions),
            }
            for e in events
        ],
    }


@router.patch("/events/{event_id}/amend")
def amend_event(
    event_id: int,
    payload: BehavioralEventAmendRequest,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_roles("PI", "Researcher")),
):
    """Preserve original raw event log in behavioral_event_revisions when making any correction."""
    ev = db.query(BehavioralEvent).filter(BehavioralEvent.id == event_id).first()
    if not ev:
        raise HTTPException(status_code=404, detail="Event not found.")
    sess = ev.session
    get_owned_project_or_404(db, sess.project_id, current_user, require_write=True)

    prev_state = {
        "start_time_sec": ev.start_time_sec,
        "end_time_sec": ev.end_time_sec,
        "duration_sec": ev.duration_sec,
        "is_deleted": ev.is_deleted,
    }
    prev_full = {
        **prev_state,
        "is_original": ev.is_original,
        "correction_note": ev.correction_note,
    }
    prev_session_status = sess.status
    if payload.start_time_sec is not None:
        ev.start_time_sec = round(payload.start_time_sec, 3)
    if payload.end_time_sec is not None:
        ev.end_time_sec = round(payload.end_time_sec, 3)
    if ev.event_type == "state":
        if ev.end_time_sec < ev.start_time_sec:
            raise HTTPException(status_code=400, detail="Event end time cannot precede start time.")
        ev.duration_sec = round(ev.end_time_sec - ev.start_time_sec, 3)
    if payload.is_deleted is not None:
        ev.is_deleted = payload.is_deleted
    ev.is_original = False
    ev.correction_note = payload.reason

    new_state = {
        "start_time_sec": ev.start_time_sec,
        "end_time_sec": ev.end_time_sec,
        "duration_sec": ev.duration_sec,
        "is_deleted": ev.is_deleted,
    }
    rev = BehavioralEventRevision(
        event_id=ev.id,
        previous_payload_json=prev_state,
        new_payload_json=new_state,
        reason=payload.reason,
        revised_by_id=current_user.id,
    )
    db.add(rev)
    db.flush()
    sess.status = "amended"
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
    record_undo(
        db,
        user=current_user,
        project_id=sess.project_id,
        tab="behavior",
        label=f"Amended event in {sess.session_code}",
        action_type="behavioral_event_amended",
        snapshot={
            "event_id": ev.id,
            "prev": prev_full,
            "prev_session_status": prev_session_status,
            "revision_id": rev.id,
        },
    )
    record_audit(
        db,
        action="BEHAVIORAL_EVENT_AMENDED",
        entity_type="BehavioralEvent",
        entity_id=ev.id,
        project_id=sess.project_id,
        user=current_user,
        details={"session_code": sess.session_code, "reason": payload.reason, "previous": prev_state, "new": new_state},
    )
    db.commit()
    return {"event_id": ev.id, "summary": sess.summary_json}


def _build_export_rows(db: Session, project_id: int) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    sessions = (
        db.query(BehavioralSession)
        .filter(BehavioralSession.project_id == project_id)
        .order_by(BehavioralSession.started_at.asc())
        .all()
    )
    long_rows: list[dict[str, Any]] = []
    wide_rows: list[dict[str, Any]] = []
    all_metric_keys: set[str] = set()
    session_metric_maps: list[tuple[BehavioralSession, dict[str, Any]]] = []

    for s in sessions:
        assay_name = s.assay.name if s.assay else ""
        animal_id = s.subject.animal_id if s.subject else ""
        for e in sorted(s.events, key=lambda x: x.start_time_sec):
            long_rows.append({
                "session_code": s.session_code,
                "assay_name": assay_name,
                "animal_id": animal_id,
                "blinded_animal_code": s.blinded_animal_code or "",
                "blinded_group_code": s.blinded_group_code or "",
                "event_key": e.event_key,
                "event_label": e.event_label,
                "event_type": e.event_type,
                "start_time_sec": e.start_time_sec,
                "end_time_sec": e.end_time_sec,
                "duration_sec": e.duration_sec,
                "total_observation_sec": s.elapsed_sec,
                "is_original": e.is_original,
                "is_deleted": e.is_deleted,
                "correction_note": e.correction_note or "",
            })
        m_map: dict[str, Any] = {}
        for m in (s.summary_json or {}).get("metrics", []):
            k = m["event_key"]
            all_metric_keys.add(k)
            m_map[f"{k}_freq"] = m["frequency"]
            m_map[f"{k}_dur_sec"] = m["total_duration_sec"]
        session_metric_maps.append((s, m_map))

    sorted_keys = sorted(all_metric_keys)
    for s, m_map in session_metric_maps:
        row: dict[str, Any] = {
            "session_code": s.session_code,
            "assay_name": s.assay.name if s.assay else "",
            "animal_id": s.subject.animal_id if s.subject else "",
            "blinded_animal_code": s.blinded_animal_code or "",
            "blinded_group_code": s.blinded_group_code or "",
            "total_observation_sec": s.elapsed_sec,
            "status": s.status,
        }
        for k in sorted_keys:
            row[f"{k}_dur_sec"] = m_map.get(f"{k}_dur_sec", 0.0)
            row[f"{k}_freq"] = m_map.get(f"{k}_freq", 0)
        wide_rows.append(row)

    return long_rows, wide_rows


@router.get("/project/{project_id}/export/xlsx")
def export_behavior_xlsx(
    project_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    get_owned_project_or_404(db, project_id, current_user)
    long_rows, wide_rows = _build_export_rows(db, project_id)
    xlsx = build_behavioral_export_xlsx(long_rows, wide_rows)
    return Response(
        content=xlsx,
        media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        headers={"Content-Disposition": f'attachment; filename="behavioral_data_project_{project_id}.xlsx"'},
    )


@router.get("/project/{project_id}/export/csv")
def export_behavior_csv(
    project_id: int,
    format: str = "long",
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    get_owned_project_or_404(db, project_id, current_user)
    long_rows, wide_rows = _build_export_rows(db, project_id)
    rows_dicts = wide_rows if format == "wide" else long_rows
    if not rows_dicts:
        headers = ["message"]
        rows = [["No behavioral sessions recorded yet."]]
    else:
        headers = list(rows_dicts[0].keys())
        rows = [[r.get(h, "") for h in headers] for r in rows_dicts]
    return Response(
        content=make_csv_bytes(headers, rows),
        media_type="text/csv",
        headers={"Content-Disposition": f'attachment; filename="behavioral_{format}_project_{project_id}.csv"'},
    )
