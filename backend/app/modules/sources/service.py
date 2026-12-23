from datetime import UTC, datetime
from typing import Any
from uuid import UUID

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.errors import AppError
from app.modules.sources.models import JobSource, SourceFetchRun
from app.modules.sources.registry import get_connector
from app.modules.sources.schemas import JobSourcePatch

MANUAL_SOURCE_NAME = "Manual import"
MANUAL_SOURCE_TYPE = "manual"
JOBICY_SOURCE_NAME = "Jobicy"
ARBEITNOW_SOURCE_NAME = "Arbeitnow"
HIMALAYAS_SOURCE_NAME = "Himalayas"
REMOTIVE_SOURCE_NAME = "Remotive"
REMOTEOK_SOURCE_NAME = "Remote OK"
FIXTURE_SUCCESS_NAME = "Fixture success"
FIXTURE_FAILURE_NAME = "Fixture failure"
LIVE_SOURCE_NAMES = {
    JOBICY_SOURCE_NAME,
    ARBEITNOW_SOURCE_NAME,
    HIMALAYAS_SOURCE_NAME,
    REMOTIVE_SOURCE_NAME,
    REMOTEOK_SOURCE_NAME,
}
SOURCE_TYPES = {"api", "feed", "email_alert", "company_page", "manual"}
SECRET_CONFIG_KEYS = {"api_key", "token", "password", "secret", "authorization"}


def _now() -> datetime:
    return datetime.now(UTC)


def _safe_configuration(configuration: dict[str, Any] | None) -> dict[str, Any]:
    data = dict(configuration or {})
    for key in list(data):
        if key.lower() in SECRET_CONFIG_KEYS:
            raise AppError(
                422,
                "VALIDATION_ERROR",
                "Source configuration must not store secrets. Use environment variables.",
            )
    return data


def _get_or_create_source(
    db: Session,
    *,
    name: str,
    source_type: str,
    enabled: bool,
    configuration: dict[str, Any],
) -> JobSource:
    source = db.scalar(select(JobSource).where(JobSource.name == name))
    if source is not None:
        return source
    source = JobSource(
        name=name,
        source_type=source_type,
        enabled=enabled,
        configuration=configuration,
    )
    db.add(source)
    db.commit()
    db.refresh(source)
    return source


def get_or_create_manual_source(db: Session) -> JobSource:
    return _get_or_create_source(
        db,
        name=MANUAL_SOURCE_NAME,
        source_type=MANUAL_SOURCE_TYPE,
        enabled=True,
        configuration={},
    )


def ensure_default_sources(db: Session) -> None:
    get_or_create_manual_source(db)
    jobicy = _get_or_create_source(
        db,
        name=JOBICY_SOURCE_NAME,
        source_type="api",
        enabled=True,
        configuration={
            "connector": "jobicy",
            "geos": ["france", "europe"],
            "count": 50,
            "max_pages": 1,
            "min_interval_seconds": 3600,
            "attribution": "Jobicy",
            "permitted_method": "official_api",
        },
    )
    geos = list((jobicy.configuration or {}).get("geos") or [])
    if "luxembourg" in geos:
        jobicy.configuration = {
            **jobicy.configuration,
            "geos": ["europe" if item == "luxembourg" else item for item in geos],
        }
        db.commit()
    _get_or_create_source(
        db,
        name=ARBEITNOW_SOURCE_NAME,
        source_type="api",
        enabled=True,
        configuration={
            "connector": "arbeitnow",
            "max_pages": 6,
            "min_interval_seconds": 3600,
            "attribution": "Arbeitnow",
            "permitted_method": "official_api",
        },
    )
    _get_or_create_source(
        db,
        name=HIMALAYAS_SOURCE_NAME,
        source_type="api",
        enabled=True,
        configuration={
            "connector": "himalayas",
            "max_pages": 2,
            "min_interval_seconds": 3600,
            "attribution": "Himalayas",
            "permitted_method": "official_api",
        },
    )
    _get_or_create_source(
        db,
        name=REMOTIVE_SOURCE_NAME,
        source_type="api",
        enabled=True,
        configuration={
            "connector": "remotive",
            "count": 50,
            "min_interval_seconds": 21600,
            "attribution": "Remotive",
            "permitted_method": "official_api",
        },
    )
    _get_or_create_source(
        db,
        name=REMOTEOK_SOURCE_NAME,
        source_type="api",
        enabled=True,
        configuration={
            "connector": "remoteok",
            "min_interval_seconds": 21600,
            "attribution": "Remote OK",
            "permitted_method": "official_api",
        },
    )
    _get_or_create_source(
        db,
        name=FIXTURE_SUCCESS_NAME,
        source_type="api",
        enabled=False,
        configuration={"connector": "fixture_success"},
    )
    _get_or_create_source(
        db,
        name=FIXTURE_FAILURE_NAME,
        source_type="api",
        enabled=False,
        configuration={"connector": "fixture_failure"},
    )


def list_sources(db: Session) -> list[JobSource]:
    ensure_default_sources(db)
    return list(db.scalars(select(JobSource).order_by(JobSource.name.asc())))


def get_source(db: Session, source_id: UUID) -> JobSource:
    source = db.get(JobSource, source_id)
    if source is None:
        raise AppError(404, "SOURCE_NOT_FOUND", "The requested job source does not exist.")
    return source


def patch_source(db: Session, source_id: UUID, payload: JobSourcePatch) -> JobSource:
    source = get_source(db, source_id)
    data = payload.model_dump(exclude_unset=True)
    if "configuration" in data and data["configuration"] is not None:
        configuration = _safe_configuration(data["configuration"])
        connector_key = configuration.get("connector")
        if connector_key and get_connector(str(connector_key)) is None:
            raise AppError(422, "VALIDATION_ERROR", "Unknown connector key.")
        source.configuration = configuration
    if "enabled" in data and data["enabled"] is not None:
        source.enabled = bool(data["enabled"])
    source.updated_at = _now()
    db.commit()
    db.refresh(source)
    return source


def list_fetch_runs(
    db: Session,
    *,
    source_id: UUID | None,
    skip: int,
    limit: int,
) -> tuple[list[SourceFetchRun], int]:
    query = select(SourceFetchRun)
    count_query = select(func.count()).select_from(SourceFetchRun)
    if source_id is not None:
        get_source(db, source_id)
        query = query.where(SourceFetchRun.source_id == source_id)
        count_query = count_query.where(SourceFetchRun.source_id == source_id)
    total = int(db.scalar(count_query) or 0)
    items = list(
        db.scalars(
            query.order_by(SourceFetchRun.created_at.desc(), SourceFetchRun.id.desc())
            .offset(skip)
            .limit(limit)
        )
    )
    return items, total


def get_fetch_run(db: Session, run_id: UUID) -> SourceFetchRun:
    run = db.get(SourceFetchRun, run_id)
    if run is None:
        raise AppError(
            404, "SOURCE_FETCH_RUN_NOT_FOUND", "The requested source fetch run does not exist."
        )
    return run
