import logging
from uuid import UUID

from app.modules.analytics.service import generate_scheduled_weekly_report
from app.modules.applications.service import evaluate_follow_up_reminders as run_follow_up_reminders
from app.modules.applications.service import execute_interview_prep_run
from app.modules.documents.service import execute_generation_run
from app.modules.jobs.analysis import execute_extraction_run
from app.modules.matching.service import execute_match_run
from app.modules.search.orchestrator import execute_search_run, run_due_saved_searches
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


@celery_app.task(
    name="app.workers.tasks.execute_search",
    bind=True,
    acks_late=True,
    time_limit=900,
    soft_time_limit=840,
)
def execute_search(self, run_id: str) -> dict[str, str]:
    logger.info("Executing search run %s task_id=%s", run_id, getattr(self.request, "id", None))
    run = execute_search_run(UUID(run_id))
    return {"run_id": run_id, "status": run.status if run is not None else "missing"}


@celery_app.task(name="app.workers.tasks.run_saved_searches", bind=True, acks_late=True)
def run_saved_searches(self) -> dict[str, int]:
    logger.info("Running due saved searches task_id=%s", getattr(self.request, "id", None))
    return run_due_saved_searches()
