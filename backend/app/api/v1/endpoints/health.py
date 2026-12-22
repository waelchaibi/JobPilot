from fastapi import APIRouter, Depends
from sqlalchemy import text
from sqlalchemy.orm import Session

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
        extension = db.execute(
            text("SELECT 1 FROM pg_extension WHERE extname = 'vector'")
        ).scalar()
    except Exception as exc:
        raise AppError(503, "NOT_READY", "The database is not ready.") from exc
    if extension != 1:
        raise AppError(503, "NOT_READY", "The pgvector extension is not ready.")
    return {"status": "ready"}
