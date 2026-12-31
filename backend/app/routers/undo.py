from __future__ import annotations

from datetime import datetime, timedelta, timezone

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from app.database import get_db
from app.models import UndoEntry, User
from app.security import get_current_user
from app.services.undo import (
    MAX_UNDO_PER_USER,
    UNDO_WINDOW_SECONDS,
    clear_user_undo_stack,
    execute_undo,
    prune_undo_stack,
)

router = APIRouter(prefix="/undo", tags=["Global Undo"])


def _as_utc(dt: datetime) -> datetime:
    if dt.tzinfo is None:
        return dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(timezone.utc)


def _remaining_sec(created_at: datetime) -> int:
    elapsed = (datetime.now(timezone.utc) - _as_utc(created_at)).total_seconds()
    return max(0, int(UNDO_WINDOW_SECONDS - elapsed))


@router.get("/latest")
def get_latest_undo(
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """Return the current user's latest undoable action within the 1-minute window (no snapshot_json)."""
    cutoff = datetime.now(timezone.utc) - timedelta(seconds=UNDO_WINDOW_SECONDS)
    rows = (
        db.query(
            UndoEntry.id,
            UndoEntry.tab,
            UndoEntry.label,
            UndoEntry.project_id,
            UndoEntry.action_type,
            UndoEntry.created_at,
        )
        .filter(
            UndoEntry.user_id == current_user.id,
            UndoEntry.is_undone.is_(False),
            UndoEntry.created_at >= cutoff,
        )
        .order_by(UndoEntry.id.desc())
        .limit(MAX_UNDO_PER_USER + 1)
        .all()
    )
    if not rows:
        return {"available": False, "stack_count": 0, "window_seconds": UNDO_WINDOW_SECONDS, "entry": None}
    latest = rows[0]
    remaining = _remaining_sec(latest.created_at)
    if remaining <= 0:
        return {"available": False, "stack_count": 0, "window_seconds": UNDO_WINDOW_SECONDS, "entry": None}
    count = min(len(rows), MAX_UNDO_PER_USER)
    if len(rows) > MAX_UNDO_PER_USER:
        prune_undo_stack(db, current_user.id)
        db.commit()
    return {
        "available": True,
        "stack_count": count,
        "window_seconds": UNDO_WINDOW_SECONDS,
        "entry": {
            "id": latest.id,
            "tab": latest.tab,
            "label": latest.label,
            "project_id": latest.project_id,
            "action_type": latest.action_type,
            "created_at": _as_utc(latest.created_at).isoformat(),
            "expires_in_sec": remaining,
        },
    }


@router.get("/history")
def list_undo_history(
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    cutoff = datetime.now(timezone.utc) - timedelta(seconds=UNDO_WINDOW_SECONDS)
    rows = (
        db.query(
            UndoEntry.id,
            UndoEntry.tab,
            UndoEntry.label,
            UndoEntry.project_id,
            UndoEntry.created_at,
        )
        .filter(
            UndoEntry.user_id == current_user.id,
            UndoEntry.is_undone.is_(False),
            UndoEntry.created_at >= cutoff,
        )
        .order_by(UndoEntry.id.desc())
        .limit(15)
        .all()
    )
    return [
        {
            "id": r.id,
            "tab": r.tab,
            "label": r.label,
            "project_id": r.project_id,
            "created_at": _as_utc(r.created_at).isoformat(),
            "expires_in_sec": _remaining_sec(r.created_at),
        }
        for r in rows
    ]


@router.post("/clear")
def clear_undo(
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """Disable/clear all active undo entries for the current user (e.g. after closing web app or logging out)."""
    clear_user_undo_stack(db, current_user.id)
    db.commit()
    return {"ok": True}


@router.post("/pop")
def pop_and_undo(
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """Atomically reverse the current user's latest undoable action if within the 1-minute window."""
    latest = (
        db.query(UndoEntry)
        .filter(UndoEntry.user_id == current_user.id, UndoEntry.is_undone.is_(False))
        .order_by(UndoEntry.id.desc())
        .first()
    )
    if not latest:
        raise HTTPException(status_code=404, detail="Nothing to undo.")
    if _remaining_sec(latest.created_at) <= 0:
        clear_user_undo_stack(db, current_user.id)
        db.commit()
        raise HTTPException(
            status_code=410,
            detail="Undo window expired (available only for 1 minute after an action).",
        )
    try:
        return execute_undo(db, latest, current_user)
    except ValueError as exc:
        db.rollback()
        latest = db.query(UndoEntry).filter(UndoEntry.id == latest.id).first()
        if latest:
            latest.is_undone = True
            db.commit()
        raise HTTPException(status_code=409, detail=str(exc)) from exc
