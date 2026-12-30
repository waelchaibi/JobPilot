from uuid import UUID

from app.config import get_settings
from app.core.errors import AppError
from app.workers.tasks import (
    discover_jobs,
    execute_application_execution,
    execute_browser_command,
    execute_extraction,
    execute_generation,
    execute_interview_prep,
    execute_match_recalculation,
    execute_preparation,
    execute_search,
)


def _enqueue(task, *args) -> str | None:
    try:
        result = task.delay(*args)
    except Exception as exc:
        raise AppError(
            503,
            "WORKER_UNAVAILABLE",
            "Background work could not be queued.",
        ) from exc
    return getattr(result, "id", None)


def enqueue_extraction(run_id: UUID) -> str | None:
    return _enqueue(execute_extraction, str(run_id))


def enqueue_match_recalculation(run_id: UUID) -> str | None:
    return _enqueue(execute_match_recalculation, str(run_id))


def enqueue_generation(run_id: UUID) -> str | None:
    return _enqueue(execute_generation, str(run_id))


def enqueue_preparation(run_id: UUID) -> str | None:
    return _enqueue(execute_preparation, str(run_id))


def enqueue_execution(run_id: UUID) -> str | None:
    return _enqueue(execute_application_execution, str(run_id))


def enqueue_browser_command(action: str, url: str | None = None) -> str | None:
    return _enqueue(execute_browser_command, action, url)


def enqueue_interview_prep(run_id: UUID) -> str | None:
    return _enqueue(execute_interview_prep, str(run_id))


def enqueue_discovery(trigger_type: str = "manual") -> str | None:
    get_settings()
    return _enqueue(discover_jobs, trigger_type)


def enqueue_search(run_id) -> str | None:
    return _enqueue(execute_search, str(run_id))
