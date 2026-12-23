import logging
from uuid import UUID

from app.modules.documents.service import execute_generation_run
from app.modules.jobs.analysis import execute_extraction_run
from app.modules.matching.service import execute_match_run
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
