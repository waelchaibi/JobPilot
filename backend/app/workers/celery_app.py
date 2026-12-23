from celery import Celery
from celery.schedules import crontab

from app.config import get_settings

settings = get_settings()

celery_app = Celery(
    "jobpilot",
    broker=settings.celery_broker_url,
    backend=settings.celery_result_backend,
)
celery_app.conf.update(
    task_always_eager=settings.celery_task_always_eager,
    task_eager_propagates=True,
    task_acks_late=True,
    task_reject_on_worker_lost=True,
    worker_prefetch_multiplier=1,
    task_time_limit=settings.celery_task_time_limit,
    task_soft_time_limit=settings.celery_task_soft_time_limit,
    timezone="UTC",
    enable_utc=True,
    broker_connection_retry_on_startup=True,
    beat_schedule={
        "discover-jobs-morning": {
            "task": "app.workers.tasks.discover_jobs",
            "schedule": crontab(
                hour=settings.discovery_cron_hour,
                minute=settings.discovery_cron_minute,
            ),
            "kwargs": {"trigger_type": "scheduled"},
        }
    },
    imports=("app.workers.tasks",),
)
