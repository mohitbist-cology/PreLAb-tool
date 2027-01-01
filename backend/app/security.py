from __future__ import annotations

import base64
import hashlib
import hmac
import json
import os
from datetime import datetime, timedelta, timezone
from typing import Any

import jwt
from cryptography.fernet import Fernet, InvalidToken
from cryptography.hazmat.primitives import hashes
from cryptography.hazmat.primitives.kdf.pbkdf2 import PBKDF2HMAC
from fastapi import Depends, HTTPException, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy.orm import Session

from app.config import settings
from app.database import get_db

bearer_scheme = HTTPBearer(auto_error=False)

PASSWORD_ITERATIONS = 310_000
KEY_DERIVATION_ITERATIONS = 390_000


def hash_password(password: str) -> str:
    if not password or len(password) < 6:
        raise ValueError("Password must be at least 6 characters long.")
    salt = os.urandom(16)
    dk = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), salt, PASSWORD_ITERATIONS)
    return f"pbkdf2_sha256${PASSWORD_ITERATIONS}${base64.b64encode(salt).decode()}${base64.b64encode(dk).decode()}"


def verify_password(password: str, stored_hash: str) -> bool:
    try:
        algo, iters_str, salt_b64, dk_b64 = stored_hash.split("$", 3)
        if algo != "pbkdf2_sha256":
            return False
        iters = int(iters_str)
        salt = base64.b64decode(salt_b64.encode())
        expected = base64.b64decode(dk_b64.encode())
        actual = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), salt, iters)
        return hmac.compare_digest(actual, expected)
    except Exception:
        return False


def create_access_token(user_id: int, email: str, role: str, full_name: str) -> str:
    now = datetime.now(timezone.utc)
    payload = {
        "sub": str(user_id),
        "email": email,
        "role": role,
        "name": full_name,
        "iat": int(now.timestamp()),
        "exp": int((now + timedelta(minutes=settings.ACCESS_TOKEN_EXPIRE_MINUTES)).timestamp()),
    }
    return jwt.encode(payload, settings.SECRET_KEY, algorithm=settings.JWT_ALGORITHM)


def decode_access_token(token: str) -> dict[str, Any]:
    try:
        return jwt.decode(token, settings.SECRET_KEY, algorithms=[settings.JWT_ALGORITHM])
    except jwt.ExpiredSignatureError as exc:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Authentication token has expired. Please sign in again.",
        ) from exc
    except jwt.InvalidTokenError as exc:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid authentication token.",
        ) from exc


def _derive_fernet_key(password: str, salt: bytes) -> bytes:
    kdf = PBKDF2HMAC(
        algorithm=hashes.SHA256(),
        length=32,
        salt=salt,
        iterations=KEY_DERIVATION_ITERATIONS,
    )
    return base64.urlsafe_b64encode(kdf.derive(password.encode("utf-8")))


def encrypt_master_key(payload: dict[str, Any], password: str) -> tuple[str, str]:
    """Encrypt randomization master decode key using PBKDF2-HMAC-SHA256 + Fernet (AES-128-CBC + HMAC-SHA256)."""
    if not password or len(password) < 6:
        raise ValueError("Encryption password must be at least 6 characters long.")
    salt = os.urandom(16)
    fernet = Fernet(_derive_fernet_key(password, salt))
    plaintext = json.dumps(payload, separators=(",", ":"), sort_keys=True).encode("utf-8")
    ciphertext = fernet.encrypt(plaintext).decode("utf-8")
    return ciphertext, base64.b64encode(salt).decode("utf-8")


def decrypt_master_key(ciphertext: str, salt_b64: str, password: str) -> dict[str, Any]:
    try:
        salt = base64.b64decode(salt_b64.encode("utf-8"))
        fernet = Fernet(_derive_fernet_key(password, salt))
        plaintext = fernet.decrypt(ciphertext.encode("utf-8"))
        return json.loads(plaintext.decode("utf-8"))
    except (InvalidToken, ValueError) as exc:
        raise ValueError("Incorrect master key password or corrupted encrypted key.") from exc


def get_current_user(
    credentials: HTTPAuthorizationCredentials | None = Depends(bearer_scheme),
    db: Session = Depends(get_db),
):
    from app.models import User

    if credentials is None or not credentials.credentials:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Authentication required.",
            headers={"WWW-Authenticate": "Bearer"},
        )
    payload = decode_access_token(credentials.credentials)
    user_id = int(payload.get("sub", "0"))
    user = db.query(User).filter(User.id == user_id, User.is_active.is_(True)).first()
    if not user:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="User account not found or deactivated.",
        )
    return user


def require_roles(*allowed_roles: str):
    def _dependency(current_user=Depends(get_current_user)):
        if current_user.role not in allowed_roles:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail=f"Permission denied. Required role: {', '.join(allowed_roles)}. Your role: {current_user.role}.",
            )
        return current_user

    return _dependency


# --- Multi-Tenant / Per-User Data Isolation Helpers ---
DEMO_EMAILS = {"pi@prelab.demo", "researcher@prelab.demo", "observer@prelab.demo"}


def is_demo_account(user) -> bool:
    return bool(user and str(user.email).lower() in DEMO_EMAILS)


def get_project_permission(db: Session, project, user) -> str | None:
    """Return 'owner', 'edit', 'view', or None for a user on a project."""
    from app.models import ProjectMember

    if not project or not user:
        return None
    if project.owner_id == user.id:
        return "owner"
    # Only the 3 built-in demo accounts share the synthetic demo project to evaluate roles
    if project.is_demo and is_demo_account(user):
        return "owner"
    member = (
        db.query(ProjectMember.permission)
        .filter(
            ProjectMember.project_id == project.id,
            ProjectMember.user_id == user.id,
            ProjectMember.status == "accepted",
        )
        .first()
    )
    if member:
        return member[0] if member[0] in ("view", "edit") else "view"
    return None


def can_access_project(project, user, db: Session | None = None) -> bool:
    if not project or not user:
        return False
    if project.owner_id == user.id:
        return True
    if project.is_demo and is_demo_account(user):
        return True
    if db is not None:
        return get_project_permission(db, project, user) is not None
    return False


def accessible_projects_query(db: Session, user):
    from sqlalchemy import or_, select

    from app.models import Project, ProjectMember

    shared_stmt = select(ProjectMember.project_id).where(
        ProjectMember.user_id == user.id,
        ProjectMember.status == "accepted",
    )
    if is_demo_account(user):
        return db.query(Project).filter(
            or_(Project.owner_id == user.id, Project.is_demo.is_(True), Project.id.in_(shared_stmt))
        )
    return db.query(Project).filter(
        or_(Project.owner_id == user.id, Project.id.in_(shared_stmt))
    )


def get_owned_project_or_404(db: Session, project_id: int, user, require_write: bool = False):
    """Fetch a project accessible to user (owner or accepted shared member).

    When require_write=True, 'view'-only shared members receive HTTP 403 Forbidden.
    """
    from app.models import Project

    project = db.query(Project).filter(Project.id == project_id).first()
    if not project:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Project not found.")
    perm = get_project_permission(db, project, user)
    if perm is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Project not found.")
    if require_write and perm == "view":
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="View-only shared access: you cannot edit or delete records in this project.",
        )
    return project
