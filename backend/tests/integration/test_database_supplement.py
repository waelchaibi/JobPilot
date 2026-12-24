from datetime import UTC, datetime

from sqlalchemy import select

from app.core.db import SessionLocal
from app.modules.jobs.canonicalize import hash_description
from app.modules.jobs.models import Job
from app.modules.search.discovery import supplement_matching_jobs_from_database
from app.modules.sources.models import JobSource
from app.modules.sources.service import ensure_default_sources


def test_database_supplement_applies_query_filters_and_tracks_ids(client) -> None:
    del client
    db = SessionLocal()
    try:
        ensure_default_sources(db)
        source = db.scalar(select(JobSource).where(JobSource.name == "Manual import"))
        assert source is not None
        montpellier = Job(
            source_id=source.id,
            title="Junior Data Engineer",
            company_name="LocalCo",
            location_text="Montpellier, France",
            country="FR",
            work_arrangement="hybrid",
            contract_type="cdi",
            original_description="Python and Spark for Montpellier pipelines.",
            description_hash=hash_description("Python and Spark for Montpellier pipelines."),
            last_seen_at=datetime.now(UTC),
        )
        remote_only = Job(
            source_id=source.id,
            title="Junior Data Engineer",
            company_name="RemoteCo",
            location_text="Remote",
            country=None,
            work_arrangement="remote",
            contract_type="cdi",
            original_description="Python data engineer remote.",
            description_hash=hash_description("Python data engineer remote."),
            last_seen_at=datetime.now(UTC),
        )
        db.add(montpellier)
        db.add(remote_only)
        db.commit()
        db.refresh(montpellier)
        db.refresh(remote_only)

        ingested: list = []
        query = {
            "role": "Junior Data Engineer",
            "locations": ["Montpellier"],
            "radius_km": 50,
            "work_arrangements": ["hybrid", "on-site"],
            "contract_types": ["cdi"],
            "keywords": [],
            "exclusions": [],
        }
        result = supplement_matching_jobs_from_database(db, query=query, ingested_job_ids=ingested)
        assert str(montpellier.id) in result.job_ids
        assert str(remote_only.id) not in result.job_ids
        assert result.count == 1
    finally:
        db.close()