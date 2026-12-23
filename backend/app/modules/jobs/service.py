import logging
from collections.abc import Callable
from datetime import UTC, datetime
from typing import Any
from uuid import UUID

from sqlalchemy import Select, func, or_, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session, selectinload

from app.core.errors import AppError
from app.modules.jobs.canonicalize import (
    canonicalize_url,
    extract_html_listing,
    hash_description,
)
from app.modules.jobs.fetch import FetchedPage, fetch_public_url
from app.modules.jobs.models import Job
from app.modules.jobs.schemas import (
    JOB_STATUSES,
    SORT_FIELDS,
    JobDismissRequest,
    JobImportRequest,
    JobPatch,
)
from app.modules.sources.models import JobSource
from app.modules.sources.service import get_or_create_manual_source

logger = logging.getLogger(__name__)
FetchFn = Callable[[str], FetchedPage]


def _now() -> datetime:
    return datetime.now(UTC)


def _job_query() -> Select[tuple[Job]]:
    return select(Job).options(selectinload(Job.source))


def get_job(db: Session, job_id: UUID) -> Job:
    job = db.scalar(_job_query().where(Job.id == job_id))
    if job is None:
        raise AppError(404, "JOB_NOT_FOUND", "The requested job does not exist.")
    return job


def _apply_sort(query: Select[tuple[Job]], sort: str, order: str) -> Select[tuple[Job]]:
    column = getattr(Job, sort)
    return query.order_by(column.desc() if order == "desc" else column.asc(), Job.id.asc())


def list_jobs(
    db: Session,
    *,
    skip: int,
    limit: int,
    country: str | None,
    location: str | None,
    role: str | None,
    contract_type: str | None,
    seniority: str | None,
    source_id: UUID | None,
    published_after: datetime | None,
    status: str | None,
    sort: str,
    order: str,
    minimum_score: float | None = None,
) -> tuple[list[Job], int]:
    if status is not None and status not in JOB_STATUSES:
        raise AppError(422, "VALIDATION_ERROR", "status is not an allowed job status.")
    if sort not in SORT_FIELDS:
        raise AppError(422, "VALIDATION_ERROR", "sort is not an allowed field.")
    if order not in {"asc", "desc"}:
        raise AppError(422, "VALIDATION_ERROR", "order must be asc or desc.")

    filters = []
    if country:
        filters.append(Job.country == country)
    if location:
        filters.append(Job.location_text.ilike(f"%{location}%"))
    if role:
        filters.append(
            or_(Job.title.ilike(f"%{role}%"), Job.original_description.ilike(f"%{role}%"))
        )
    if contract_type:
        filters.append(Job.contract_type == contract_type)
    if seniority:
        filters.append(Job.seniority == seniority)
    if source_id:
        filters.append(Job.source_id == source_id)
    if published_after:
        filters.append(Job.published_at >= published_after)
    if status:
        filters.append(Job.status == status)
    if minimum_score is not None:
        if minimum_score < 0 or minimum_score > 100:
            raise AppError(422, "VALIDATION_ERROR", "minimum_score must be between 0 and 100.")
        from app.modules.matching.models import JobMatch
        from app.modules.matching.service import latest_match_ids_query
        from app.modules.profile.service import get_or_create_profile

        profile = get_or_create_profile(db)
        latest_ids = latest_match_ids_query(profile.id)
        scored_job_ids = select(JobMatch.job_id).where(
            JobMatch.id.in_(latest_ids),
            JobMatch.overall_score.is_not(None),
            JobMatch.overall_score >= minimum_score,
        )
        filters.append(Job.id.in_(scored_job_ids))

    count_query = select(func.count()).select_from(Job)
    list_query = _job_query()
    if filters:
        count_query = count_query.where(*filters)
        list_query = list_query.where(*filters)

    total = int(db.scalar(count_query) or 0)
    items = list(db.scalars(_apply_sort(list_query, sort, order).offset(skip).limit(limit)))
    return items, total


def _canonical_or_error(url: str) -> str:
    try:
        return canonicalize_url(url)
    except ValueError as exc:
        raise AppError(
            422, "VALIDATION_ERROR", "url must be an absolute http or https address."
        ) from exc


def find_duplicate(
    db: Session,
    *,
    source_id: UUID | None,
    external_id: str | None,
    canonical_url: str | None,
    description_hash: str | None,
) -> Job | None:
    if source_id is not None and external_id:
        existing = db.scalar(
            _job_query().where(Job.source_id == source_id, Job.external_id == external_id)
        )
        if existing is not None:
            return existing
    if canonical_url:
        existing = db.scalar(_job_query().where(Job.canonical_url == canonical_url))
        if existing is not None:
            return existing
    if source_id is not None and description_hash and not canonical_url and not external_id:
        existing = db.scalar(
            _job_query().where(
                Job.source_id == source_id,
                Job.description_hash == description_hash,
                Job.canonical_url.is_(None),
                Job.external_id.is_(None),
            )
        )
        if existing is not None:
            return existing
    return None


def _touch_seen(db: Session, job: Job) -> Job:
    job.last_seen_at = _now()
    job.updated_at = _now()
    db.commit()
    return get_job(db, job.id)


def _listing_from_fetch(page: FetchedPage) -> tuple[str | None, str]:
    if "html" in page.content_type:
        title, text = extract_html_listing(page.body)
        if not text:
            raise AppError(
                422,
                "IMPORT_DESCRIPTION_REQUIRED",
                "The URL did not contain a readable job description. Paste the original text.",
            )
        return title, text
    text = page.body.strip()
    if not text:
        raise AppError(
            422,
            "IMPORT_DESCRIPTION_REQUIRED",
            "The URL did not contain a readable job description. Paste the original text.",
        )
    return None, text


def import_job(
    db: Session,
    payload: JobImportRequest,
    fetcher: FetchFn | None = None,
) -> tuple[Job, bool]:
    fetch = fetcher or fetch_public_url
    source = get_or_create_manual_source(db)
    canonical_url = _canonical_or_error(payload.url) if payload.url else None
    fetched: FetchedPage | None = None
    extracted_title: str | None = None
    original_description = payload.text
    import_method = "text" if payload.text and not payload.url else "url"
    if payload.url and payload.text:
        import_method = "url_and_text"

    existing = find_duplicate(
        db,
        source_id=source.id,
        external_id=payload.external_id,
        canonical_url=canonical_url,
        description_hash=hash_description(original_description) if original_description else None,
    )
    if existing is not None:
        logger.info("Duplicate job import matched existing job %s", existing.id)
        return _touch_seen(db, existing), False

    if payload.url and not payload.text:
        fetched = fetch(canonical_url or payload.url)
        extracted_title, original_description = _listing_from_fetch(fetched)
        existing = find_duplicate(
            db,
            source_id=source.id,
            external_id=payload.external_id,
            canonical_url=canonical_url,
            description_hash=hash_description(original_description),
        )
        if existing is not None:
            return _touch_seen(db, existing), False

    if not original_description:
        raise AppError(
            422,
            "IMPORT_DESCRIPTION_REQUIRED",
            "Paste the original job description when the URL cannot supply it.",
        )

    metadata: dict[str, Any] = {
        "import_method": import_method,
        "untrusted": True,
        "original_url": payload.url,
        "canonical_url": canonical_url,
        "imported_at": _now().isoformat(),
    }
    if fetched is not None:
        metadata.update(
            {
                "fetched_at": _now().isoformat(),
                "fetch_status": "ok",
                "final_url": fetched.final_url,
                "content_type": fetched.content_type,
                "fetched_bytes": len(fetched.body.encode("utf-8")),
            }
        )
    elif payload.url:
        metadata["fetch_status"] = "skipped_pasted_text"

    job = Job(
        source_id=source.id,
        external_id=payload.external_id,
        canonical_url=canonical_url,
        title=payload.title or extracted_title,
        company_name=payload.company_name,
        location_text=payload.location_text,
        country=payload.country.upper() if payload.country else None,
        original_description=original_description,
        description_hash=hash_description(original_description),
        published_at=payload.published_at,
        first_seen_at=_now(),
        last_seen_at=_now(),
        source_metadata=metadata,
        status="new",
        language_requirements=[],
    )
    db.add(job)
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        duplicate = find_duplicate(
            db,
            source_id=source.id,
            external_id=payload.external_id,
            canonical_url=canonical_url,
            description_hash=job.description_hash,
        )
        if duplicate is not None:
            logger.info("Duplicate job import matched existing job %s", duplicate.id)
            return _touch_seen(db, duplicate), False
        raise
    created = get_job(db, job.id)
    logger.info("Imported job %s via %s", created.id, import_method)
    return created, True


def patch_job(db: Session, job_id: UUID, payload: JobPatch) -> Job:
    job = get_job(db, job_id)
    data = payload.model_dump(exclude_unset=True)
    if "salary_currency" in data and data["salary_currency"]:
        data["salary_currency"] = data["salary_currency"].upper()
    if "country" in data and data["country"]:
        data["country"] = data["country"].upper()
    for key, value in data.items():
        setattr(job, key, value)
    if (
        job.salary_min is not None
        and job.salary_max is not None
        and job.salary_min > job.salary_max
    ):
        raise AppError(
            422, "VALIDATION_ERROR", "salary_min must be less than or equal to salary_max"
        )
    job.updated_at = _now()
    db.commit()
    return get_job(db, job.id)


def shortlist_job(db: Session, job_id: UUID) -> Job:
    job = get_job(db, job_id)
    job.status = "shortlisted"
    job.dismiss_reason = None
    job.updated_at = _now()
    db.commit()
    return get_job(db, job.id)


def dismiss_job(db: Session, job_id: UUID, payload: JobDismissRequest) -> Job:
    job = get_job(db, job_id)
    job.status = "dismissed"
    job.dismiss_reason = payload.reason
    job.updated_at = _now()
    db.commit()
    return get_job(db, job.id)


def get_source(db: Session, source_id: UUID) -> JobSource:
    source = db.get(JobSource, source_id)
    if source is None:
        raise AppError(404, "SOURCE_NOT_FOUND", "The requested job source does not exist.")
    return source
