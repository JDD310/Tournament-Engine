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
    # NULL for single-elimination tournaments, which is every existing row.
    op.add_column(
        "tournaments", sa.Column("wins_to_advance", sa.Integer(), nullable=True)
    )
    op.add_column(
        "tournaments", sa.Column("losses_to_eliminate", sa.Integer(), nullable=True)
    )


def downgrade() -> None:
    # Batch mode so SQLite (used by the tests) can drop the columns too.
    with op.batch_alter_table("tournaments") as batch_op:
        batch_op.drop_column("losses_to_eliminate")
        batch_op.drop_column("wins_to_advance")
