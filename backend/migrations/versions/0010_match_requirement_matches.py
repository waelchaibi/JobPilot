"""Store structured requirement relationship records on job matches.

Revision ID: 0010_match_requirement_matches
Revises: 0009_match_missing_skills
Create Date: 2026-12-24
"""

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "0010_match_requirement_matches"
down_revision: Union[str, None] = "0009_match_missing_skills"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column(
        "job_matches",
        sa.Column(
            "requirement_matches",
            postgresql.JSONB(astext_type=sa.Text()),
            nullable=False,
            server_default=sa.text("'[]'::jsonb"),
        ),
    )


def downgrade() -> None:
    op.drop_column("job_matches", "requirement_matches")
