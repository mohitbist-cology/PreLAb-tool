from __future__ import annotations

import secrets
import string
from datetime import datetime, timezone
from typing import Literal

from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session, joinedload

from app.audit import record_audit
from app.database import get_db
from app.models import LabInviteCode, Project, ProjectMember, User
from app.security import get_current_user, get_owned_project_or_404, get_project_permission, require_roles

router = APIRouter(prefix="/sharing", tags=["Project Sharing & PI Linking"])


class InviteByEmailRequest(BaseModel):
    email: str = Field(..., min_length=3, max_length=255)
    permission: Literal["view", "edit"] = "view"


class UpdatePermissionRequest(BaseModel):
    permission: Literal["view", "edit"]


class LabCodeCreateRequest(BaseModel):
    permission: Literal["view", "edit"] = "view"


class LabCodeRedeemRequest(BaseModel):
    code: str = Field(..., min_length=4, max_length=24)
    project_ids: list[int] = Field(..., min_length=1)


def _generate_lab_code() -> str:
    alphabet = string.ascii_uppercase + string.digits
    alphabet = alphabet.replace("O", "").replace("0", "").replace("I", "").replace("1", "")
    suffix = "".join(secrets.choice(alphabet) for _ in range(6))
    return f"PL-{suffix}"


def _serialize_member(m: ProjectMember) -> dict:
    return {
        "id": m.id,
        "project_id": m.project_id,
        "user_id": m.user_id,
        "user_name": m.user.full_name if m.user else "Unknown",
        "user_email": m.user.email if m.user else "",
        "user_role": m.user.role if m.user else "",
        "permission": m.permission,
        "status": m.status,
        "created_at": m.created_at.isoformat() if m.created_at else None,
        "accepted_at": m.accepted_at.isoformat() if m.accepted_at else None,
    }


@router.get("/project/{project_id}/members")
def list_project_members(
    project_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    project = get_owned_project_or_404(db, project_id, current_user)
    owner = db.query(User).filter(User.id == project.owner_id).first() if project.owner_id else None
    members = (
        db.query(ProjectMember)
        .options(joinedload(ProjectMember.user))
        .filter(ProjectMember.project_id == project_id)
        .order_by(ProjectMember.created_at.desc())
        .all()
    )
    return {
        "project_id": project.id,
        "is_owner": project.owner_id == current_user.id,
        "my_permission": get_project_permission(db, project, current_user),
        "owner": {
            "id": owner.id if owner else None,
            "full_name": owner.full_name if owner else project.researcher_name or project.pi_name,
            "email": owner.email if owner else "",
            "role": owner.role if owner else "",
        },
        "members": [_serialize_member(m) for m in members],
    }


@router.post("/project/{project_id}/invite", status_code=status.HTTP_201_CREATED)
def invite_member_by_email(
    project_id: int,
    payload: InviteByEmailRequest,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    project = get_owned_project_or_404(db, project_id, current_user)
    if project.owner_id != current_user.id:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Only the project owner can invite or link collaborators.",
        )

    email_norm = payload.email.strip().lower()
    if email_norm == current_user.email.lower():
        raise HTTPException(status_code=400, detail="You already own this project.")

    target = db.query(User).filter(User.email == email_norm, User.is_active.is_(True)).first()
    if not target:
        raise HTTPException(
            status_code=404,
            detail=f"No registered account found for '{email_norm}'. Ask your PI/collaborator to register first.",
        )

    existing = (
        db.query(ProjectMember)
        .filter(ProjectMember.project_id == project_id, ProjectMember.user_id == target.id)
        .first()
    )
    if existing:
        existing.permission = payload.permission
        record_audit(
            db,
            action="PROJECT_MEMBER_PERMISSION_UPDATED",
            entity_type="ProjectMember",
            entity_id=existing.id,
            project_id=project_id,
            user=current_user,
            details={"email": target.email, "permission": payload.permission},
        )
        db.commit()
        db.refresh(existing)
        return _serialize_member(existing)

    member = ProjectMember(
        project_id=project_id,
        user_id=target.id,
        permission=payload.permission,
        status="pending",
        invited_by_id=current_user.id,
    )
    db.add(member)
    db.flush()
    record_audit(
        db,
        action="PROJECT_MEMBER_INVITED",
        entity_type="ProjectMember",
        entity_id=member.id,
        project_id=project_id,
        user=current_user,
        details={"email": target.email, "target_role": target.role, "permission": payload.permission},
    )
    db.commit()
    db.refresh(member)
    member.user = target
    return _serialize_member(member)


@router.patch("/project/{project_id}/members/{member_id}")
def update_member_permission(
    project_id: int,
    member_id: int,
    payload: UpdatePermissionRequest,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    project = get_owned_project_or_404(db, project_id, current_user)
    if project.owner_id != current_user.id:
        raise HTTPException(status_code=403, detail="Only the project owner can change access permissions.")
    member = (
        db.query(ProjectMember)
        .options(joinedload(ProjectMember.user))
        .filter(ProjectMember.id == member_id, ProjectMember.project_id == project_id)
        .first()
    )
    if not member:
        raise HTTPException(status_code=404, detail="Member record not found.")
    member.permission = payload.permission
    record_audit(
        db,
        action="PROJECT_MEMBER_PERMISSION_UPDATED",
        entity_type="ProjectMember",
        entity_id=member.id,
        project_id=project_id,
        user=current_user,
        details={"email": member.user.email if member.user else None, "permission": payload.permission},
    )
    db.commit()
    return _serialize_member(member)


@router.delete("/project/{project_id}/members/{member_id}", status_code=status.HTTP_204_NO_CONTENT)
def revoke_or_leave_member(
    project_id: int,
    member_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    project = db.query(Project).filter(Project.id == project_id).first()
    if not project:
        raise HTTPException(status_code=404, detail="Project not found.")
    member = (
        db.query(ProjectMember)
        .options(joinedload(ProjectMember.user))
        .filter(ProjectMember.id == member_id, ProjectMember.project_id == project_id)
        .first()
    )
    if not member:
        raise HTTPException(status_code=404, detail="Member record not found.")
    # Allowed for project owner (revoke) OR the member themselves (leave/decline)
    if project.owner_id != current_user.id and member.user_id != current_user.id:
        raise HTTPException(status_code=403, detail="Not authorized to remove this collaborator.")

    email = member.user.email if member.user else None
    action = "PROJECT_MEMBER_REVOKED" if project.owner_id == current_user.id else "PROJECT_MEMBER_LEFT"
    db.delete(member)
    record_audit(
        db,
        action=action,
        entity_type="ProjectMember",
        entity_id=member_id,
        project_id=project_id,
        user=current_user,
        details={"email": email},
    )
    db.commit()


@router.get("/invitations")
def list_my_pending_invitations(
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    rows = (
        db.query(ProjectMember)
        .options(joinedload(ProjectMember.project), joinedload(ProjectMember.invited_by))
        .filter(ProjectMember.user_id == current_user.id, ProjectMember.status == "pending")
        .order_by(ProjectMember.created_at.desc())
        .all()
    )
    return [
        {
            "id": m.id,
            "project_id": m.project_id,
            "project_title": m.project.title if m.project else f"Project #{m.project_id}",
            "invited_by_name": m.invited_by.full_name if m.invited_by else "Researcher",
            "invited_by_email": m.invited_by.email if m.invited_by else "",
            "permission": m.permission,
            "created_at": m.created_at.isoformat() if m.created_at else None,
        }
        for m in rows
    ]


@router.post("/invitations/{member_id}/accept")
def accept_invitation(
    member_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    member = (
        db.query(ProjectMember)
        .options(joinedload(ProjectMember.project))
        .filter(
            ProjectMember.id == member_id,
            ProjectMember.user_id == current_user.id,
            ProjectMember.status == "pending",
        )
        .first()
    )
    if not member:
        raise HTTPException(status_code=404, detail="Pending invitation not found.")
    member.status = "accepted"
    member.accepted_at = datetime.now(timezone.utc)
    record_audit(
        db,
        action="PROJECT_INVITE_ACCEPTED",
        entity_type="ProjectMember",
        entity_id=member.id,
        project_id=member.project_id,
        user=current_user,
        details={"project_title": member.project.title if member.project else None, "permission": member.permission},
    )
    db.commit()
    return {"ok": True, "project_id": member.project_id, "permission": member.permission}


@router.post("/invitations/{member_id}/decline", status_code=status.HTTP_204_NO_CONTENT)
def decline_invitation(
    member_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    member = (
        db.query(ProjectMember)
        .filter(
            ProjectMember.id == member_id,
            ProjectMember.user_id == current_user.id,
            ProjectMember.status == "pending",
        )
        .first()
    )
    if not member:
        raise HTTPException(status_code=404, detail="Pending invitation not found.")
    pid = member.project_id
    db.delete(member)
    record_audit(
        db,
        action="PROJECT_INVITE_DECLINED",
        entity_type="ProjectMember",
        entity_id=member_id,
        project_id=pid,
        user=current_user,
        details={},
    )
    db.commit()


# --- Optional One-Time PI Lab Codes ---
@router.post("/lab-codes", status_code=status.HTTP_201_CREATED)
def create_lab_code(
    payload: LabCodeCreateRequest,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_roles("PI")),
):
    code_str = _generate_lab_code()
    while db.query(LabInviteCode.id).filter(LabInviteCode.code == code_str).first():
        code_str = _generate_lab_code()
    row = LabInviteCode(
        code=code_str,
        pi_user_id=current_user.id,
        permission=payload.permission,
        is_active=True,
    )
    db.add(row)
    db.flush()
    record_audit(
        db,
        action="LAB_CODE_CREATED",
        entity_type="LabInviteCode",
        entity_id=row.id,
        user=current_user,
        details={"code": row.code, "permission": row.permission},
    )
    db.commit()
    db.refresh(row)
    return {
        "id": row.id,
        "code": row.code,
        "permission": row.permission,
        "is_active": row.is_active,
        "used_by_email": None,
        "created_at": row.created_at.isoformat(),
    }


@router.get("/lab-codes")
def list_lab_codes(
    db: Session = Depends(get_db),
    current_user: User = Depends(require_roles("PI")),
):
    rows = (
        db.query(LabInviteCode)
        .options(joinedload(LabInviteCode.used_by))
        .filter(LabInviteCode.pi_user_id == current_user.id)
        .order_by(LabInviteCode.created_at.desc())
        .all()
    )
    return [
        {
            "id": r.id,
            "code": r.code,
            "permission": r.permission,
            "is_active": r.is_active,
            "used_by_email": r.used_by.email if r.used_by else None,
            "used_at": r.used_at.isoformat() if r.used_at else None,
            "created_at": r.created_at.isoformat() if r.created_at else None,
        }
        for r in rows
    ]


@router.delete("/lab-codes/{code_id}", status_code=status.HTTP_204_NO_CONTENT)
def deactivate_lab_code(
    code_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_roles("PI")),
):
    row = (
        db.query(LabInviteCode)
        .filter(LabInviteCode.id == code_id, LabInviteCode.pi_user_id == current_user.id)
        .first()
    )
    if not row:
        raise HTTPException(status_code=404, detail="Lab code not found.")
    row.is_active = False
    db.commit()


@router.post("/lab-codes/redeem")
def redeem_lab_code(
    payload: LabCodeRedeemRequest,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    code_norm = payload.code.strip().upper()
    row = (
        db.query(LabInviteCode)
        .options(joinedload(LabInviteCode.pi_user))
        .filter(LabInviteCode.code == code_norm, LabInviteCode.is_active.is_(True))
        .first()
    )
    if not row:
        raise HTTPException(status_code=404, detail="Invalid or already used Lab Code.")
    if row.pi_user_id == current_user.id:
        raise HTTPException(status_code=400, detail="You cannot redeem your own Lab Code.")

    owned_projects = (
        db.query(Project)
        .filter(Project.id.in_(set(payload.project_ids)), Project.owner_id == current_user.id)
        .all()
    )
    if not owned_projects:
        raise HTTPException(status_code=400, detail="Select at least one project that you own to link.")

    now = datetime.now(timezone.utc)
    linked = 0
    for proj in owned_projects:
        existing = (
            db.query(ProjectMember)
            .filter(ProjectMember.project_id == proj.id, ProjectMember.user_id == row.pi_user_id)
            .first()
        )
        if existing:
            existing.status = "accepted"
            existing.permission = row.permission
            existing.accepted_at = now
        else:
            db.add(
                ProjectMember(
                    project_id=proj.id,
                    user_id=row.pi_user_id,
                    permission=row.permission,
                    status="accepted",
                    invited_by_id=current_user.id,
                    accepted_at=now,
                )
            )
        record_audit(
            db,
            action="LAB_CODE_REDEEMED",
            entity_type="Project",
            entity_id=proj.id,
            project_id=proj.id,
            user=current_user,
            details={"code": row.code, "pi_email": row.pi_user.email if row.pi_user else None, "permission": row.permission},
        )
        linked += 1

    # Single-use Lab Code is immediately marked consumed
    row.is_active = False
    row.used_by_id = current_user.id
    row.used_at = now
    db.commit()
    return {
        "linked_projects": linked,
        "pi_name": row.pi_user.full_name if row.pi_user else "PI",
        "permission": row.permission,
    }
