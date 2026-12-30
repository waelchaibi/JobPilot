import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select, text

from app.core.db import SessionLocal, engine
from app.main import app
from app.modules.profile.service import get_or_create_profile
from app.modules.sources.models import JobSource
from app.modules.sources.service import LIVE_SOURCE_NAMES, ensure_default_sources

TABLES = (
    "application_browser_sessions",
    "application_execution_evidence",
    "application_execution_interventions",
    "application_execution_mappings",
    "application_execution_forms",
    "application_execution_runs",
    "application_executions",
    "application_execution_policies",
    "application_preparation_answers",
    "application_preparation_versions",
    "application_preparation_runs",
    "application_preparations",
    "search_run_jobs",
    "search_run_sources",
    "market_reports",
    "search_runs",
    "saved_searches",
    "cv_extraction_runs",
    "notification_preferences",
    "job_provenance",
    "interview_prep_runs",
    "application_events",
    "applications",
    "notifications",
    "weekly_reports",
    "document_claims",
    "documents",
    "generation_runs",
    "job_matches",
    "match_runs",
    "job_requirements",
    "extraction_runs",
    "source_fetch_runs",
    "jobs",
    "job_sources",
    "candidate_evidence",
    "candidate_skills",
    "candidate_preferences",
    "experience",
    "education",
    "projects",
    "candidate_profile",
)


@pytest.fixture(autouse=True)
def reset_persistent_browser() -> None:
    from shutil import rmtree

    from app.config import get_settings
    from app.modules.execution.browser import profile_root, reset_browser_manager

    reset_browser_manager()
    root = profile_root()
    if root.exists():
        rmtree(root, ignore_errors=True)
    get_settings.cache_clear()
    yield
    reset_browser_manager()


@pytest.fixture(autouse=True)
def clean_database() -> None:
    with engine.begin() as connection:
        connection.execute(text("CREATE EXTENSION IF NOT EXISTS vector"))
        for table in TABLES:
            connection.execute(text(f"TRUNCATE TABLE {table} CASCADE"))
    db = SessionLocal()
    try:
        get_or_create_profile(db)
        ensure_default_sources(db)
        for source in db.scalars(select(JobSource).where(JobSource.name.in_(LIVE_SOURCE_NAMES))):
            source.enabled = False
        db.commit()
    finally:
        db.close()


@pytest.fixture
def client() -> TestClient:
    with TestClient(app) as test_client:
        yield test_client
