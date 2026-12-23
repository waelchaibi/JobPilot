"""Conservative cross-source deduplication that keeps provenance."""

from __future__ import annotations

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.modules.jobs.canonicalize import canonicalize_url, hash_description
from app.modules.jobs.models import Job, JobProvenance
from app.modules.jobs.service import find_duplicate
from app.modules.search.normalize import (
    description_similarity,
    listing_fingerprint,
    normalize_token,
)
from app.modules.sources.models import JobSource
from app.modules.sources.protocol import NormalizedJobListing

DESCRIPTION_SIMILARITY_THRESHOLD = 0.62


def _same_vacancy(job: Job, listing: NormalizedJobListing) -> bool:
    if normalize_token(job.company_name) != normalize_token(listing.company_name):
        return False
    if normalize_token(job.title) != normalize_token(listing.title):
        return False
    job_location = normalize_token(job.location_text or job.country)
    listing_location = normalize_token(listing.location_text or listing.country)
    if job_location and listing_location and job_location != listing_location:
        # Same company and title in different cities stay separate vacancies.
        if job.country and listing.country and job.country != listing.country:
            return False
        if job_location.split()[:1] != listing_location.split()[:1]:
            return False
    similarity = description_similarity(job.original_description, listing.description)
    return similarity >= DESCRIPTION_SIMILARITY_THRESHOLD


def find_cross_source_duplicate(db: Session, listing: NormalizedJobListing) -> Job | None:
    fingerprint = listing_fingerprint(listing)
    if fingerprint:
        candidates = list(db.scalars(select(Job).where(Job.fingerprint == fingerprint)))
        for job in candidates:
            if _same_vacancy(job, listing):
                return job
    company = listing.company_name
    title = listing.title
    if not company or not title:
        return None
    candidates = list(
        db.scalars(
            select(Job).where(Job.company_name.ilike(company), Job.title.ilike(title)).limit(25)
        )
    )
    for job in candidates:
        if _same_vacancy(job, listing):
            return job
    return None


def record_provenance(
    db: Session,
    job: Job,
    source: JobSource,
    listing: NormalizedJobListing,
    canonical_url: str | None,
) -> None:
    existing = None
    if listing.external_id:
        existing = db.scalar(
            select(JobProvenance).where(
                JobProvenance.source_id == source.id,
                JobProvenance.external_id == listing.external_id,
            )
        )
    if existing is None and canonical_url:
        existing = db.scalar(
            select(JobProvenance).where(
                JobProvenance.job_id == job.id,
                JobProvenance.canonical_url == canonical_url,
            )
        )
    attribution = None
    if listing.metadata:
        attribution = listing.metadata.get("attribution") or source.name
    if existing is not None:
        existing.fetched_at = listing.fetched_at
        existing.url = listing.url
        existing.canonical_url = canonical_url
        existing.attribution = attribution or existing.attribution
        return
    db.add(
        JobProvenance(
            job_id=job.id,
            source_id=source.id,
            external_id=listing.external_id,
            url=listing.url,
            canonical_url=canonical_url,
            attribution=attribution or source.name,
            fetched_at=listing.fetched_at,
            extra_metadata={
                "permitted_method": (listing.metadata or {}).get("permitted_method"),
                "connector_source_name": listing.source_name,
            },
        )
    )


def canonical_url_for(listing: NormalizedJobListing) -> str | None:
    if not listing.url:
        return None
    try:
        return canonicalize_url(listing.url)
    except ValueError:
        return None


def description_hash_for(listing: NormalizedJobListing) -> str | None:
    if not listing.description:
        return None
    return hash_description(listing.description)


def find_existing_job(
    db: Session,
    source: JobSource,
    listing: NormalizedJobListing,
) -> Job | None:
    canonical_url = canonical_url_for(listing)
    existing = find_duplicate(
        db,
        source_id=source.id,
        external_id=listing.external_id,
        canonical_url=canonical_url,
        description_hash=description_hash_for(listing),
    )
    if existing is not None:
        return existing
    return find_cross_source_duplicate(db, listing)
