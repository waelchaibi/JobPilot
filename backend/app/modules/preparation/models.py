import uuid
from datetime import datetime

from sqlalchemy import (
    Boolean,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    String,
    Text,
    UniqueConstraint,
    func,
)
from sqlalchemy.dialects.postgresql import JSONB, UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.db import Base


class ApplicationPreparation(Base):
    __tablename__ = "application_preparations"
    __table_args__ = (
        UniqueConstraint(
            "candidate_id", "job_id", name="uq_application_preparations_candidate_job"
        ),
        Index("ix_application_preparations_candidate_status", "candidate_id", "status"),
        Index("ix_application_preparations_job_id", "job_id"),
    )

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    candidate_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("candidate_profile.id", ondelete="CASCADE"),
        nullable=False,
    )
    job_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("jobs.id", ondelete="CASCADE"), nullable=False
    )
    application_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("applications.id", ondelete="SET NULL"), nullable=True
    )
    status: Mapped[str] = mapped_column(String(50), nullable=False, default="not_started")
    profile_snapshot_hash: Mapped[str | None] = mapped_column(String(64), nullable=True)
    job_snapshot_hash: Mapped[str | None] = mapped_column(String(64), nullable=True)
    current_version: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    submitted_externally: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now(), nullable=False
    )

    versions: Mapped[list["ApplicationPreparationVersion"]] = relationship(
        back_populates="preparation",
        cascade="all, delete-orphan",
        order_by="ApplicationPreparationVersion.version",
    )
    answers: Mapped[list["ApplicationPreparationAnswer"]] = relationship(
        back_populates="preparation", cascade="all, delete-orphan"
    )


class ApplicationPreparationRun(Base):
    __tablename__ = "application_preparation_runs"
    __table_args__ = (
        Index("ix_application_preparation_runs_preparation_id", "preparation_id"),
        Index("ix_application_preparation_runs_status", "status"),
    )

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    preparation_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("application_preparations.id", ondelete="CASCADE"),
        nullable=False,
    )
    candidate_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("candidate_profile.id", ondelete="CASCADE"),
        nullable=False,
    )
    job_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("jobs.id", ondelete="CASCADE"), nullable=False
    )
    status: Mapped[str] = mapped_column(String(50), nullable=False, default="queued")
    trigger_type: Mapped[str] = mapped_column(String(50), nullable=False, default="manual")
    prompt_name: Mapped[str] = mapped_column(String(100), nullable=False)
    prompt_version: Mapped[str] = mapped_column(String(50), nullable=False)
    schema_version: Mapped[str] = mapped_column(String(50), nullable=False)
    provider: Mapped[str | None] = mapped_column(String(50), nullable=True)
    model_name: Mapped[str | None] = mapped_column(String(100), nullable=True)
    model_version: Mapped[str | None] = mapped_column(String(255), nullable=True)
    usage_metadata: Mapped[dict] = mapped_column(JSONB, nullable=False, default=dict)
    evidence_snapshot: Mapped[list] = mapped_column(JSONB, nullable=False, default=list)
    output_document_ids: Mapped[list] = mapped_column(JSONB, nullable=False, default=list)
    submitted_externally: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    error_code: Mapped[str | None] = mapped_column(String(100), nullable=True)
    error_summary: Mapped[str | None] = mapped_column(Text, nullable=True)
    started_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    completed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )


class ApplicationPreparationVersion(Base):
    __tablename__ = "application_preparation_versions"
    __table_args__ = (
        UniqueConstraint(
            "preparation_id",
            "version",
            name="uq_application_preparation_versions_prep_version",
        ),
        Index("ix_application_preparation_versions_preparation_id", "preparation_id"),
    )

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    preparation_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("application_preparations.id", ondelete="CASCADE"),
        nullable=False,
    )
    version: Mapped[int] = mapped_column(Integer, nullable=False)
    tailored_cv_document_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("documents.id", ondelete="SET NULL"), nullable=True
    )
    cover_letter_document_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("documents.id", ondelete="SET NULL"), nullable=True
    )
    master_cv_document_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("documents.id", ondelete="SET NULL"), nullable=True
    )
    master_cv_sha256: Mapped[str | None] = mapped_column(String(64), nullable=True)
    analysis_snapshot: Mapped[dict] = mapped_column(JSONB, nullable=False, default=dict)
    questions_snapshot: Mapped[list] = mapped_column(JSONB, nullable=False, default=list)
    profile_snapshot_hash: Mapped[str | None] = mapped_column(String(64), nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )

    preparation: Mapped[ApplicationPreparation] = relationship(back_populates="versions")


class ApplicationPreparationAnswer(Base):
    __tablename__ = "application_preparation_answers"
    __table_args__ = (
        UniqueConstraint(
            "preparation_id",
            "version",
            "question_key",
            name="uq_application_preparation_answers_prep_version_key",
        ),
        Index("ix_application_preparation_answers_preparation_id", "preparation_id"),
    )

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    preparation_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("application_preparations.id", ondelete="CASCADE"),
        nullable=False,
    )
    version: Mapped[int] = mapped_column(Integer, nullable=False)
    question_key: Mapped[str] = mapped_column(String(100), nullable=False)
    question_text: Mapped[str] = mapped_column(Text, nullable=False)
    status: Mapped[str] = mapped_column(String(50), nullable=False)
    answer_text: Mapped[str | None] = mapped_column(Text, nullable=True)
    source_evidence_ref: Mapped[str | None] = mapped_column(String(100), nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now(), nullable=False
    )

    preparation: Mapped[ApplicationPreparation] = relationship(back_populates="answers")
