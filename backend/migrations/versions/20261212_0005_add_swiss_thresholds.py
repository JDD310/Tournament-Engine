# AI-generated: this whole file was written by Claude Code (Claude Opus 5.5),
# in TE-7 (PR #10). Every commit to it is co-authored by Claude. See "AI
# Assistance" in README.md.

"""Add Swiss win/loss thresholds to tournaments

Revision ID: 0005
Revises: 0004
Create Date: 2026-12-12
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0005"
down_revision: str | None = "0004"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    # NULL for single-elimination tournaments.
    op.add_column(
        "tournaments", sa.Column("wins_to_advance", sa.Integer(), nullable=True)
    )
    op.add_column(
        "tournaments", sa.Column("losses_to_eliminate", sa.Integer(), nullable=True)
    )
    # Swiss tournaments can only exist here after a downgrade from this
    # revision and an upgrade back, which loses their thresholds. Give them
    # the defaults so the app can still read them (NULL thresholds would make
    # every Swiss read fail). Custom thresholds are not recovered.
    op.execute(
        "UPDATE tournaments SET wins_to_advance = 3, losses_to_eliminate = 3 "
        "WHERE format = 'swiss'"
    )


def downgrade() -> None:
    # Drops the Swiss thresholds. Swiss tournaments stay (the code at 0004
    # can't serve them); upgrading again resets their thresholds to 3 and 3.
    # Batch mode so SQLite (used by the tests) can drop the columns too.
    with op.batch_alter_table("tournaments") as batch_op:
        batch_op.drop_column("losses_to_eliminate")
        batch_op.drop_column("wins_to_advance")
