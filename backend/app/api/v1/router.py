"""API v1 router aggregation."""

from __future__ import annotations

from fastapi import APIRouter

from app.api.v1 import (
    admin,
    ai,
    analytics,
    auth,
    authority,
    government,
    government_submission,
    issues,
    knowledge,
    map as map_api,
    media,
    moderation,
    notifications,
    optimization,
    reports,
    routes,
    workflows,
)

api_router = APIRouter()
api_router.include_router(auth.router)
api_router.include_router(reports.router)
api_router.include_router(media.router)
api_router.include_router(issues.router)
api_router.include_router(government.router)
api_router.include_router(authority.router)
api_router.include_router(workflows.router)
api_router.include_router(optimization.router)
api_router.include_router(government_submission.router)
api_router.include_router(moderation.router)
api_router.include_router(admin.router)
api_router.include_router(knowledge.router)
api_router.include_router(ai.router)
api_router.include_router(map_api.router)
api_router.include_router(routes.router)
api_router.include_router(notifications.router)
api_router.include_router(analytics.router)
