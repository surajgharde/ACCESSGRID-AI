"""Celery tasks. Each task opens its own async database session."""

from __future__ import annotations

import asyncio
import logging

from app.workers.celery_app import celery_app

logger = logging.getLogger(__name__)


def _run(coro):
    """Run an async task on a fresh loop and dispose loop-bound pools.

    Celery processes execute multiple tasks sequentially. An asyncpg pool and
    Redis client created in one asyncio loop must not be reused by another.
    """
    from app.core.redis import close_redis
    from app.db.session import dispose_engine

    async def runner():
        try:
            return await coro
        finally:
            await dispose_engine()
            await close_redis()

    return asyncio.run(runner())


@celery_app.task(name="app.workers.tasks.analyze_report_task", bind=True, max_retries=0)
def analyze_report_task(self, report_id: str, run_id: str) -> dict:
    from app.services.reports import run_report_analysis

    try:
        run = _run(run_report_analysis(__import__("uuid").UUID(report_id), __import__("uuid").UUID(run_id)))
        return {"status": run.status.value, "run_id": str(run.id)}
    except Exception:
        logger.exception("celery_analysis_task_failed")
        raise


@celery_app.task(name="app.workers.tasks.process_outbox_event_task", bind=True, max_retries=3)
def process_outbox_event_task(self, event_id: str) -> dict:
    from app.services.outbox import dispatch_outbox_event

    try:
        processed = _run(dispatch_outbox_event(__import__("uuid").UUID(event_id)))
        return {"processed": processed}
    except Exception as exc:  # pragma: no cover
        logger.exception("celery_outbox_task_failed")
        raise self.retry(exc=exc, countdown=min(60, 5 * (self.request.retries + 1)))


@celery_app.task(name="app.workers.tasks.process_pending_outbox_task")
def process_pending_outbox_task() -> dict:
    from app.services.outbox import process_pending_outbox

    processed = _run(process_pending_outbox())
    return {"processed": processed}


@celery_app.task(name="app.workers.tasks.compare_verification_task", bind=True, max_retries=0)
def compare_verification_task(self, verification_id: str) -> dict:
    from app.services.verification import run_ai_verification

    try:
        event = _run(run_ai_verification(__import__("uuid").UUID(verification_id)))
        return {"verification_id": str(event.id), "outcome": event.outcome.value}
    except Exception:
        logger.exception("celery_verification_task_failed")
        raise
