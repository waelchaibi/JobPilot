from sqlalchemy import select
from sqlalchemy.orm import Session

from app.modules.sources.models import JobSource

MANUAL_SOURCE_NAME = "Manual import"
MANUAL_SOURCE_TYPE = "manual"
SOURCE_TYPES = {"api", "feed", "email_alert", "company_page", "manual"}


def get_or_create_manual_source(db: Session) -> JobSource:
    source = db.scalar(select(JobSource).where(JobSource.name == MANUAL_SOURCE_NAME))
    if source is not None:
        return source
    source = JobSource(
        name=MANUAL_SOURCE_NAME,
        source_type=MANUAL_SOURCE_TYPE,
        enabled=True,
        configuration={},
    )
    db.add(source)
    db.commit()
    db.refresh(source)
    return source
