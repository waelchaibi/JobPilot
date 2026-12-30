from fastapi import APIRouter, Depends, Query, Response
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from app.evaluation import isolation, service
from app.evaluation.db import get_eval_db

router = APIRouter()


class CompareRequest(BaseModel):
    job_key: str
    profile_keys: list[str] = Field(min_length=2)


class RankingCompareRequest(BaseModel):
    profile_keys: list[str] = Field(min_length=2)


class JudgementWrite(BaseModel):
    profile_key: str
    job_key: str
    kind: str
    note: str | None = None


@router.get("/evaluation/overview")
def evaluation_overview() -> dict:
    return service.overview()


@router.post("/evaluation/lab/start")
def start_lab(db: Session = Depends(get_eval_db)) -> dict:
    isolation.ensure_eval_database()
    isolation.migrate_eval_database()
    from app.evaluation.dataset import seed_dataset

    return seed_dataset(db)


@router.post("/evaluation/lab/reset")
def reset_lab() -> dict:
    return isolation.reset_eval_database()


@router.get("/evaluation/lab/isolation")
def isolation_status() -> dict:
    return isolation.prove_isolation()


@router.post("/evaluation/runs")
def create_run(db: Session = Depends(get_eval_db)) -> dict:
    isolation.ensure_eval_database()
    return service.start_run(db)


@router.get("/evaluation/runs/latest")
def latest_run() -> dict:
    payload = service.export_latest()
    return payload


@router.get("/evaluation/metrics")
def metric_definitions() -> dict:
    from app.evaluation.metrics import METRIC_DEFINITIONS

    return {"definitions": METRIC_DEFINITIONS}


@router.get("/evaluation/profiles")
def list_eval_profiles() -> dict:
    return {"items": service.list_profiles()}


@router.get("/evaluation/profiles/{profile_key}")
def get_eval_profile(profile_key: str, db: Session = Depends(get_eval_db)) -> dict:
    return service.get_profile_detail(db, profile_key)


@router.get("/evaluation/profiles/{profile_key}/cv.pdf")
def get_eval_cv(profile_key: str) -> Response:
    payload = service.cv_pdf_bytes(profile_key)
    return Response(content=payload, media_type="application/pdf")


@router.get("/evaluation/profiles/{profile_key}/cv.png")
def get_eval_cv_preview(profile_key: str) -> Response:
    payload = service.cv_preview_png(profile_key)
    return Response(content=payload, media_type="image/png")


@router.get("/evaluation/jobs")
def list_eval_jobs() -> dict:
    return {"items": service.list_jobs()}


@router.get("/evaluation/jobs/{job_key}")
def get_eval_job(job_key: str, db: Session = Depends(get_eval_db)) -> dict:
    return service.get_job_detail(db, job_key)


@router.get("/evaluation/matches")
def get_eval_match(
    profile_key: str = Query(),
    job_key: str = Query(),
    db: Session = Depends(get_eval_db),
) -> dict:
    return service.get_match_detail(db, profile_key, job_key)


@router.post("/evaluation/compare")
def compare_eval_candidates(payload: CompareRequest, db: Session = Depends(get_eval_db)) -> dict:
    return service.compare_candidates(db, payload.job_key, payload.profile_keys)


@router.post("/evaluation/rankings/compare")
def compare_eval_rankings(payload: RankingCompareRequest) -> dict:
    return service.compare_rankings(payload.profile_keys)


@router.post("/evaluation/judgements")
def mark_judgement(payload: JudgementWrite) -> dict:
    if payload.kind not in {"false_positive", "false_negative"}:
        from app.core.errors import AppError

        raise AppError(422, "VALIDATION_ERROR", "kind must be false_positive or false_negative.")
    return service.save_judgement(payload.model_dump())


@router.get("/evaluation/export")
def export_eval() -> dict:
    return service.export_latest()
