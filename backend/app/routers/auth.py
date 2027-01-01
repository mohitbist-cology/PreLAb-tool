from __future__ import annotations

import hashlib
import hmac
import os
import secrets
from datetime import datetime, timedelta, timezone

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session

from app.audit import record_audit
from app.config import settings
from app.database import get_db
from app.models import PasswordResetOTP, ProjectInvite, ProjectMember, User
from app.schemas import (
    AuthResponse,
    ForgotPasswordRequest,
    ResetPasswordRequest,
    UserLoginRequest,
    UserOut,
    UserRegisterRequest,
)
from app.security import DEMO_EMAILS, create_access_token, get_current_user, hash_password, verify_password
from app.services.email_service import is_smtp_configured, send_otp_email
from app.services.undo import clear_user_undo_stack

router = APIRouter(prefix="/auth", tags=["Authentication & RBAC"])

OTP_EXPIRY_MINUTES = 10
OTP_MAX_ATTEMPTS = 5


def _hash_otp(email: str, otp: str) -> str:
    msg = f"{email.strip().lower()}:{otp.strip()}".encode("utf-8")
    return hmac.new(settings.SECRET_KEY.encode("utf-8"), msg, hashlib.sha256).hexdigest()


@router.post("/register", response_model=AuthResponse, status_code=status.HTTP_201_CREATED)
def register_user(payload: UserRegisterRequest, db: Session = Depends(get_db)):
    email_norm = payload.email.strip().lower()
    if "@" not in email_norm:
        raise HTTPException(status_code=400, detail="Please enter a valid email address.")
    if db.query(User).filter(User.email == email_norm).first():
        raise HTTPException(status_code=409, detail="An account with this email already exists.")
    try:
        pw_hash = hash_password(payload.password)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc

    # If registering via a PI invite link, validate token & AUTOMATICALLY assign role = PI
    invite_row: ProjectInvite | None = None
    assigned_role = payload.role
    if payload.invite_token:
        invite_row = (
            db.query(ProjectInvite)
            .filter(ProjectInvite.token == payload.invite_token.strip(), ProjectInvite.status == "pending")
            .first()
        )
        if not invite_row:
            raise HTTPException(status_code=400, detail="This invitation link is invalid or has already been used.")
        exp = invite_row.expires_at
        if exp.tzinfo is None:
            exp = exp.replace(tzinfo=timezone.utc)
        if datetime.now(timezone.utc) > exp:
            raise HTTPException(status_code=410, detail="This invitation link has expired. Ask the researcher to resend.")
        if invite_row.email.lower() != email_norm:
            raise HTTPException(
                status_code=400,
                detail=f"Please register using the invited email address ({invite_row.email}).",
            )
        assigned_role = "PI"

    user = User(
        email=email_norm,
        full_name=payload.full_name.strip(),
        role=assigned_role,
        institution=payload.institution.strip() if payload.institution else None,
        department=payload.department.strip() if payload.department else None,
        password_hash=pw_hash,
    )
    db.add(user)
    db.flush()

    if invite_row is not None:
        now = datetime.now(timezone.utc)
        existing_member = (
            db.query(ProjectMember)
            .filter(ProjectMember.project_id == invite_row.project_id, ProjectMember.user_id == user.id)
            .first()
        )
        if existing_member:
            existing_member.status = "accepted"
            existing_member.permission = invite_row.permission
            existing_member.accepted_at = now
        else:
            db.add(
                ProjectMember(
                    project_id=invite_row.project_id,
                    user_id=user.id,
                    permission=invite_row.permission,
                    status="accepted",
                    invited_by_id=invite_row.invited_by_id,
                    accepted_at=now,
                )
            )
        invite_row.status = "accepted"
        invite_row.accepted_at = now
        record_audit(
            db,
            action="PROJECT_INVITE_ACCEPTED",
            entity_type="ProjectInvite",
            entity_id=invite_row.id,
            project_id=invite_row.project_id,
            user=user,
            details={"via_link": True, "auto_role": "PI", "permission": invite_row.permission},
        )

    record_audit(
        db,
        action="USER_REGISTERED",
        entity_type="User",
        entity_id=user.id,
        user=user,
        details={"email": user.email, "role": user.role},
    )
    db.commit()
    db.refresh(user)
    token = create_access_token(user.id, user.email, user.role, user.full_name)
    return AuthResponse(access_token=token, user=UserOut.model_validate(user))


@router.post("/login", response_model=AuthResponse)
def login_user(payload: UserLoginRequest, db: Session = Depends(get_db)):
    email_norm = payload.email.strip().lower()
    if email_norm in DEMO_EMAILS and os.getenv("ENABLE_DEMO_ACCOUNTS", "false").lower() != "true":
        raise HTTPException(
            status_code=403,
            detail="Demo accounts are disabled. Please register your own account to continue.",
        )
    user = db.query(User).filter(User.email == email_norm, User.is_active.is_(True)).first()
    if not user or not verify_password(payload.password, user.password_hash):
        raise HTTPException(status_code=401, detail="Invalid email or password.")
    # Fresh login always starts with Undo disabled (cannot undo mistakes from a previous session)
    clear_user_undo_stack(db, user.id)
    record_audit(
        db,
        action="USER_LOGIN",
        entity_type="User",
        entity_id=user.id,
        user=user,
        details={"role": user.role},
    )
    db.commit()
    token = create_access_token(user.id, user.email, user.role, user.full_name)
    return AuthResponse(access_token=token, user=UserOut.model_validate(user))


@router.get("/me", response_model=UserOut)
def get_me(current_user: User = Depends(get_current_user)):
    return UserOut.model_validate(current_user)


@router.get("/password-reset/status")
def password_reset_status():
    return {
        "email_configured": is_smtp_configured(),
        "otp_expiry_minutes": OTP_EXPIRY_MINUTES,
    }


@router.post("/forgot-password")
def forgot_password(payload: ForgotPasswordRequest, db: Session = Depends(get_db)):
    email_norm = payload.email.strip().lower()
    if "@" not in email_norm:
        raise HTTPException(status_code=400, detail="Please enter a valid email address.")

    if not is_smtp_configured():
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail=(
                "Email OTP service is not configured on the server yet. "
                "Admin needs to add SMTP_USER and SMTP_PASSWORD (Gmail App Password) in Render → Environment Variables."
            ),
        )

    user = db.query(User).filter(User.email == email_norm, User.is_active.is_(True)).first()
    generic_msg = (
        f"If an account exists for {email_norm}, a 6-digit OTP has been sent. "
        f"It expires in {OTP_EXPIRY_MINUTES} minutes."
    )
    if not user:
        return {"message": generic_msg, "email": email_norm}

    # Invalidate any earlier unused OTPs for this account
    db.query(PasswordResetOTP).filter(
        PasswordResetOTP.user_id == user.id,
        PasswordResetOTP.used.is_(False),
    ).update({"used": True})

    otp_code = f"{secrets.randbelow(900_000) + 100_000:06d}"
    expires_at = datetime.now(timezone.utc) + timedelta(minutes=OTP_EXPIRY_MINUTES)
    otp_row = PasswordResetOTP(
        user_id=user.id,
        email=email_norm,
        otp_hash=_hash_otp(email_norm, otp_code),
        expires_at=expires_at,
        attempts=0,
        used=False,
    )
    db.add(otp_row)
    db.flush()

    try:
        send_otp_email(
            to_email=email_norm,
            full_name=user.full_name,
            otp_code=otp_code,
            expiry_minutes=OTP_EXPIRY_MINUTES,
        )
    except RuntimeError as exc:
        db.rollback()
        raise HTTPException(status_code=503, detail=str(exc)) from exc
    except Exception as exc:
        db.rollback()
        raise HTTPException(
            status_code=502,
            detail=f"Failed to send OTP email via SMTP. Check SMTP_HOST/PORT/USER/PASSWORD. ({type(exc).__name__})",
        ) from exc

    record_audit(
        db,
        action="PASSWORD_RESET_OTP_REQUESTED",
        entity_type="User",
        entity_id=user.id,
        user=user,
        details={"email": email_norm},
    )
    db.commit()
    return {"message": generic_msg, "email": email_norm}


@router.post("/reset-password")
def reset_password(payload: ResetPasswordRequest, db: Session = Depends(get_db)):
    email_norm = payload.email.strip().lower()
    otp_in = payload.otp.strip()
    if not otp_in.isdigit() or len(otp_in) != 6:
        raise HTTPException(status_code=400, detail="OTP must be a 6-digit number.")

    otp_row = (
        db.query(PasswordResetOTP)
        .filter(
            PasswordResetOTP.email == email_norm,
            PasswordResetOTP.used.is_(False),
        )
        .order_by(PasswordResetOTP.created_at.desc())
        .first()
    )
    if not otp_row:
        raise HTTPException(status_code=400, detail="Invalid or expired OTP. Please request a new OTP.")

    now = datetime.now(timezone.utc)
    exp = otp_row.expires_at
    if exp.tzinfo is None:
        exp = exp.replace(tzinfo=timezone.utc)
    if now > exp:
        otp_row.used = True
        db.commit()
        raise HTTPException(status_code=400, detail="OTP has expired. Please request a new OTP.")

    if otp_row.attempts >= OTP_MAX_ATTEMPTS:
        otp_row.used = True
        db.commit()
        raise HTTPException(status_code=400, detail="Too many incorrect attempts. Please request a new OTP.")

    expected_hash = _hash_otp(email_norm, otp_in)
    if not hmac.compare_digest(otp_row.otp_hash, expected_hash):
        otp_row.attempts += 1
        if otp_row.attempts >= OTP_MAX_ATTEMPTS:
            otp_row.used = True
        db.commit()
        remaining = max(0, OTP_MAX_ATTEMPTS - otp_row.attempts)
        raise HTTPException(
            status_code=400,
            detail=(
                f"Incorrect OTP. {remaining} attempt(s) remaining."
                if remaining > 0
                else "Too many incorrect attempts. Please request a new OTP."
            ),
        )

    user = db.query(User).filter(User.id == otp_row.user_id, User.is_active.is_(True)).first()
    if not user:
        raise HTTPException(status_code=404, detail="User account not found.")

    try:
        user.password_hash = hash_password(payload.new_password)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc

    otp_row.used = True
    record_audit(
        db,
        action="PASSWORD_RESET_COMPLETED",
        entity_type="User",
        entity_id=user.id,
        user=user,
        details={"email": email_norm},
    )
    db.commit()
    return {"message": "Password reset successfully. You can now sign in with your new password."}
