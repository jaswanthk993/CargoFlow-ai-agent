"""Password hashing, JWT issuance/verification, and RBAC dependencies."""

import uuid
from datetime import datetime, timedelta, timezone
from enum import Enum

import jwt
from fastapi import Depends
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from pwdlib import PasswordHash
from pwdlib.hashers.argon2 import Argon2Hasher
from pwdlib.exceptions import UnknownHashError
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.database import get_db
from app.core.exceptions import AuthenticationError, AuthorizationError
from app.models.user import RevokedToken, User

password_hasher = PasswordHash((Argon2Hasher(),))
bearer_scheme = HTTPBearer(auto_error=False)
DUMMY_PASSWORD_HASH = password_hasher.hash("__cargoflow_dummy_constant_time__")


class UserRole(str, Enum):
    """Supported CargoFlow AI RBAC roles aligned with PRD personas."""

    ADMIN = "admin"
    OPS_MANAGER = "ops_manager"
    COORDINATOR = "coordinator"
    CUSTOMER = "customer"


def hash_password(password: str) -> str:
    """Hash a plaintext password with Argon2."""
    return password_hasher.hash(password)


def verify_password(password: str, password_hash: str) -> bool:
    """Verify a plaintext password against a stored Argon2 hash."""
    if not password_hash:
        return False
    try:
        return password_hasher.verify(password, password_hash)
    except (UnknownHashError, ValueError, TypeError):
        return False


def create_oidc_state_token(expires_minutes: int = 10) -> str:
    """Create a short-lived signed OIDC CSRF state token."""
    settings = get_settings()
    now = datetime.now(timezone.utc)
    payload = {
        "purpose": "oidc_state",
        "jti": str(uuid.uuid4()),
        "iat": int(now.timestamp()),
        "exp": int((now + timedelta(minutes=expires_minutes)).timestamp()),
    }
    return jwt.encode(payload, settings.secret_key, algorithm=settings.jwt_algorithm)


def verify_oidc_state_token(state: str | None) -> None:
    """Validate a signed OIDC CSRF state token."""
    if not state or not state.strip():
        raise AuthenticationError("Missing OIDC state parameter")
    settings = get_settings()
    try:
        payload = jwt.decode(
            state.strip(),
            settings.secret_key,
            algorithms=[settings.jwt_algorithm],
            options={"require": ["exp", "jti", "purpose"]},
        )
    except jwt.PyJWTError as exc:
        raise AuthenticationError("Invalid or expired OIDC state parameter") from exc
    if payload.get("purpose") != "oidc_state":
        raise AuthenticationError("Invalid OIDC state parameter")


def create_access_token(
    *,
    user_id: uuid.UUID,
    organization_id: uuid.UUID,
    role: str,
    expires_delta: timedelta | None = None,
) -> tuple[str, str, int]:
    """Create a signed JWT and return (token, jti, expires_in_seconds)."""
    settings = get_settings()
    now = datetime.now(timezone.utc)
    delta = expires_delta or timedelta(minutes=settings.access_token_expire_minutes)
    exp = now + delta
    jti = str(uuid.uuid4())
    payload = {
        "sub": str(user_id),
        "org_id": str(organization_id),
        "role": role,
        "jti": jti,
        "iat": int(now.timestamp()),
        "exp": int(exp.timestamp()),
    }
    token = jwt.encode(payload, settings.secret_key, algorithm=settings.jwt_algorithm)
    return token, jti, int(delta.total_seconds())


def decode_access_token(token: str) -> dict:
    """Decode and validate a JWT access token."""
    settings = get_settings()
    try:
        payload = jwt.decode(
            token,
            settings.secret_key,
            algorithms=[settings.jwt_algorithm],
            options={"require": ["exp", "sub", "jti"]},
        )
    except jwt.ExpiredSignatureError as exc:
        raise AuthenticationError("Session token has expired") from exc
    except jwt.PyJWTError as exc:
        raise AuthenticationError("Invalid authentication token") from exc
    if payload.get("purpose") == "oidc_state":
        raise AuthenticationError("Invalid authentication token")
    return payload


def get_current_token_payload(
    credentials: HTTPAuthorizationCredentials | None = Depends(bearer_scheme),
    db: Session = Depends(get_db),
) -> dict:
    """Extract and validate bearer token, ensuring it has not been revoked."""
    if credentials is None or credentials.scheme.lower() != "bearer":
        raise AuthenticationError("Missing bearer token")

    payload = decode_access_token(credentials.credentials)
    jti = payload.get("jti")
    if not isinstance(jti, str) or not jti.strip():
        raise AuthenticationError("Malformed authentication token")

    revoked = db.scalar(select(RevokedToken).where(RevokedToken.jti == jti))
    if revoked is not None:
        raise AuthenticationError("Session has been revoked")

    return payload


def get_current_user(
    payload: dict = Depends(get_current_token_payload),
    db: Session = Depends(get_db),
) -> User:
    """Load the active authenticated User from the database."""
    try:
        user_id = uuid.UUID(str(payload.get("sub")))
    except ValueError as exc:
        raise AuthenticationError("Invalid subject in token") from exc

    user = db.scalar(select(User).where(User.id == user_id))
    if user is None or not user.is_active:
        raise AuthenticationError("User account is inactive or does not exist")

    token_org_raw = payload.get("org_id")
    if token_org_raw is not None:
        try:
            token_org_id = uuid.UUID(str(token_org_raw))
        except ValueError as exc:
            raise AuthenticationError("Invalid organization claim in token") from exc
        if user.organization_id != token_org_id:
            raise AuthenticationError("Session organization mismatch; please sign in again")
    return user


def require_roles(*allowed_roles: UserRole):
    """Dependency enforcing role-based access control on endpoints."""
    allowed_values = {role.value for role in allowed_roles}

    def _checker(current_user: User = Depends(get_current_user)) -> User:
        if current_user.role not in allowed_values:
            raise AuthorizationError("Your role does not permit this operation")
        return current_user

    return _checker
