"""Create match run and job match history tables.

Revision ID: 0004_job_matches
Revises: 0003_job_requirements
Create Date: 2026-12-23
"""

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "0004_job_matches"
down_revision: Union[str, None] = "0003_job_requirements"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        "match_runs",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("job_id", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column("status", sa.String(length=50), nullable=False),
        sa.Column("trigger_type", sa.String(length=50), nullable=False),
        sa.Column("scoring_version", sa.String(length=50), nullable=False),
        sa.Column("started_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("completed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("matches_created", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("error_code", sa.String(length=100), nullable=True),
        sa.Column("error_summary", sa.Text(), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.ForeignKeyConstraint(["job_id"], ["jobs.id"], ondelete="CASCADE"),
    )
    op.create_index("ix_match_runs_status", "match_runs", ["status"])
    op.create_index("ix_match_runs_created_at", "match_runs", ["created_at"])
    op.create_index("ix_match_runs_job_id", "match_runs", ["job_id"])

    op.create_table(
        "job_matches",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("job_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("candidate_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("match_run_id", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column("overall_score", sa.Float(), nullable=True),
        sa.Column("coverage", sa.Float(), nullable=False),
        sa.Column("score_breakdown", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column("strengths", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column("gaps", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column("unknowns", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column("concerns", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column("evidence_refs", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column("recommendation", sa.String(length=50), nullable=False),
        sa.Column("scoring_version", sa.String(length=50), nullable=False),
        sa.Column("profile_snapshot_version", sa.String(length=64), nullable=False),
        sa.Column("job_snapshot_version", sa.String(length=64), nullable=False),
        sa.Column("weights_snapshot", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column("score_disclaimer", sa.Text(), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.ForeignKeyConstraint(["job_id"], ["jobs.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["candidate_id"], ["candidate_profile.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["match_run_id"], ["match_runs.id"], ondelete="SET NULL"),
    )
    op.create_index(
        "ix_job_matches_candidate_score", "job_matches", ["candidate_id", "overall_score"]
    )
    op.create_index("ix_job_matches_job_id", "job_matches", ["job_id"])
    op.create_index("ix_job_matches_created_at", "job_matches", ["created_at"])
    op.create_index(
        "ix_job_matches_candidate_job",
        "job_matches",
        ["candidate_id", "job_id", "created_at"],
    )


def downgrade() -> None:
    op.drop_index("ix_job_matches_candidate_job", table_name="job_matches")
    op.drop_index("ix_job_matches_created_at", table_name="job_matches")
    op.drop_index("ix_job_matches_job_id", table_name="job_matches")
    op.drop_index("ix_job_matches_candidate_score", table_name="job_matches")
    op.drop_table("job_matches")
    op.drop_index("ix_match_runs_job_id", table_name="match_runs")
    op.drop_index("ix_match_runs_created_at", table_name="match_runs")
    op.drop_index("ix_match_runs_status", table_name="match_runs")
    op.drop_table("match_runs")
