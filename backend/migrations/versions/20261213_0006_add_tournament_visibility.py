# AI-generated: this whole file was written by Claude Code (Claude Opus 5.5),
# in TE-12 (PR #18). Every commit to it is co-authored by Claude. See "AI
# Assistance" in README.md.

"""Add public/private visibility to tournaments

Revision ID: 0006
Revises: 0005
Create Date: 2026-12-13
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0006"
down_revision: str | None = "0005"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    # Existing tournaments become private: their organizers never chose to be
    # listed on the home page. Their links keep working either way.
    op.add_column(
        "tournaments",
        sa.Column(
            "visibility",
            sa.String(length=16),
            nullable=False,
            server_default="private",
        ),
    )


def downgrade() -> None:
    # Batch mode so SQLite (used by the tests) can drop the column too.
    with op.batch_alter_table("tournaments") as batch_op:
        batch_op.drop_column("visibility")
