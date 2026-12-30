"""Conservative cross-source deduplication that keeps provenance."""

from __future__ import annotations

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.modules.jobs.canonicalize import canonicalize_url, hash_description
from app.modules.jobs.models import Job, JobProvenance
from app.modules.jobs.service import find_duplicate
from app.modules.search.locations import CITY_TO_COUNTRY
from app.modules.search.normalize import (
    description_similarity,
    listing_fingerprint,
    normalize_token,
)
from app.modules.sources.models import JobSource
from app.modules.sources.protocol import NormalizedJobListing

DESCRIPTION_SIMILARITY_THRESHOLD = 0.62
# Same title + location: require strong description overlap, not title alone.
SAME_TITLE_SIMILARITY_THRESHOLD = 0.85


def _normalize_company(value: str | None) -> str:
    return normalize_token(value)


def _career_site_slug_company(company: str | None, title: str | None) -> bool:
    """Treat hyphenated career-site slugs as the same employer when they match the title."""
    if not company or not title or "-" not in company:
        return False
    company_tokens = set(_normalize_company(company).split())
    title_tokens = set(_normalize_company(title).split())
    if len(company_tokens) < 3:
        return False
    overlap = company_tokens & title_tokens
    return len(overlap) >= max(2, len(company_tokens) // 2)


def _company_matches(company_a: str | None, company_b: str | None, title: str | None) -> bool:
    left = _normalize_company(company_a)
    right = _normalize_company(company_b)
    if left and right and left == right:
        return True
    title_norm = _normalize_company(title)
    if left and title_norm and left == title_norm:
        return True
    if right and title_norm and right == title_norm:
        return True
    if left and right and (left in right or right in left) and min(len(left), len(right)) >= 6:
        return True
    if _career_site_slug_company(company_a, title) or _career_site_slug_company(company_b, title):
        return True
    return not left or not right


def _specific_city(location_text: str | None) -> str | None:
    blob = normalize_token(location_text)
    if not blob:
        return None
    padded = f" {blob} "
    hits = []
    for city in CITY_TO_COUNTRY:
        token = normalize_token(city)
        if token and f" {token} " in padded:
            hits.append(token)
    if len(hits) == 1 and blob.count(" ") <= 4:
        return hits[0]
    return None


def _same_title(title_a: str | None, title_b: str | None) -> bool:
    return normalize_token(title_a) == normalize_token(title_b)


def same_vacancy_records(
    *,
    company_a: str | None,
    title_a: str | None,
    location_a: str | None,
    description_a: str | None,
    company_b: str | None,
    title_b: str | None,
    location_b: str | None,
    description_b: str | None,
) -> bool:
    if not _same_title(title_a, title_b):
        return False
    city_a = _specific_city(location_a)
    city_b = _specific_city(location_b)
    if city_a and city_b and city_a != city_b:
        return False
    similarity = description_similarity(description_a, description_b)
    if similarity < DESCRIPTION_SIMILARITY_THRESHOLD:
        return False
    if _company_matches(company_a, company_b, title_a):
        return True
    return similarity >= SAME_TITLE_SIMILARITY_THRESHOLD


def _same_vacancy(job: Job, listing: NormalizedJobListing) -> bool:
    return same_vacancy_records(
        company_a=job.company_name,
        title_a=job.title,
        location_a=job.location_text or job.country,
        description_a=job.original_description,
        company_b=listing.company_name,
        title_b=listing.title,
        location_b=listing.location_text or listing.country,
        description_b=listing.description,
    )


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


def consolidate_jobs(db: Session, jobs: list[Job]) -> list[Job]:
    """Merge cross-source copies of the same vacancy and keep every source URL."""
    from app.modules.search.locations import merge_location_text

    kept: list[Job] = []
    for job in jobs:
        match = next(
            (
                candidate
                for candidate in kept
                if same_vacancy_records(
                    company_a=candidate.company_name,
                    title_a=candidate.title,
                    location_a=candidate.location_text or candidate.country,
                    description_a=candidate.original_description,
                    company_b=job.company_name,
                    title_b=job.title,
                    location_b=job.location_text or job.country,
                    description_b=job.original_description,
                )
            ),
            None,
        )
        if match is None:
            kept.append(job)
            continue
        match.location_text = merge_location_text(match.location_text, job.location_text)
        if (
            (match.salary_min is None or match.salary_min <= 0)
            and job.salary_min
            and job.salary_min > 0
        ):
            match.salary_min = job.salary_min
        if (
            (match.salary_max is None or match.salary_max <= 0)
            and job.salary_max
            and job.salary_max > 0
        ):
            match.salary_max = job.salary_max
        for provenance in list(
            db.scalars(select(JobProvenance).where(JobProvenance.job_id == job.id))
        ):
            provenance.job_id = match.id
        db.flush()
    db.commit()
    return kept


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
