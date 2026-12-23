import redis
from fastapi import APIRouter, Depends
from sqlalchemy import text
from sqlalchemy.orm import Session

from app.ai.providers.factory import describe_ai_provider
from app.config import get_settings
from app.core.errors import AppError
from app.dependencies import get_db

router = APIRouter()


@router.get("/health")
def health() -> dict[str, str]:
    return {"status": "ok"}


@router.get("/ready")
def ready(db: Session = Depends(get_db)) -> dict[str, str]:
    try:
        db.execute(text("SELECT 1"))
        extension = db.execute(text("SELECT 1 FROM pg_extension WHERE extname = 'vector'")).scalar()
    except Exception as exc:
        raise AppError(503, "NOT_READY", "The database is not ready.") from exc
    if extension != 1:
        raise AppError(503, "NOT_READY", "The pgvector extension is not ready.")
    settings = get_settings()
    if not settings.celery_task_always_eager:
        try:
            client = redis.Redis.from_url(settings.redis_url, socket_connect_timeout=2)
            client.ping()
            client.close()
        except Exception as exc:
            raise AppError(503, "NOT_READY", "Redis is not ready.") from exc
    return {"status": "ready"}


@router.get("/health/ai")
def ai_health() -> dict[str, object]:
    """Secret-free diagnostic for the active AI provider and configured model."""
    return describe_ai_provider(probe=True)
