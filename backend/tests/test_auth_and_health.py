"""Tests for health check, authentication, token revocation, RBAC, and migrations."""

import subprocess
import sys

import pytest
from fastapi.testclient import TestClient
from pydantic import ValidationError
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import Settings
from app.models.audit_event import AuditEvent
from app.models.user import User


def test_health_endpoint(client: TestClient) -> None:
    response = client.get("/api/v1/health")
    assert response.status_code == 200
    data = response.json()
    assert data["status"] == "ok"
    assert data["database_status"] == "ok"
    assert data["app_name"] == "CargoFlow AI"


def test_login_me_and_logout_revocation(client: TestClient, db_session: Session) -> None:
    login_resp = client.post(
        "/api/v1/auth/login",
        json={"email": "ops.manager@cargoflow.demo", "password": "DemoPassword123!"},
    )
    assert login_resp.status_code == 200
    body = login_resp.json()
    token = body["access_token"]
    assert body["token_type"] == "bearer"
    assert body["user"]["email"] == "ops.manager@cargoflow.demo"
    assert body["user"]["role"] == "ops_manager"
    assert body["user"]["organization"]["name"] == "Pacific Horizon Logistics (Demo)"

    headers = {"Authorization": f"Bearer {token}"}
    me_resp = client.get("/api/v1/auth/me", headers=headers)
    assert me_resp.status_code == 200
    assert me_resp.json()["email"] == "ops.manager@cargoflow.demo"

    logout_resp = client.post("/api/v1/auth/logout", headers=headers)
    assert logout_resp.status_code == 200

    # Token must be rejected immediately after logout
    me_after_logout = client.get("/api/v1/auth/me", headers=headers)
    assert me_after_logout.status_code == 401
    assert me_after_logout.json()["error"]["code"] == "unauthorized"

    events = db_session.scalars(select(AuditEvent).order_by(AuditEvent.created_at)).all()
    event_types = [e.event_type for e in events]
    assert "auth.login_succeeded" in event_types
    assert "auth.logout" in event_types


def test_invalid_login_logs_audit_and_rejects(client: TestClient, db_session: Session) -> None:
    resp = client.post(
        "/api/v1/auth/login",
        json={"email": "coordinator@cargoflow.demo", "password": "WrongPassword!"},
    )
    assert resp.status_code == 401
    assert resp.json()["error"]["code"] == "unauthorized"

    failed_event = db_session.scalar(
        select(AuditEvent).where(AuditEvent.event_type == "auth.login_failed")
    )
    assert failed_event is not None


def test_inactive_user_rejected(client: TestClient, db_session: Session) -> None:
    user = db_session.scalar(select(User).where(User.email == "importer@cargoflow.demo"))
    assert user is not None
    user.is_active = False
    db_session.commit()

    resp = client.post(
        "/api/v1/auth/login",
        json={"email": "importer@cargoflow.demo", "password": "DemoPassword123!"},
    )
    assert resp.status_code == 401
    assert resp.json()["error"]["message"] == "Invalid email or password"
    failed_event = db_session.scalar(
        select(AuditEvent).where(
            AuditEvent.event_type == "auth.login_failed",
            AuditEvent.entity_id == str(user.id),
        )
    )
    assert failed_event is not None
    assert failed_event.event_payload["reason"] == "inactive_account"


def test_login_unknown_user_and_malformed_hash_return_401(
    client: TestClient, db_session: Session
) -> None:
    resp = client.post(
        "/api/v1/auth/login",
        json={"email": "does-not-exist@cargoflow.demo", "password": "SomePassword123!"},
    )
    assert resp.status_code == 401
    assert resp.json()["error"]["message"] == "Invalid email or password"

    user = db_session.scalar(select(User).where(User.email == "coordinator@cargoflow.demo"))
    assert user is not None
    user.password_hash = "corrupted-not-argon2"
    db_session.commit()

    bad_hash_resp = client.post(
        "/api/v1/auth/login",
        json={"email": "coordinator@cargoflow.demo", "password": "DemoPassword123!"},
    )
    assert bad_hash_resp.status_code == 401


def test_token_org_mismatch_and_oidc_state_rejected_as_bearer(
    client: TestClient, db_session: Session
) -> None:
    from app.core.security import create_oidc_state_token
    from app.models.organization import Organization

    state_tok = create_oidc_state_token()
    assert (
        client.get("/api/v1/auth/me", headers={"Authorization": f"Bearer {state_tok}"}).status_code
        == 401
    )

    login_resp = client.post(
        "/api/v1/auth/login",
        json={"email": "coordinator@cargoflow.demo", "password": "DemoPassword123!"},
    )
    assert login_resp.status_code == 200
    token = login_resp.json()["access_token"]

    other_org = Organization(name="Transferred Org", organization_type="logistics")
    db_session.add(other_org)
    db_session.flush()
    user = db_session.scalar(select(User).where(User.email == "coordinator@cargoflow.demo"))
    assert user is not None
    user.organization_id = other_org.id
    db_session.commit()

    mismatch_resp = client.get(
        "/api/v1/auth/me", headers={"Authorization": f"Bearer {token}"}
    )
    assert mismatch_resp.status_code == 401


def test_rbac_enforcement(client: TestClient) -> None:
    coord_login = client.post(
        "/api/v1/auth/login",
        json={"email": "coordinator@cargoflow.demo", "password": "DemoPassword123!"},
    )
    coord_token = coord_login.json()["access_token"]
    denied = client.get(
        "/api/v1/auth/admin-check",
        headers={"Authorization": f"Bearer {coord_token}"},
    )
    assert denied.status_code == 403
    assert denied.json()["error"]["code"] == "forbidden"

    mgr_login = client.post(
        "/api/v1/auth/login",
        json={"email": "ops.manager@cargoflow.demo", "password": "DemoPassword123!"},
    )
    mgr_token = mgr_login.json()["access_token"]
    allowed = client.get(
        "/api/v1/auth/admin-check",
        headers={"Authorization": f"Bearer {mgr_token}"},
    )
    assert allowed.status_code == 200


def test_production_settings_reject_insecure_defaults() -> None:
    with pytest.raises(ValidationError):
        Settings(
            app_env="production",
            database_url="sqlite:///./prod.db",
            secret_key="change-me-in-local-env-minimum-32-chars",
        )

    with pytest.raises(ValidationError, match="https://"):
        Settings(
            app_env="production",
            database_url="postgresql+psycopg://u:p@localhost:5432/db",
            secret_key="x" * 40,
            ai_provider="gemini",
            gemini_api_key="test-key",
            redis_url="redis://localhost:6379/0",
            rate_limit_backend="redis",
            oidc_enabled=True,
            oidc_token_url="http://idp.example.com/token",
        )


def test_alembic_upgrade_and_downgrade(tmp_path) -> None:
    db_path = tmp_path / "alembic_test.db"
    env = {"DATABASE_URL": f"sqlite:///{db_path}", "APP_ENV": "test", "PATH": ""}
    import os

    full_env = {**os.environ, **env}
    up = subprocess.run(
        [sys.executable, "-m", "alembic", "upgrade", "head"],
        env=full_env,
        capture_output=True,
        text=True,
        check=False,
    )
    assert up.returncode == 0, up.stderr

    down = subprocess.run(
        [sys.executable, "-m", "alembic", "downgrade", "base"],
        env=full_env,
        capture_output=True,
        text=True,
        check=False,
    )
    assert down.returncode == 0, down.stderr
