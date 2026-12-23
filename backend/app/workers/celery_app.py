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
        },
        "evaluate-follow-up-reminders": {
            "task": "app.workers.tasks.evaluate_follow_up_reminders",
            "schedule": crontab(
                hour=settings.follow_up_cron_hour,
                minute=settings.follow_up_cron_minute,
            ),
        },
        "generate-weekly-report": {
            "task": "app.workers.tasks.generate_weekly_report",
            "schedule": crontab(
                day_of_week=settings.weekly_report_cron_day,
                hour=settings.weekly_report_cron_hour,
                minute=settings.weekly_report_cron_minute,
            ),
        },
        "run-saved-searches": {
            "task": "app.workers.tasks.run_saved_searches",
            "schedule": crontab(minute=settings.saved_search_cron_minute),
        },
    },
    imports=("app.workers.tasks",),
)
