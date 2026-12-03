"""Application configuration.

All runtime configuration is environment-driven. No secret has a usable
production default; the development defaults exist only so the stack can be
booted locally with the documented compose file.
"""

from __future__ import annotations

import os
from functools import lru_cache
from pathlib import Path
from typing import Literal

from pydantic import Field, field_validator, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

BACKEND_DIR = Path(__file__).resolve().parents[2]
REPO_ROOT = BACKEND_DIR.parent

Environment = Literal["development", "test", "production"]
AIMode = Literal["real", "test", "demo", "disabled"]
TaskDispatch = Literal["celery", "inline"]
StorageBackend = Literal["minio", "memory"]


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=(REPO_ROOT / ".env", BACKEND_DIR / ".env"),
        env_file_encoding="utf-8",
        case_sensitive=False,
        extra="ignore",
    )

    # ------------------------------------------------------------------ app
    app_name: str = "ACCESSGRID AI API"
    app_version: str = "0.5.0"
    environment: Environment = "development"
    debug: bool = False
    api_v1_prefix: str = "/api/v1"
    public_base_url: str = "http://localhost:8000"
    frontend_base_url: str = "http://localhost:5173"
    allowed_origins: str = "http://localhost:5173,http://localhost:3000"
    trust_proxy_headers: bool = False
    request_id_header: str = "X-Request-ID"

    # ------------------------------------------------------------- security
    secret_key: str = "dev-only-insecure-secret-change-me"
    session_cookie_name: str = "accessgrid_session"
    csrf_cookie_name: str = "accessgrid_csrf"
    csrf_header_name: str = "X-CSRF-Token"
    cookie_secure: bool = False
    cookie_domain: str | None = None
    session_ttl_hours: int = 24 * 7
    session_idle_timeout_minutes: int = 60
    password_min_length: int = 10
    auth_rate_limit_per_minute: int = 10
    general_rate_limit_per_minute: int = 120
    demo_password: str | None = None

    # ------------------------------------------------------------- database
    database_url: str = (
        "postgresql+asyncpg://accessgrid:accessgrid@localhost:5432/accessgrid"
    )
    test_database_url: str | None = None
    db_pool_size: int = 10
    db_max_overflow: int = 20
    db_echo: bool = False

    # ---------------------------------------------------------------- redis
    redis_url: str = "redis://localhost:6379/0"
    redis_enabled: bool = True

    # ---------------------------------------------------------------- celery
    celery_broker_url: str = "redis://localhost:6379/1"
    celery_result_backend: str = "redis://localhost:6379/2"
    celery_beat_schedule_filename: str = "/tmp/celerybeat-schedule"
    task_dispatch: TaskDispatch = "celery"
    celery_task_always_eager: bool = False

    # --------------------------------------------------------------- storage
    storage_backend: StorageBackend = "minio"
    s3_endpoint_url: str = "http://localhost:9000"
    s3_access_key_id: str = "accessgrid"
    s3_secret_access_key: str = "accessgrid-minio-dev"
    s3_bucket: str = "accessgrid-private"
    s3_public_bucket: str = "accessgrid-public"
    s3_region: str = "us-east-1"
    s3_use_ssl: bool = False
    s3_public_endpoint_url: str | None = None
    presigned_url_ttl_seconds: int = 900
    max_upload_mb: int = 25
    allowed_image_types: str = "image/jpeg,image/png,image/webp,image/heic"
    allowed_video_types: str = "video/mp4,video/quicktime,video/webm"
    allowed_audio_types: str = (
        "audio/mpeg,audio/wav,audio/x-wav,audio/ogg,audio/mp4,audio/webm"
    )

    # ------------------------------------------------------------------- ai
    ai_mode: AIMode = "disabled"
    gemini_api_key: str | None = None
    gemini_multimodal_model: str = "gemini-2.5-flash"
    gemini_embedding_model: str = "gemini-embedding-001"
    gemini_embedding_dimensions: int = 768
    ai_request_timeout_seconds: int = 60
    ai_max_retries: int = 2
    ai_retry_base_seconds: float = 1.0
    ai_max_media_files: int = 4

    # Public mapping configuration (never use a Mapbox secret token here).
    mapbox_public_token: str | None = None
    map_satellite_enabled: bool = True

    @field_validator("mapbox_public_token")
    @classmethod
    def _public_mapbox_token(cls, value: str | None) -> str | None:
        value = value.strip() if value else None
        if value and not value.startswith("pk."):
            raise ValueError("MAPBOX_PUBLIC_TOKEN must be a public pk. token")
        return value

    # --------------------------------------------------------------- geo/osm
    default_city_code: str = "PUNE"
    osm_pilot_bbox: str = "73.78,18.46,73.90,18.56"
    osm_network_type: str = "walk"
    routing_sample_origin_limit: int = 40
    routing_max_snap_meters: float = 1500.0

    # ----------------------------------------------------------- prioritizer
    priority_weights: str = (
        "severity=28,hazard=12,confirmations=12,age=10,accessibility=20,"
        "recurrence=8,sla=5,verification=5"
    )

    # --------------------------------------------------------------- seeding
    seed_demo_data: bool = False
    seed_officer_email: str = "officer@demo.example.com"
    seed_admin_email: str = "admin@demo.example.com"
    seed_platform_admin_email: str = "platform@demo.example.com"
    seed_citizen_email: str = "citizen@demo.example.com"

    # -------------------------------------------------------------- workflows
    default_sla_days: int = 7
    government_external_adapter_enabled: bool = False
    government_external_adapter_url: str | None = None
    government_external_adapter_token: str | None = None
    government_external_adapter_contract: str = "generic-v1"
    repair_plan_exact_candidate_limit: int = 8

    # ------------------------------------------------------------------ misc
    log_level: str = "INFO"
    max_page_size: int = 100
    default_page_size: int = 20
    outbox_batch_size: int = 50

    @field_validator("allowed_origins")
    @classmethod
    def _validate_origins(cls, value: str) -> str:
        if not value.strip():
            raise ValueError("ALLOWED_ORIGINS must contain at least one origin")
        return value

    @property
    def cors_origins(self) -> list[str]:
        return [origin.strip() for origin in self.allowed_origins.split(",") if origin.strip()]

    @property
    def allowed_image_mimes(self) -> set[str]:
        return {m.strip().lower() for m in self.allowed_image_types.split(",") if m.strip()}

    @property
    def allowed_video_mimes(self) -> set[str]:
        return {m.strip().lower() for m in self.allowed_video_types.split(",") if m.strip()}

    @property
    def allowed_audio_mimes(self) -> set[str]:
        return {m.strip().lower() for m in self.allowed_audio_types.split(",") if m.strip()}

    @property
    def priority_weight_map(self) -> dict[str, float]:
        weights: dict[str, float] = {}
        for item in self.priority_weights.split(","):
            if "=" not in item:
                continue
            key, raw = item.split("=", 1)
            weights[key.strip()] = float(raw)
        return weights

    @property
    def is_production(self) -> bool:
        return self.environment == "production"

    @model_validator(mode="after")
    def _test_database_isolation(self) -> "Settings":
        if self.environment == "test":
            from sqlalchemy.engine import make_url

            target = self.test_database_url or self.database_url
            url = make_url(target)
            if url.get_backend_name() != "postgresql" or not (url.database or "").endswith("_test"):
                raise ValueError("Test mode requires a dedicated PostgreSQL database ending in _test")
            self.database_url = target
        return self

    @model_validator(mode="after")
    def _production_safety_checks(self) -> "Settings":
        if self.environment == "production":
            if self.secret_key.startswith("dev-only"):
                raise ValueError("SECRET_KEY must be set to a strong value in production")
            if self.cookie_secure is False:
                raise ValueError("COOKIE_SECURE must be true in production")
            if self.ai_mode == "test":
                raise ValueError("AI_MODE=test is not allowed in production")
            if self.ai_mode == "demo":
                raise ValueError("AI_MODE=demo is not allowed in production")
            if self.storage_backend == "memory":
                raise ValueError("STORAGE_BACKEND=memory is not allowed in production")
        if self.ai_mode == "real" and not self.gemini_api_key:
            # Fail fast: real mode without a key is a configuration error.
            raise ValueError("AI_MODE=real requires GEMINI_API_KEY")
        return self

    @property
    def test_mode(self) -> bool:
        return self.environment == "test"

    def dsn_without_password(self) -> str:
        """Safe DSN representation for logs and readiness output."""
        from sqlalchemy.engine import make_url

        try:
            return make_url(self.database_url).render_as_string(hide_password=True)
        except Exception:
            return "<unparsable database url>"


@lru_cache
def get_settings() -> Settings:
    # Settings are cached for process lifetime. Tests clear the cache after
    # setting environment variables.
    return Settings()


def reset_settings_cache() -> None:
    get_settings.cache_clear()


def running_under_pytest() -> bool:
    return "PYTEST_CURRENT_TEST" in os.environ
