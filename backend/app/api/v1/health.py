"""Liveness and readiness endpoints."""

from __future__ import annotations

import logging
import time

from fastapi import APIRouter, Response, status
from sqlalchemy import text

from app.core.config import get_settings
from app.core.redis import ping_redis
from app.db.session import get_engine
from app.services.storage import get_storage

logger = logging.getLogger(__name__)
router = APIRouter(tags=["health"])


@router.get("/health", summary="Liveness probe")
async def health() -> dict:
    settings = get_settings()
    return {
        "status": "ok",
        "service": settings.app_name,
        "version": settings.app_version,
        "environment": settings.environment,
    }


@router.get("/ready", summary="Readiness probe with dependency checks")
async def ready(response: Response) -> dict:
    settings = get_settings()
    checks: dict[str, dict] = {}
    started = time.perf_counter()

    try:
        engine = get_engine()
        async with engine.connect() as connection:
            await connection.execute(text("SELECT 1"))
            extensions = (
                await connection.execute(
                    text(
                        "SELECT extname FROM pg_extension WHERE extname IN ('postgis','vector')"
                    )
                )
            ).scalars().all()
        checks["database"] = {
            "ok": True,
            "extensions": sorted(extensions),
        }
    except Exception as exc:  # pragma: no cover - depends on running services
        logger.warning("readiness_database_failed", extra={"error": str(exc)})
        checks["database"] = {"ok": False, "error": "database unavailable"}

    redis_ok = await ping_redis()
    checks["redis"] = {"ok": redis_ok, "required": False}

    try:
        storage_ok = await get_storage().health_check()
    except Exception:
        storage_ok = False
    checks["storage"] = {"ok": storage_ok, "backend": settings.storage_backend}

    ai_configured = settings.ai_mode != "real" or bool(settings.gemini_api_key)
    checks["ai"] = {
        "ok": ai_configured,
        "mode": settings.ai_mode,
        "model": settings.gemini_multimodal_model if settings.ai_mode == "real" else None,
        "note": "Connectivity is checked by the AI status endpoint, not the readiness probe.",
    }

    critical_ok = checks["database"]["ok"] and checks["storage"]["ok"] and ai_configured
    if settings.is_production:
        critical_ok = critical_ok and redis_ok
        checks["redis"]["required"] = True
    overall = "ok" if critical_ok else "degraded"
    if not critical_ok:
        response.status_code = status.HTTP_503_SERVICE_UNAVAILABLE
    return {
        "status": overall,
        "service": settings.app_name,
        "version": settings.app_version,
        "environment": settings.environment,
        "checks": checks,
        "duration_ms": round((time.perf_counter() - started) * 1000, 2),
    }
