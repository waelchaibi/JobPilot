"""Store missing required and preferred skills on match explanations.

Revision ID: 0009_match_missing_skills
Revises: 0008_job_intelligence_engine
Create Date: 2026-12-24
"""

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "0009_match_missing_skills"
down_revision: Union[str, None] = "0008_job_intelligence_engine"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column(
        "job_matches",
        sa.Column(
            "missing_required_skills",
            postgresql.JSONB(astext_type=sa.Text()),
            nullable=False,
            server_default=sa.text("'[]'::jsonb"),
        ),
    )
    op.add_column(
        "job_matches",
        sa.Column(
            "missing_preferred_skills",
            postgresql.JSONB(astext_type=sa.Text()),
            nullable=False,
            server_default=sa.text("'[]'::jsonb"),
        ),
    )


def downgrade() -> None:
    op.drop_column("job_matches", "missing_preferred_skills")
    op.drop_column("job_matches", "missing_required_skills")
