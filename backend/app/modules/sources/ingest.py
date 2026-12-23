import logging
from datetime import UTC, datetime
from typing import Literal

from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.modules.jobs.canonicalize import canonicalize_url, hash_description
from app.modules.jobs.models import Job
from app.modules.jobs.service import find_duplicate
from app.modules.sources.models import JobSource
from app.modules.sources.protocol import NormalizedJobListing

logger = logging.getLogger(__name__)

IngestOutcome = Literal["created", "updated", "skipped"]


def _now() -> datetime:
    return datetime.now(UTC)


def ingest_listing(db: Session, source: JobSource, listing: NormalizedJobListing) -> IngestOutcome:
    description = (listing.description or "").strip()
    url = (listing.url or "").strip() or None
    if not description or not url:
        return "skipped"

    try:
        canonical_url = canonicalize_url(url)
    except ValueError:
        logger.info("Skipped listing with an invalid URL from source %s", source.id)
        return "skipped"

    description_hash = hash_description(description)
    existing = find_duplicate(
        db,
        source_id=source.id,
        external_id=listing.external_id,
        canonical_url=canonical_url,
        description_hash=description_hash,
    )
    if existing is not None:
        existing.last_seen_at = _now()
        existing.updated_at = _now()
        db.commit()
        return "updated"

    metadata = {
        "import_method": "connector",
        "untrusted": True,
        "original_url": url,
        "canonical_url": canonical_url,
        "fetched_at": listing.fetched_at.isoformat(),
        "connector_source_name": listing.source_name,
        **listing.metadata,
    }
    job = Job(
        source_id=source.id,
        external_id=listing.external_id,
        canonical_url=canonical_url,
        title=listing.title,
        company_name=listing.company_name,
        location_text=listing.location_text,
        country=listing.country.upper() if listing.country else None,
        work_arrangement=listing.work_arrangement,
        contract_type=listing.contract_type,
        seniority=listing.seniority,
        salary_min=listing.salary_min,
        salary_max=listing.salary_max,
        salary_currency=listing.salary_currency,
        salary_period=listing.salary_period,
        original_description=description,
        description_hash=description_hash,
        published_at=listing.published_at,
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
            external_id=listing.external_id,
            canonical_url=canonical_url,
            description_hash=description_hash,
        )
        if duplicate is not None:
            duplicate.last_seen_at = _now()
            duplicate.updated_at = _now()
            db.commit()
            return "updated"
        raise
    logger.info("Ingested job %s from source %s", job.id, source.id)
    return "created"
