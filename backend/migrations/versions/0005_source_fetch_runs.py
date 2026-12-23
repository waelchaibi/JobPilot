"""Add source fetch runs and last successful fetch timestamps.

Revision ID: 0005_source_fetch_runs
Revises: 0004_job_matches
Create Date: 2026-12-23
"""

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "0005_source_fetch_runs"
down_revision: Union[str, None] = "0004_job_matches"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column(
        "job_sources",
        sa.Column("last_success_at", sa.DateTime(timezone=True), nullable=True),
    )
    op.create_table(
        "source_fetch_runs",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("source_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("status", sa.String(length=50), nullable=False),
        sa.Column("trigger_type", sa.String(length=50), nullable=False),
        sa.Column("celery_task_id", sa.String(length=255), nullable=True),
        sa.Column("started_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("completed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("fetched_count", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("created_count", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("updated_count", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("skipped_count", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("error_code", sa.String(length=100), nullable=True),
        sa.Column("error_summary", sa.Text(), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.ForeignKeyConstraint(["source_id"], ["job_sources.id"], ondelete="CASCADE"),
    )
    op.create_index("ix_source_fetch_runs_source_id", "source_fetch_runs", ["source_id"])
    op.create_index("ix_source_fetch_runs_status", "source_fetch_runs", ["status"])
    op.create_index("ix_source_fetch_runs_created_at", "source_fetch_runs", ["created_at"])


def downgrade() -> None:
    op.drop_index("ix_source_fetch_runs_created_at", table_name="source_fetch_runs")
    op.drop_index("ix_source_fetch_runs_status", table_name="source_fetch_runs")
    op.drop_index("ix_source_fetch_runs_source_id", table_name="source_fetch_runs")
    op.drop_table("source_fetch_runs")
    op.drop_column("job_sources", "last_success_at")
