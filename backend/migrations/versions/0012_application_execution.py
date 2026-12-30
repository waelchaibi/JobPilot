"""Add application execution policy, runs, mappings, and evidence.

Revision ID: 0012_application_execution
Revises: 0011_application_preparation
Create Date: 2026-12-30
"""

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "0012_application_execution"
down_revision: Union[str, None] = "0011_application_preparation"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        "application_execution_policies",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("candidate_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("mode", sa.String(length=50), nullable=False),
        sa.Column("paused", sa.Boolean(), nullable=False, server_default=sa.text("false")),
        sa.Column("disabled", sa.Boolean(), nullable=False, server_default=sa.text("false")),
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
        sa.UniqueConstraint("candidate_id", name="uq_application_execution_policies_candidate"),
    )

    op.create_table(
        "application_executions",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("candidate_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("job_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("preparation_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("preparation_version", sa.Integer(), nullable=False),
        sa.Column("application_id", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column("adapter_key", sa.String(length=50), nullable=False),
        sa.Column("destination_url", sa.String(length=2048), nullable=False),
        sa.Column("status", sa.String(length=50), nullable=False),
        sa.Column("authorization_mode", sa.String(length=50), nullable=True),
        sa.Column("authorized_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("profile_snapshot_hash", sa.String(length=64), nullable=True),
        sa.Column("preparation_snapshot_hash", sa.String(length=64), nullable=True),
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
        sa.ForeignKeyConstraint(
            ["preparation_id"], ["application_preparations.id"], ondelete="CASCADE"
        ),
        sa.ForeignKeyConstraint(["application_id"], ["applications.id"], ondelete="SET NULL"),
        sa.UniqueConstraint("candidate_id", "job_id", name="uq_application_executions_candidate_job"),
    )
    op.create_index(
        "ix_application_executions_candidate_status",
        "application_executions",
        ["candidate_id", "status"],
    )
    op.create_index("ix_application_executions_job_id", "application_executions", ["job_id"])

    op.create_table(
        "application_execution_runs",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("execution_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("candidate_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("job_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("action", sa.String(length=50), nullable=False),
        sa.Column("status", sa.String(length=50), nullable=False),
        sa.Column("trigger_type", sa.String(length=50), nullable=False),
        sa.Column("adapter_key", sa.String(length=50), nullable=False),
        sa.Column("celery_task_id", sa.String(length=255), nullable=True),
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
            ["execution_id"], ["application_executions.id"], ondelete="CASCADE"
        ),
        sa.ForeignKeyConstraint(["candidate_id"], ["candidate_profile.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["job_id"], ["jobs.id"], ondelete="CASCADE"),
    )
    op.create_index(
        "ix_application_execution_runs_execution_id",
        "application_execution_runs",
        ["execution_id"],
    )
    op.create_index(
        "ix_application_execution_runs_status", "application_execution_runs", ["status"]
    )

    op.create_table(
        "application_execution_forms",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("execution_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("run_id", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column("form_snapshot", postgresql.JSONB(), nullable=False, server_default="{}"),
        sa.Column("page_url", sa.String(length=2048), nullable=True),
        sa.Column("challenge_kind", sa.String(length=50), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.ForeignKeyConstraint(
            ["execution_id"], ["application_executions.id"], ondelete="CASCADE"
        ),
        sa.ForeignKeyConstraint(
            ["run_id"], ["application_execution_runs.id"], ondelete="SET NULL"
        ),
    )
    op.create_index(
        "ix_application_execution_forms_execution_id",
        "application_execution_forms",
        ["execution_id"],
    )

    op.create_table(
        "application_execution_mappings",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("execution_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("field_key", sa.String(length=100), nullable=False),
        sa.Column("field_label", sa.Text(), nullable=False),
        sa.Column("status", sa.String(length=50), nullable=False),
        sa.Column("source_kind", sa.String(length=50), nullable=True),
        sa.Column("source_ref", sa.String(length=100), nullable=True),
        sa.Column("value_present", sa.Boolean(), nullable=False, server_default=sa.text("false")),
        sa.Column("mapped_value", sa.Text(), nullable=True),
        sa.Column("required", sa.Boolean(), nullable=False, server_default=sa.text("false")),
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
            ["execution_id"], ["application_executions.id"], ondelete="CASCADE"
        ),
        sa.UniqueConstraint(
            "execution_id", "field_key", name="uq_application_execution_mappings_field"
        ),
    )
    op.create_index(
        "ix_application_execution_mappings_execution_id",
        "application_execution_mappings",
        ["execution_id"],
    )

    op.create_table(
        "application_execution_interventions",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("execution_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("kind", sa.String(length=50), nullable=False),
        sa.Column("status", sa.String(length=50), nullable=False),
        sa.Column("payload", postgresql.JSONB(), nullable=False, server_default="{}"),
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
            ["execution_id"], ["application_executions.id"], ondelete="CASCADE"
        ),
    )
    op.create_index(
        "ix_application_execution_interventions_execution_id",
        "application_execution_interventions",
        ["execution_id"],
    )

    op.create_table(
        "application_execution_evidence",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("execution_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("kind", sa.String(length=50), nullable=False),
        sa.Column("confirmation_id", sa.String(length=100), nullable=True),
        sa.Column("final_url", sa.String(length=2048), nullable=True),
        sa.Column("storage_key", sa.String(length=255), nullable=True),
        sa.Column("reliable", sa.Boolean(), nullable=False, server_default=sa.text("false")),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.ForeignKeyConstraint(
            ["execution_id"], ["application_executions.id"], ondelete="CASCADE"
        ),
    )
    op.create_index(
        "ix_application_execution_evidence_execution_id",
        "application_execution_evidence",
        ["execution_id"],
    )


def downgrade() -> None:
    op.drop_index(
        "ix_application_execution_evidence_execution_id",
        table_name="application_execution_evidence",
    )
    op.drop_table("application_execution_evidence")
    op.drop_index(
        "ix_application_execution_interventions_execution_id",
        table_name="application_execution_interventions",
    )
    op.drop_table("application_execution_interventions")
    op.drop_index(
        "ix_application_execution_mappings_execution_id",
        table_name="application_execution_mappings",
    )
    op.drop_table("application_execution_mappings")
    op.drop_index(
        "ix_application_execution_forms_execution_id",
        table_name="application_execution_forms",
    )
    op.drop_table("application_execution_forms")
    op.drop_index("ix_application_execution_runs_status", table_name="application_execution_runs")
    op.drop_index(
        "ix_application_execution_runs_execution_id", table_name="application_execution_runs"
    )
    op.drop_table("application_execution_runs")
    op.drop_index("ix_application_executions_job_id", table_name="application_executions")
    op.drop_index(
        "ix_application_executions_candidate_status", table_name="application_executions"
    )
    op.drop_table("application_executions")
    op.drop_table("application_execution_policies")
