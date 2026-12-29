from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session

from app.audit import record_audit
from app.database import get_db
from app.models import User
from app.schemas import AuthResponse, UserLoginRequest, UserOut, UserRegisterRequest
from app.security import create_access_token, get_current_user, hash_password, verify_password

router = APIRouter(prefix="/auth", tags=["Authentication & RBAC"])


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

    user = User(
        email=email_norm,
        full_name=payload.full_name.strip(),
        role=payload.role,
        institution=payload.institution.strip() if payload.institution else None,
        department=payload.department.strip() if payload.department else None,
        password_hash=pw_hash,
    )
    db.add(user)
    db.flush()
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
    user = db.query(User).filter(User.email == email_norm, User.is_active.is_(True)).first()
    if not user or not verify_password(payload.password, user.password_hash):
        raise HTTPException(status_code=401, detail="Invalid email or password.")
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
