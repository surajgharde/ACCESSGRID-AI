"""Task dispatch helpers.

Celery is the production path. Inline execution is an explicit development /
test mode so failures and statuses remain observable without a broker.
"""

from __future__ import annotations

import logging

from app.core.config import get_settings

logger = logging.getLogger(__name__)


async def dispatch_analysis_task(report_id, run_id) -> None:
    from app.services.reports import run_report_analysis

    settings = get_settings()
    if settings.task_dispatch == "celery":
        try:
            from app.workers.celery_app import celery_app

            celery_app.send_task(
                "app.workers.tasks.analyze_report_task", args=[str(report_id), str(run_id)]
            )
            return
        except Exception as exc:  # pragma: no cover - broker dependent
            logger.warning("celery_unavailable_for_analysis", extra={"error": str(exc)})
            if settings.is_production:
                await _record_analysis_dispatch_failure(report_id, run_id)
                return
    try:
        await run_report_analysis(report_id, run_id)
    except Exception as exc:  # noqa: BLE001
        # Failure state is persisted by run_report_analysis and must remain
        # visible and retryable; do not convert it into a silent success.
        logger.error("inline_analysis_failed", extra={"error": str(exc)[:500]})


async def dispatch_verification_task(verification_id) -> None:
    from app.services.verification import run_ai_verification

    settings = get_settings()
    if settings.task_dispatch == "celery":
        try:
            from app.workers.celery_app import celery_app

            celery_app.send_task(
                "app.workers.tasks.compare_verification_task", args=[str(verification_id)]
            )
            return
        except Exception as exc:  # pragma: no cover
            logger.warning("celery_unavailable_for_verification", extra={"error": str(exc)})
            if settings.is_production:
                await _record_verification_dispatch_failure(verification_id)
                return
    try:
        await run_ai_verification(verification_id)
    except Exception as exc:  # noqa: BLE001
        logger.error("inline_verification_failed", extra={"error": str(exc)[:500]})


async def _record_analysis_dispatch_failure(report_id, run_id) -> None:
    """Make a failed enqueue visible without running inference in the API process."""
    from datetime import datetime, timezone

    from app.db.session import get_session_factory
    from app.models.enums import AnalysisStatus, ReportStatus
    from app.models.reporting import AIAnalysisRun, Report
    from app.services.audit import record_audit

    async with get_session_factory()() as db:
        run = await db.get(AIAnalysisRun, run_id, with_for_update=True)
        report = await db.get(Report, report_id, with_for_update=True)
        # A broker timeout can occur after delivery. Do not overwrite an active worker.
        if run is None or report is None or run.status != AnalysisStatus.PENDING:
            return
        run.status = AnalysisStatus.FAILED
        run.finished_at = datetime.now(timezone.utc)
        run.error_code = "AI_DISPATCH_FAILED"
        run.error_message = "Analysis could not be queued. Please retry when the service is available."
        report.status = ReportStatus.AI_FAILED
        await record_audit(
            db, action="AI_ANALYSIS_DISPATCH_FAILED", entity_type="ai_analysis_run",
            entity_id=run.id, actor_user_id=report.citizen_id,
            after={"report_id": str(report.id), "error_code": run.error_code},
        )
        await db.commit()


async def _record_verification_dispatch_failure(verification_id) -> None:
    from app.db.session import get_session_factory
    from app.models.enums import VerificationOutcome
    from app.models.reporting import VerificationEvent

    async with get_session_factory()() as db:
        event = await db.get(VerificationEvent, verification_id, with_for_update=True)
        if event is None or event.outcome not in {
            VerificationOutcome.PENDING, VerificationOutcome.INSUFFICIENT_EVIDENCE,
        }:
            return
        # Preserve any completed advisory comparison after an ambiguous send failure.
        if event.ai_output and "error" not in event.ai_output:
            return
        event.ai_output = {
            "error": "AI comparison could not be queued. Please retry when the service is available.",
            "error_code": "AI_DISPATCH_FAILED",
            "notice": "No outcome was auto-certified. Human verification is still required.",
        }
        await db.commit()
