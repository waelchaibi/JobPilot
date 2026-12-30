import logging
from uuid import UUID

from celery.exceptions import SoftTimeLimitExceeded
from celery.signals import task_failure, worker_process_init, worker_ready

from app.core.db import SessionLocal
from app.modules.analytics.service import generate_scheduled_weekly_report
from app.modules.applications.service import evaluate_follow_up_reminders as run_follow_up_reminders
from app.modules.applications.service import execute_interview_prep_run
from app.modules.documents.service import execute_generation_run
from app.modules.execution.browser_service import (
    confirm_browser_login,
    open_browser_url,
    recover_interrupted_work,
    restart_browser,
    start_browser,
    stop_browser,
)
from app.modules.execution.service import execute_execution_run
from app.modules.jobs.analysis import execute_extraction_run
from app.modules.matching.service import execute_match_run
from app.modules.preparation.service import execute_preparation_run
from app.modules.search.orchestrator import (
    execute_search_run,
    fail_interrupted_search_run,
    run_due_saved_searches,
)
from app.modules.sources.discovery import discover_enabled_sources
from app.workers.celery_app import celery_app

logger = logging.getLogger(__name__)


@celery_app.task(
    name="app.workers.tasks.discover_jobs",
    bind=True,
    acks_late=True,
    autoretry_for=(),
)
def discover_jobs(self, trigger_type: str = "scheduled") -> dict[str, object]:
    task_id = getattr(self.request, "id", None)
    logger.info("Starting discovery trigger_type=%s task_id=%s", trigger_type, task_id)
    run_ids = discover_enabled_sources(trigger_type=trigger_type, celery_task_id=task_id)
    logger.info("Discovery finished with %s source fetch runs", len(run_ids))
    return {"trigger_type": trigger_type, "fetch_run_ids": [str(item) for item in run_ids]}


@celery_app.task(name="app.workers.tasks.execute_extraction", bind=True, acks_late=True)
def execute_extraction(self, run_id: str) -> None:
    logger.info("Executing extraction run %s task_id=%s", run_id, getattr(self.request, "id", None))
    execute_extraction_run(UUID(run_id))


@celery_app.task(name="app.workers.tasks.execute_match_recalculation", bind=True, acks_late=True)
def execute_match_recalculation(self, run_id: str) -> None:
    logger.info("Executing match run %s task_id=%s", run_id, getattr(self.request, "id", None))
    execute_match_run(UUID(run_id))


@celery_app.task(name="app.workers.tasks.execute_generation", bind=True, acks_late=True)
def execute_generation(self, run_id: str) -> None:
    logger.info("Executing generation run %s task_id=%s", run_id, getattr(self.request, "id", None))
    execute_generation_run(UUID(run_id))


@celery_app.task(name="app.workers.tasks.execute_preparation", bind=True, acks_late=True)
def execute_preparation(self, run_id: str) -> None:
    logger.info(
        "Executing preparation run %s task_id=%s", run_id, getattr(self.request, "id", None)
    )
    execute_preparation_run(UUID(run_id))


@celery_app.task(
    name="app.workers.tasks.execute_application_execution",
    bind=True,
    acks_late=True,
    autoretry_for=(),
)
def execute_application_execution(self, run_id: str) -> None:
    logger.info(
        "Executing application execution run %s task_id=%s",
        run_id,
        getattr(self.request, "id", None),
    )
    execute_execution_run(UUID(run_id))


@celery_app.task(name="app.workers.tasks.execute_interview_prep", bind=True, acks_late=True)
def execute_interview_prep(self, run_id: str) -> None:
    logger.info(
        "Executing interview prep run %s task_id=%s", run_id, getattr(self.request, "id", None)
    )
    execute_interview_prep_run(UUID(run_id))


@celery_app.task(name="app.workers.tasks.evaluate_follow_up_reminders", bind=True, acks_late=True)
def evaluate_follow_up_reminders(self) -> dict[str, int]:
    logger.info("Evaluating follow-up reminders task_id=%s", getattr(self.request, "id", None))
    return run_follow_up_reminders()


@celery_app.task(name="app.workers.tasks.generate_weekly_report", bind=True, acks_late=True)
def generate_weekly_report(self) -> dict[str, str]:
    logger.info("Generating weekly report task_id=%s", getattr(self.request, "id", None))
    report_id = generate_scheduled_weekly_report()
    return {"report_id": report_id}


# Live analysis of up to SEARCH_MAX_JOBS_TO_ANALYZE listings can exceed the
# previous 900s hard limit when each listing needs a local model extraction.
SEARCH_TASK_TIME_LIMIT = 3600
SEARCH_TASK_SOFT_TIME_LIMIT = 3540


@celery_app.task(
    name="app.workers.tasks.execute_search",
    bind=True,
    acks_late=True,
    time_limit=SEARCH_TASK_TIME_LIMIT,
    soft_time_limit=SEARCH_TASK_SOFT_TIME_LIMIT,
)
def execute_search(self, run_id: str) -> dict[str, str]:
    logger.info("Executing search run %s task_id=%s", run_id, getattr(self.request, "id", None))
    try:
        run = execute_search_run(UUID(run_id))
    except SoftTimeLimitExceeded:
        fail_interrupted_search_run(
            UUID(run_id),
            "The search stopped because the worker soft time limit was reached.",
        )
        raise
    return {"run_id": run_id, "status": run.status if run is not None else "missing"}


@task_failure.connect
def mark_search_failed_after_worker_stop(
    sender=None,
    task_id=None,
    exception=None,
    args=None,
    kwargs=None,
    **_extra,
) -> None:
    task_name = getattr(sender, "name", None)
    if task_name != "app.workers.tasks.execute_search":
        return
    run_id = None
    if args:
        run_id = args[0]
    elif kwargs:
        run_id = kwargs.get("run_id")
    if not run_id:
        return
    fail_interrupted_search_run(
        UUID(str(run_id)),
        "The search stopped because the worker ended before the run finished.",
    )


@celery_app.task(name="app.workers.tasks.run_saved_searches", bind=True, acks_late=True)
def run_saved_searches(self) -> dict[str, int]:
    logger.info("Running due saved searches task_id=%s", getattr(self.request, "id", None))
    return run_due_saved_searches()


@celery_app.task(name="app.workers.tasks.execute_browser_command", bind=True, acks_late=True)
def execute_browser_command(self, action: str, url: str | None = None) -> dict:
    logger.info(
        "Executing browser command %s task_id=%s", action, getattr(self.request, "id", None)
    )
    db = SessionLocal()
    try:
        if action == "start":
            return start_browser(db)
        if action == "stop":
            return stop_browser(db)
        if action == "restart":
            return restart_browser(db)
        if action == "open":
            return open_browser_url(db, url or "")
        if action == "confirm_login":
            return confirm_browser_login(db)
        raise ValueError(f"Unknown browser command {action}")
    finally:
        db.close()


@worker_process_init.connect
def start_playwright_after_worker_fork(**_kwargs) -> None:
    from app.modules.execution.browser import prepare_browser_runtime

    prepare_browser_runtime()


@worker_ready.connect
def recover_execution_after_worker_start(**_kwargs) -> None:
    db = SessionLocal()
    try:
        recover_interrupted_work(db)
    finally:
        db.close()
