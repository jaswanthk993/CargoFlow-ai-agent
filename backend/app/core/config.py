"""Application configuration loaded from environment variables."""

from functools import lru_cache
from typing import Literal

from pydantic import Field, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Typed application settings for CargoFlow AI."""

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        case_sensitive=False,
        extra="ignore",
    )

    app_env: Literal["development", "test", "production"] = "development"
    app_name: str = "CargoFlow AI"
    api_v1_prefix: str = "/api/v1"
    log_level: str = "INFO"

    # Database
    database_url: str = Field(
        default="sqlite:///./cargoflow_dev.db",
        description="SQLAlchemy database URL. Use PostgreSQL in staging/production.",
    )
    db_pool_size: int = 10
    db_max_overflow: int = 20
    db_pool_recycle: int = 1800

    # Auth & Security
    secret_key: str = "dev-only-insecure-secret-key-change-me-32chars"
    access_token_expire_minutes: int = 480
    jwt_algorithm: str = "HS256"
    demo_mode: bool = False

    # AI Provider selection:
    # - "gemini": Google Gemini API (primary production provider)
    # - "local": Offline deterministic + RapidOCR (dev/test/demo only)
    # - "ollama": Local Ollama LLM server (http://127.0.0.1:11434)
    # - "local_openai": Local OpenAI-compatible server (llama.cpp server, LM Studio, LocalAI)
    # - "mock": Alias for "local" (test compatibility)
    ai_provider: Literal["local", "ollama", "local_openai", "gemini", "mock"] = "local"
    ai_fallback_provider: Literal["none", "ollama", "local_openai"] = "none"
    ai_request_timeout_seconds: float = 30.0
    ai_max_retries: int = 3

    ollama_base_url: str = "http://127.0.0.1:11434"
    ollama_model: str = "qwen2.5:7b"

    local_ai_base_url: str = "http://127.0.0.1:8080/v1"
    local_ai_model: str = "local-model"
    local_ai_api_key: str = "local"

    gemini_api_key: str = ""
    gemini_model: str = "gemini-2.5-flash"

    # Redis & Rate Limiting
    redis_url: str = ""
    redis_socket_timeout_seconds: float = 2.0
    rate_limit_backend: Literal["auto", "memory", "redis"] = "auto"
    require_redis_in_production: bool = True
    rate_limit_fail_closed: bool = True
    login_rate_limit_per_minute: int = 20

    # Object Storage
    storage_backend: Literal["local", "s3"] = "local"
    local_storage_path: str = "./storage_data"
    s3_endpoint_url: str = ""
    s3_bucket_name: str = ""
    s3_access_key_id: str = ""
    s3_secret_access_key: str = ""
    s3_region: str = "us-east-1"
    s3_use_ssl: bool = True
    s3_key_prefix: str = "documents"

    # Upload & Malware Security
    max_upload_size_mb: int = 25
    max_pdf_pages: int = 25
    max_image_pixels: int = 25_000_000
    malware_scan_enabled: bool = False
    malware_scan_fail_closed: bool = True
    clamav_host: str = "clamav"
    clamav_port: int = 3310
    clamav_timeout_seconds: float = 10.0

    # Background Worker
    worker_execution_mode: Literal["inline", "async"] = "inline"
    worker_queue_key: str = "cargoflow:jobs"
    worker_heartbeat_key: str = "cargoflow:worker:heartbeat"
    worker_poll_timeout_seconds: int = 2
    worker_max_retries: int = 3
    worker_backoff_base_seconds: int = 5

    # Email / SMTP Delivery (Phase 3)
    email_provider: Literal["local", "smtp"] = "local"
    smtp_host: str = ""
    smtp_port: int = 587
    smtp_user: str = ""
    smtp_password: str = ""
    smtp_from_email: str = "noreply@cargoflow.local"
    smtp_use_tls: bool = True

    # Enterprise Identity / OIDC SSO (Phase 3)
    oidc_enabled: bool = False
    oidc_provider_name: str = "Enterprise SSO"
    oidc_client_id: str = ""
    oidc_client_secret: str = ""
    oidc_authorize_url: str = ""
    oidc_token_url: str = ""
    oidc_userinfo_url: str = ""
    oidc_redirect_uri: str = ""

    cors_origins: str = "http://localhost:5173,http://127.0.0.1:5173"

    @model_validator(mode="after")
    def validate_production_secrets(self) -> "Settings":
        """Reject insecure defaults and forbidden dev shortcuts in production."""
        if self.app_env == "production":
            lowered_key = self.secret_key.lower()
            if "change-me" in lowered_key or "replace-with" in lowered_key or len(self.secret_key) < 32:
                raise ValueError("SECRET_KEY must be set to a strong 32+ char secret in production.")
            if self.database_url.startswith("sqlite"):
                raise ValueError("PostgreSQL DATABASE_URL is required in production.")
            if self.demo_mode:
                raise ValueError("DEMO_MODE cannot be enabled in production.")
            if self.ai_provider in {"local", "mock"}:
                raise ValueError(
                    "Production mode requires an explicit AI_PROVIDER (gemini, ollama, or local_openai)."
                )
            if self.ai_provider == "gemini" and not self.gemini_api_key.strip():
                raise ValueError("GEMINI_API_KEY is required when AI_PROVIDER=gemini in production.")
            if self.require_redis_in_production and (
                self.rate_limit_backend == "memory" or not self.redis_url.strip()
            ):
                raise ValueError("Production mode requires Redis-backed rate limiting and REDIS_URL.")
            if "*" in self.cors_origins_list:
                raise ValueError("Wildcard CORS_ORIGINS='*' is not permitted in production.")
            if self.oidc_enabled:
                for label, url in (
                    ("OIDC_AUTHORIZE_URL", self.oidc_authorize_url),
                    ("OIDC_TOKEN_URL", self.oidc_token_url),
                    ("OIDC_USERINFO_URL", self.oidc_userinfo_url),
                    ("OIDC_REDIRECT_URI", self.oidc_redirect_uri),
                ):
                    if url.strip() and not url.strip().startswith("https://"):
                        raise ValueError(f"{label} must use https:// in production.")
        if self.storage_backend == "s3" and not self.s3_bucket_name.strip():
            raise ValueError("S3_BUCKET_NAME is required when STORAGE_BACKEND=s3.")
        return self

    @property
    def cors_origins_list(self) -> list[str]:
        """Return parsed list of allowed CORS origins."""
        return [origin.strip() for origin in self.cors_origins.split(",") if origin.strip()]

    @property
    def effective_rate_limit_backend(self) -> Literal["memory", "redis"]:
        """Resolve effective rate limiter backend based on environment and config."""
        if self.rate_limit_backend in {"memory", "redis"}:
            return self.rate_limit_backend
        if self.app_env == "production" or self.redis_url.strip():
            return "redis"
        return "memory"


@lru_cache
def get_settings() -> Settings:
    """Return cached application settings instance."""
    return Settings()
