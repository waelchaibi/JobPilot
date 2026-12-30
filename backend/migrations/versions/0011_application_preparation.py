"""Add application preparation records, runs, versions, and answers.

Revision ID: 0011_application_preparation
Revises: 0010_match_requirement_matches
Create Date: 2026-12-30
"""

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "0011_application_preparation"
down_revision: Union[str, None] = "0010_match_requirement_matches"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        "application_preparations",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("candidate_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("job_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("application_id", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column("status", sa.String(length=50), nullable=False),
        sa.Column("profile_snapshot_hash", sa.String(length=64), nullable=True),
        sa.Column("job_snapshot_hash", sa.String(length=64), nullable=True),
        sa.Column("current_version", sa.Integer(), nullable=False, server_default="0"),
        sa.Column(
            "submitted_externally",
            sa.Boolean(),
            nullable=False,
            server_default=sa.text("false"),
        ),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.ForeignKeyConstraint(["candidate_id"], ["candidate_profile.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["job_id"], ["jobs.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["application_id"], ["applications.id"], ondelete="SET NULL"),
        sa.UniqueConstraint("candidate_id", "job_id", name="uq_application_preparations_candidate_job"),
    )
    op.create_index(
        "ix_application_preparations_candidate_status",
        "application_preparations",
        ["candidate_id", "status"],
    )
    op.create_index("ix_application_preparations_job_id", "application_preparations", ["job_id"])

    op.create_table(
        "application_preparation_runs",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("preparation_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("candidate_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("job_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("status", sa.String(length=50), nullable=False),
        sa.Column("trigger_type", sa.String(length=50), nullable=False),
        sa.Column("prompt_name", sa.String(length=100), nullable=False),
        sa.Column("prompt_version", sa.String(length=50), nullable=False),
        sa.Column("schema_version", sa.String(length=50), nullable=False),
        sa.Column("provider", sa.String(length=50), nullable=True),
        sa.Column("model_name", sa.String(length=100), nullable=True),
        sa.Column("model_version", sa.String(length=255), nullable=True),
        sa.Column("usage_metadata", postgresql.JSONB(), nullable=False, server_default="{}"),
        sa.Column("evidence_snapshot", postgresql.JSONB(), nullable=False, server_default="[]"),
        sa.Column("output_document_ids", postgresql.JSONB(), nullable=False, server_default="[]"),
        sa.Column(
            "submitted_externally",
            sa.Boolean(),
            nullable=False,
            server_default=sa.text("false"),
        ),
        sa.Column("error_code", sa.String(length=100), nullable=True),
        sa.Column("error_summary", sa.Text(), nullable=True),
        sa.Column("started_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("completed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.ForeignKeyConstraint(
            ["preparation_id"], ["application_preparations.id"], ondelete="CASCADE"
        ),
        sa.ForeignKeyConstraint(["candidate_id"], ["candidate_profile.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["job_id"], ["jobs.id"], ondelete="CASCADE"),
    )
    op.create_index(
        "ix_application_preparation_runs_preparation_id",
        "application_preparation_runs",
        ["preparation_id"],
    )
    op.create_index(
        "ix_application_preparation_runs_status", "application_preparation_runs", ["status"]
    )

    op.add_column(
        "documents",
        sa.Column("preparation_id", postgresql.UUID(as_uuid=True), nullable=True),
    )
    op.create_foreign_key(
        "fk_documents_preparation_id",
        "documents",
        "application_preparations",
        ["preparation_id"],
        ["id"],
        ondelete="SET NULL",
    )
    op.create_index("ix_documents_preparation_id", "documents", ["preparation_id"])

    op.create_table(
        "application_preparation_versions",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("preparation_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("version", sa.Integer(), nullable=False),
        sa.Column("tailored_cv_document_id", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column("cover_letter_document_id", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column("master_cv_document_id", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column("master_cv_sha256", sa.String(length=64), nullable=True),
        sa.Column("analysis_snapshot", postgresql.JSONB(), nullable=False, server_default="{}"),
        sa.Column("questions_snapshot", postgresql.JSONB(), nullable=False, server_default="[]"),
        sa.Column("profile_snapshot_hash", sa.String(length=64), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.ForeignKeyConstraint(
            ["preparation_id"], ["application_preparations.id"], ondelete="CASCADE"
        ),
        sa.ForeignKeyConstraint(["tailored_cv_document_id"], ["documents.id"], ondelete="SET NULL"),
        sa.ForeignKeyConstraint(["cover_letter_document_id"], ["documents.id"], ondelete="SET NULL"),
        sa.ForeignKeyConstraint(["master_cv_document_id"], ["documents.id"], ondelete="SET NULL"),
        sa.UniqueConstraint(
            "preparation_id", "version", name="uq_application_preparation_versions_prep_version"
        ),
    )
    op.create_index(
        "ix_application_preparation_versions_preparation_id",
        "application_preparation_versions",
        ["preparation_id"],
    )

    op.create_table(
        "application_preparation_answers",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("preparation_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("version", sa.Integer(), nullable=False),
        sa.Column("question_key", sa.String(length=100), nullable=False),
        sa.Column("question_text", sa.Text(), nullable=False),
        sa.Column("status", sa.String(length=50), nullable=False),
        sa.Column("answer_text", sa.Text(), nullable=True),
        sa.Column("source_evidence_ref", sa.String(length=100), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.ForeignKeyConstraint(
            ["preparation_id"], ["application_preparations.id"], ondelete="CASCADE"
        ),
        sa.UniqueConstraint(
            "preparation_id",
            "version",
            "question_key",
            name="uq_application_preparation_answers_prep_version_key",
        ),
    )
    op.create_index(
        "ix_application_preparation_answers_preparation_id",
        "application_preparation_answers",
        ["preparation_id"],
    )


def downgrade() -> None:
    op.drop_index(
        "ix_application_preparation_answers_preparation_id",
        table_name="application_preparation_answers",
    )
    op.drop_table("application_preparation_answers")
    op.drop_index(
        "ix_application_preparation_versions_preparation_id",
        table_name="application_preparation_versions",
    )
    op.drop_table("application_preparation_versions")
    op.drop_index("ix_documents_preparation_id", table_name="documents")
    op.drop_constraint("fk_documents_preparation_id", "documents", type_="foreignkey")
    op.drop_column("documents", "preparation_id")
    op.drop_index("ix_application_preparation_runs_status", table_name="application_preparation_runs")
    op.drop_index(
        "ix_application_preparation_runs_preparation_id",
        table_name="application_preparation_runs",
    )
    op.drop_table("application_preparation_runs")
    op.drop_index("ix_application_preparations_job_id", table_name="application_preparations")
    op.drop_index(
        "ix_application_preparations_candidate_status", table_name="application_preparations"
    )
    op.drop_table("application_preparations")
