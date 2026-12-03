"""Celery application configuration."""

from __future__ import annotations

from celery import Celery
from celery.schedules import crontab

from app.core.config import get_settings

settings = get_settings()

celery_app = Celery(
    "accessgrid",
    broker=settings.celery_broker_url,
    backend=settings.celery_result_backend,
    include=["app.workers.tasks"],
)

celery_app.conf.update(
    task_serializer="json",
    accept_content=["json"],
    result_serializer="json",
    timezone="UTC",
    enable_utc=True,
    task_track_started=True,
    task_time_limit=600,
    task_soft_time_limit=540,
    broker_connection_retry_on_startup=True,
    worker_prefetch_multiplier=1,
    beat_schedule_filename=settings.celery_beat_schedule_filename,
    beat_schedule={
        "dispatch-outbox-every-15-seconds": {
            "task": "app.workers.tasks.process_pending_outbox_task",
            "schedule": 15.0,
        },
    },
)
