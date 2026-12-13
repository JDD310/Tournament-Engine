# AI-generated: this whole file was written by Claude Code (Claude Opus 5.5),
# in TE-69 (PR #2), TE-16 (PR #13). Every commit to it is co-authored by
# Claude. See "AI Assistance" in README.md.

"""Run database migrations.

Deploys should run ``python -m app.migrate`` (from ``backend/``) before
starting the app. It is the same as ``alembic upgrade head``.
"""

from functools import lru_cache
from pathlib import Path

from alembic import command
from alembic.config import Config
from alembic.script import ScriptDirectory
from sqlalchemy.engine import Connection

ALEMBIC_INI = Path(__file__).resolve().parent.parent / "alembic.ini"


def alembic_config(connection: Connection | None = None) -> Config:
    config = Config(str(ALEMBIC_INI))
    if connection is not None:
        config.attributes["connection"] = connection
    return config


def upgrade(connection: Connection | None = None, revision: str = "head") -> None:
    """Migrate to ``revision``. Uses DATABASE_URL unless a connection is given."""
    command.upgrade(alembic_config(connection), revision)


def downgrade(connection: Connection, revision: str) -> None:
    command.downgrade(alembic_config(connection), revision)


@lru_cache
def head_revision() -> str:
    """The newest migration this code ships with, read from the migration
    files (no database needed)."""
    return ScriptDirectory.from_config(alembic_config()).get_current_head()


if __name__ == "__main__":
    upgrade()
