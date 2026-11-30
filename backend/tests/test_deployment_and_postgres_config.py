"""Tests for PostgreSQL engine config, production validation, Alembic PostgreSQL DDL, and readiness probes."""

import os
import subprocess
import sys

from fastapi.testclient import TestClient
from pydantic import ValidationError
import pytest

from app.core.config import Settings, get_settings
from app.core.database import build_engine


def test_production_settings_validation_and_valid_postgres_config() -> None:
    # Rejects local deterministic AI in production
    with pytest.raises(ValidationError):
        Settings(
            app_env="production",
            database_url="postgresql+psycopg://user:pass@postgres:5432/cargoflow",
            secret_key="x" * 40,
            ai_provider="local",
            redis_url="redis://redis:6379/0",
        )

    # Rejects demo mode in production
    with pytest.raises(ValidationError):
        Settings(
            app_env="production",
            database_url="postgresql+psycopg://user:pass@postgres:5432/cargoflow",
            secret_key="x" * 40,
            ai_provider="gemini",
            gemini_api_key="test-key-value",
            redis_url="redis://redis:6379/0",
            demo_mode=True,
        )

    # Rejects missing GEMINI_API_KEY when Gemini is primary
    with pytest.raises(ValidationError):
        Settings(
            app_env="production",
            database_url="postgresql+psycopg://user:pass@postgres:5432/cargoflow",
            secret_key="x" * 40,
            ai_provider="gemini",
            gemini_api_key="",
            redis_url="redis://redis:6379/0",
        )

    # Rejects missing Redis in production when required
    with pytest.raises(ValidationError):
        Settings(
            app_env="production",
            database_url="postgresql+psycopg://user:pass@postgres:5432/cargoflow",
            secret_key="x" * 40,
            ai_provider="gemini",
            gemini_api_key="test-key-value",
            redis_url="",
        )

    valid = Settings(
        app_env="production",
        database_url="postgresql+psycopg://user:pass@postgres:5432/cargoflow",
        secret_key="prod-secret-value-not-a-placeholder-32chars!",
        ai_provider="gemini",
        gemini_api_key="test-key-value",
        redis_url="redis://redis:6379/0",
    )
    assert valid.effective_rate_limit_backend == "redis"


def test_postgres_engine_pooling_and_alembic_postgres_ddl() -> None:
    pg_engine = build_engine("postgresql+psycopg://cargoflow:secret@localhost:5432/cargoflow")
    assert pg_engine.dialect.name == "postgresql"
    assert pg_engine.pool.size() == get_settings().db_pool_size

    # Verify Alembic compiles clean PostgreSQL SQL DDL offline
    env = {
        **os.environ,
        "DATABASE_URL": "postgresql+psycopg://cargoflow:secret@localhost:5432/cargoflow",
        "APP_ENV": "test",
    }
    proc = subprocess.run(
        [sys.executable, "-m", "alembic", "upgrade", "head", "--sql"],
        env=env,
        capture_output=True,
        text=True,
        check=False,
    )
    assert proc.returncode == 0, proc.stderr
    assert "CREATE TABLE organizations" in proc.stdout
    assert "CREATE TABLE workflows" in proc.stdout


def test_readiness_endpoint_reports_503_when_required_redis_unavailable(
    client: TestClient,
    monkeypatch,
) -> None:
    ok_resp = client.get("/api/v1/ready")
    assert ok_resp.status_code == 200
    assert ok_resp.json()["ready"] is True

    monkeypatch.setenv("RATE_LIMIT_BACKEND", "redis")
    monkeypatch.setenv("REDIS_URL", "redis://127.0.0.1:6399/9")
    monkeypatch.setenv("REDIS_SOCKET_TIMEOUT_SECONDS", "0.2")
    get_settings.cache_clear()
    try:
        fail_resp = client.get("/api/v1/ready")
        assert fail_resp.status_code == 503
        body = fail_resp.json()
        assert body["ready"] is False
        assert body["checks"]["redis"] == "error"
    finally:
        get_settings.cache_clear()
