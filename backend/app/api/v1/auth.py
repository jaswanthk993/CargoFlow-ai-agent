"""Authentication endpoints (/api/v1/auth/*)."""

from datetime import datetime, timezone

from fastapi import APIRouter, Depends, Request, status
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session, joinedload

from app.core.config import get_settings
from app.core.database import get_db
from app.core.exceptions import AppError, AuthenticationError, AuthorizationError
from app.core.rate_limit import login_rate_limiter
from app.core.security import (
    DUMMY_PASSWORD_HASH,
    UserRole,
    create_access_token,
    create_oidc_state_token,
    get_current_token_payload,
    get_current_user,
    require_roles,
    verify_oidc_state_token,
    verify_password,
)
from app.models.user import RevokedToken, User
from app.schemas.auth import LoginRequest, TokenResponse, UserResponse
from app.schemas.common import MessageResponse
from app.schemas.integration import SSOConfigResponse, SSOExchangeRequest
from app.services.audit_service import record_audit_event

router = APIRouter(prefix="/auth", tags=["auth"])


def _enforce_login_rate_limit(request: Request) -> None:
    """Rate-limit login requests per client IP before credential validation."""
    settings = get_settings()
    client_ip = request.client.host if request.client else "unknown"
    login_rate_limiter.check(
        f"login:ip:{client_ip}",
        max_requests=settings.login_rate_limit_per_minute,
        window_seconds=60,
    )


@router.post("/login", response_model=TokenResponse, dependencies=[Depends(_enforce_login_rate_limit)])
def login(payload: LoginRequest, request: Request, db: Session = Depends(get_db)) -> TokenResponse:
    """Authenticate user by email and password and return a JWT bearer token."""
    settings = get_settings()
    normalized_email = payload.email.strip().lower()
    client_ip = request.client.host if request.client else "unknown"
    login_rate_limiter.check(
        f"login:acct:{client_ip}:{normalized_email}",
        max_requests=settings.login_rate_limit_per_minute,
        window_seconds=60,
    )
    user = db.scalar(
        select(User)
        .options(joinedload(User.organization))
        .where(User.email == normalized_email)
    )
    password_hash = user.password_hash if user is not None else DUMMY_PASSWORD_HASH
    password_valid = verify_password(payload.password, password_hash)
    if user is None or not password_valid:
        if user is not None:
            record_audit_event(
                db,
                organization_id=user.organization_id,
                actor_type="user",
                actor_id=str(user.id),
                event_type="auth.login_failed",
                entity_type="user",
                entity_id=str(user.id),
                event_payload={"reason": "invalid_password"},
            )
            db.commit()
        raise AuthenticationError("Invalid email or password")

    if not user.is_active:
        record_audit_event(
            db,
            organization_id=user.organization_id,
            actor_type="user",
            actor_id=str(user.id),
            event_type="auth.login_failed",
            entity_type="user",
            entity_id=str(user.id),
            event_payload={"reason": "inactive_account"},
        )
        db.commit()
        raise AuthenticationError("Invalid email or password")

    token, jti, expires_in = create_access_token(
        user_id=user.id,
        organization_id=user.organization_id,
        role=user.role,
    )
    record_audit_event(
        db,
        organization_id=user.organization_id,
        actor_type="user",
        actor_id=str(user.id),
        event_type="auth.login_succeeded",
        entity_type="user",
        entity_id=str(user.id),
        event_payload={"jti": jti, "role": user.role},
    )
    db.commit()

    return TokenResponse(
        access_token=token,
        expires_in=expires_in,
        user=UserResponse.model_validate(user),
    )


@router.post("/logout", response_model=MessageResponse, status_code=status.HTTP_200_OK)
def logout(
    token_payload: dict = Depends(get_current_token_payload),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> MessageResponse:
    """Revoke the active session token and record an audit event."""
    jti = str(token_payload["jti"])
    exp_ts = int(token_payload["exp"])
    expires_at = datetime.fromtimestamp(exp_ts, tz=timezone.utc)

    existing = db.scalar(select(RevokedToken).where(RevokedToken.jti == jti))
    if existing is None:
        try:
            with db.begin_nested():
                db.add(RevokedToken(jti=jti, user_id=current_user.id, expires_at=expires_at))
                db.flush()
        except IntegrityError:
            pass

    record_audit_event(
        db,
        organization_id=current_user.organization_id,
        actor_type="user",
        actor_id=str(current_user.id),
        event_type="auth.logout",
        entity_type="user",
        entity_id=str(current_user.id),
        event_payload={"jti": jti},
    )
    db.commit()
    return MessageResponse(message="Logged out successfully")


@router.get("/me", response_model=UserResponse)
def get_me(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> UserResponse:
    """Return the authenticated user's profile and organization context."""
    user = db.scalar(
        select(User)
        .options(joinedload(User.organization))
        .where(User.id == current_user.id)
    )
    if user is None:
        raise AuthenticationError("User account does not exist")
    return UserResponse.model_validate(user)


@router.get("/admin-check", response_model=MessageResponse)
def admin_rbac_check(
    _: User = Depends(require_roles(UserRole.ADMIN, UserRole.OPS_MANAGER)),
) -> MessageResponse:
    """Verify management-level RBAC access."""
    return MessageResponse(message="Authorized for operations management")


@router.get("/sso/config", response_model=SSOConfigResponse)
def get_sso_config() -> SSOConfigResponse:
    """Return Enterprise OIDC/SSO availability and signed CSRF state without exposing secrets."""
    settings = get_settings()
    return SSOConfigResponse(
        enabled=settings.oidc_enabled,
        provider_name=settings.oidc_provider_name,
        authorize_url=settings.oidc_authorize_url or None,
        state=create_oidc_state_token() if settings.oidc_enabled else None,
    )


@router.post(
    "/sso/exchange",
    response_model=TokenResponse,
    dependencies=[Depends(_enforce_login_rate_limit)],
)
def exchange_sso_code(
    payload: SSOExchangeRequest,
    db: Session = Depends(get_db),
) -> TokenResponse:
    """Exchange an OIDC authorization code for a CargoFlow JWT when OIDC_ENABLED=true."""
    settings = get_settings()
    if not settings.oidc_enabled:
        raise AppError(
            "Enterprise OIDC SSO is not enabled on this environment.",
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            code="sso_disabled",
        )
    if (
        not settings.oidc_token_url
        or not settings.oidc_userinfo_url
        or not settings.oidc_client_id
        or not settings.oidc_client_secret
    ):
        raise AppError(
            "Enterprise OIDC SSO endpoints are not configured.",
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            code="sso_misconfigured",
        )

    verify_oidc_state_token(payload.state)

    configured_redirect = settings.oidc_redirect_uri.strip()
    if payload.redirect_uri and configured_redirect and payload.redirect_uri.strip() != configured_redirect:
        raise AuthenticationError("OIDC redirect_uri does not match configured callback URL.")
    token_data = {
        "grant_type": "authorization_code",
        "code": payload.code,
        "client_id": settings.oidc_client_id,
        "client_secret": settings.oidc_client_secret,
    }
    if configured_redirect:
        token_data["redirect_uri"] = configured_redirect

    import httpx

    try:
        with httpx.Client(timeout=10.0) as client_http:
            token_resp = client_http.post(settings.oidc_token_url, data=token_data)
            if token_resp.status_code != 200:
                raise AuthenticationError("OIDC authorization code exchange failed.")
            token_body = token_resp.json()
            oidc_access = token_body.get("access_token") if isinstance(token_body, dict) else None
            if not isinstance(oidc_access, str) or not oidc_access.strip():
                raise AuthenticationError("OIDC provider did not return a valid access token.")

            userinfo_resp = client_http.get(
                settings.oidc_userinfo_url,
                headers={"Authorization": f"Bearer {oidc_access}"},
            )
            if userinfo_resp.status_code != 200:
                raise AuthenticationError("Failed to fetch OIDC userinfo.")
            userinfo = userinfo_resp.json()
            if not isinstance(userinfo, dict):
                raise AuthenticationError("Invalid OIDC userinfo payload.")
    except httpx.RequestError as exc:
        raise AppError(
            "Enterprise OIDC identity provider is unreachable.",
            status_code=status.HTTP_502_BAD_GATEWAY,
            code="sso_provider_error",
        ) from exc
    except ValueError as exc:
        raise AuthenticationError("Invalid JSON response from OIDC provider.") from exc

    if userinfo.get("email_verified") is not True:
        raise AuthorizationError("OIDC identity email must be verified by the identity provider.")

    email = str(userinfo.get("email", "")).strip().lower()
    if not email:
        raise AuthenticationError("OIDC identity did not include an email address.")

    user = db.scalar(
        select(User).options(joinedload(User.organization)).where(User.email == email)
    )
    if user is None:
        raise AuthorizationError("No active CargoFlow user matches the OIDC identity.")
    if not user.is_active:
        record_audit_event(
            db,
            organization_id=user.organization_id,
            actor_type="user",
            actor_id=str(user.id),
            event_type="auth.sso_login_failed",
            entity_type="user",
            entity_id=str(user.id),
            event_payload={"provider": settings.oidc_provider_name, "reason": "inactive_account"},
        )
        db.commit()
        raise AuthorizationError("No active CargoFlow user matches the OIDC identity.")

    token, jti, expires_in = create_access_token(
        user_id=user.id,
        organization_id=user.organization_id,
        role=user.role,
    )
    record_audit_event(
        db,
        organization_id=user.organization_id,
        actor_type="user",
        actor_id=str(user.id),
        event_type="auth.sso_login_succeeded",
        entity_type="user",
        entity_id=str(user.id),
        event_payload={"provider": settings.oidc_provider_name, "jti": jti},
    )
    db.commit()
    return TokenResponse(
        access_token=token,
        expires_in=expires_in,
        user=UserResponse.model_validate(user),
    )
