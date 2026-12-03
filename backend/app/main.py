"""ACCESSGRID AI FastAPI application."""

from __future__ import annotations

import logging
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.api.v1.router import api_router
from app.api.v1.health import router as health_router
from app.core.config import get_settings
from app.core.csrf import CSRFMiddleware
from app.core.errors import install_error_handlers
from app.core.logging import configure_logging
from app.core.middleware import RequestContextMiddleware
from app.db.session import dispose_engine, get_session_factory
from app.services.storage import get_storage
from app.core.redis import close_redis

logger = logging.getLogger(__name__)


@asynccontextmanager
async def lifespan(app: FastAPI):
    settings = get_settings()
    configure_logging(settings.log_level)
    logger.info(
        "application_starting",
        extra={"environment": settings.environment, "version": settings.app_version},
    )
    # Startup dependency preparation must not prevent liveness; /ready reports
    # degraded dependencies explicitly.
    try:
        from app.services.auth import bootstrap_roles

        factory = get_session_factory()
        async with factory() as db:
            await bootstrap_roles(db)
    except Exception as exc:  # pragma: no cover - environment dependent
        logger.warning("role_bootstrap_failed", extra={"error": str(exc)})
    try:
        await get_storage().ensure_buckets()
    except Exception as exc:  # pragma: no cover
        logger.warning("storage_bootstrap_failed", extra={"error": str(exc)})
    yield
    await dispose_engine()
    await close_redis()
    logger.info("application_stopped")


def create_app() -> FastAPI:
    settings = get_settings()
    app = FastAPI(
        title="ACCESSGRID AI",
        description=(
            "Civic infrastructure intelligence platform for multimodal reporting, "
            "geospatial civic maps, accessible pedestrian routing and municipal workflows."
        ),
        version=settings.app_version,
        lifespan=lifespan,
        docs_url="/docs",
        redoc_url="/redoc",
        openapi_url="/openapi.json",
    )
    install_error_handlers(app)
    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_origins,
        allow_credentials=True,
        allow_methods=["GET", "POST", "PUT", "PATCH", "DELETE", "OPTIONS"],
        allow_headers=["Content-Type", "Authorization", "X-CSRF-Token", "X-Request-ID"],
        expose_headers=["X-Request-ID"],
    )
    app.add_middleware(CSRFMiddleware)
    app.add_middleware(RequestContextMiddleware)

    app.include_router(health_router)
    app.include_router(api_router, prefix=settings.api_v1_prefix)

    @app.get("/", include_in_schema=False)
    async def root() -> dict:
        return {
            "name": settings.app_name,
            "version": settings.app_version,
            "docs": "/docs",
            "api": settings.api_v1_prefix,
        }

    return app


app = create_app()
