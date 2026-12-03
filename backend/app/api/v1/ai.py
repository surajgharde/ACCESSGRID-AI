"""AI gateway status and analysis-run inspection."""

from __future__ import annotations

import uuid

from fastapi import APIRouter, Depends, Query
from sqlalchemy.ext.asyncio import AsyncSession

from app.ai.client import GeminiGateway
from app.core.config import get_settings
from app.core.deps import Principal, require_platform_admin, require_staff
from app.core.errors import NotFoundError
from app.db.session import get_db
from app.models.reporting import AIAnalysisRun
from app.schemas.reports import AnalysisRunOut
from app.services.reports import get_report_with_access

router = APIRouter(prefix="/ai", tags=["AI gateway"])


@router.get("/status")
async def ai_status(
    probe: bool = Query(False, description="Run a live connectivity check (platform admin only)"),
    principal: Principal = Depends(require_staff),
    db: AsyncSession = Depends(get_db),
) -> dict:
    settings = get_settings()
    payload = {
        "mode": settings.ai_mode,
        "multimodal_model": settings.gemini_multimodal_model,
        "embedding_model": settings.gemini_embedding_model,
        "embedding_dimensions": settings.gemini_embedding_dimensions,
        "request_timeout_seconds": settings.ai_request_timeout_seconds,
        "max_retries": settings.ai_max_retries,
        "credentials_configured": bool(settings.gemini_api_key),
        "note": (
            "Test/demo modes use deterministic fixtures and are labelled as such. "
            "Real failures are never replaced with fake output."
        ),
    }
    if probe:
        if not principal.is_platform_admin:
            payload["probe"] = {"checked": False, "reason": "platform admin required"}
        else:
            payload["probe"] = await GeminiGateway(settings).connectivity_check()
    return payload


@router.get("/runs/{run_id}")
async def get_analysis_run(
    run_id: uuid.UUID,
    principal: Principal = Depends(require_staff),
    db: AsyncSession = Depends(get_db),
) -> dict:
    run = await db.get(AIAnalysisRun, run_id)
    if run is None:
        raise NotFoundError("Analysis run not found")
    report = await get_report_with_access(db, run.report_id, principal)
    return {
        "run": AnalysisRunOut.model_validate(run).model_dump(mode="json"),
        "report_id": str(report.id),
        "structured_output": run.structured_output,
        "error": (
            {"code": run.error_code, "message": run.error_message}
            if run.status.value == "FAILED"
            else None
        ),
    }
