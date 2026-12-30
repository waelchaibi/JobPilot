"""Add persistent browser session metadata and profile locking.

Revision ID: 0013_persistent_browser
Revises: 0012_application_execution
Create Date: 2026-12-30
"""

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "0013_persistent_browser"
down_revision: Union[str, None] = "0012_application_execution"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        "application_browser_sessions",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("candidate_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("status", sa.String(length=50), nullable=False),
        sa.Column("login_state", sa.String(length=50), nullable=False),
        sa.Column("profile_dir_key", sa.String(length=255), nullable=False),
        sa.Column("current_url", sa.String(length=2048), nullable=True),
        sa.Column("current_host", sa.String(length=255), nullable=True),
        sa.Column("lock_owner", sa.String(length=255), nullable=True),
        sa.Column("lock_acquired_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("lock_expires_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("last_heartbeat_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("last_error_code", sa.String(length=100), nullable=True),
        sa.Column("last_error_summary", sa.Text(), nullable=True),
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
        sa.UniqueConstraint("candidate_id", name="uq_application_browser_sessions_candidate"),
    )


def downgrade() -> None:
    op.drop_table("application_browser_sessions")
