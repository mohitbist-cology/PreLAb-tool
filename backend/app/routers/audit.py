from __future__ import annotations

from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from app.database import get_db
from app.models import AuditLog, User
from app.security import accessible_projects_query, get_current_user, get_owned_project_or_404

router = APIRouter(prefix="/audit", tags=["ALCOA+ Audit Trail"])


@router.get("")
def list_audit_logs(
    project_id: int | None = None,
    action: str | None = None,
    limit: int = Query(default=200, ge=1, le=1000),
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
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
    if action:
        q = q.filter(AuditLog.action.ilike(f"%{action.strip()}%"))
    rows = q.order_by(AuditLog.timestamp.desc()).limit(limit).all()
    return [
        {
            "id": r.id,
            "project_id": r.project_id,
            "user_name": r.user_name,
            "user_role": r.user_role,
            "action": r.action,
            "entity_type": r.entity_type,
            "entity_id": r.entity_id,
            "details": r.details_json or {},
            "timestamp": r.timestamp.isoformat(),
        }
        for r in rows
    ]
