from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from app.database import get_db
from app.models import UndoEntry, User
from app.security import get_current_user
from app.services.undo import execute_undo

router = APIRouter(prefix="/undo", tags=["Global Undo"])


@router.get("/latest")
def get_latest_undo(
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """Return the current user's most recent undoable action and remaining stack count."""
    count = (
        db.query(UndoEntry)
        .filter(UndoEntry.user_id == current_user.id, UndoEntry.is_undone.is_(False))
        .count()
    )
    if count == 0:
        return {"available": False, "stack_count": 0, "entry": None}
    latest = (
        db.query(UndoEntry)
        .filter(UndoEntry.user_id == current_user.id, UndoEntry.is_undone.is_(False))
        .order_by(UndoEntry.id.desc())
        .first()
    )
    return {
        "available": True,
        "stack_count": count,
        "entry": {
            "id": latest.id,
            "tab": latest.tab,
            "label": latest.label,
            "project_id": latest.project_id,
            "action_type": latest.action_type,
            "created_at": latest.created_at.isoformat(),
        },
    }


@router.get("/history")
def list_undo_history(
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    rows = (
        db.query(UndoEntry)
        .filter(UndoEntry.user_id == current_user.id, UndoEntry.is_undone.is_(False))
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
            "created_at": r.created_at.isoformat(),
        }
        for r in rows
    ]


@router.post("/pop")
def pop_and_undo(
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """Atomically reverse the current user's latest undoable action and log it in AuditTrail."""
    latest = (
        db.query(UndoEntry)
        .filter(UndoEntry.user_id == current_user.id, UndoEntry.is_undone.is_(False))
        .order_by(UndoEntry.id.desc())
        .first()
    )
    if not latest:
        raise HTTPException(status_code=404, detail="Nothing to undo.")
    try:
        return execute_undo(db, latest, current_user)
    except ValueError as exc:
        db.rollback()
        # Mark unrecoverable entry as skipped so user isn't stuck on a broken stack item
        latest = db.query(UndoEntry).filter(UndoEntry.id == latest.id).first()
        if latest:
            latest.is_undone = True
            db.commit()
        raise HTTPException(status_code=409, detail=str(exc)) from exc
