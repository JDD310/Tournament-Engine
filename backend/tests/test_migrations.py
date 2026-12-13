# AI-generated: this whole file was written by Claude Code (Claude Opus 5.5),
# in TE-69 (PR #2), TE-5 (PR #4), TE-6 (PR #5), TE-9 (PR #6), TE-7 (PR #10),
# TE-12 (PR #18). Every commit to it is co-authored by Claude. See "AI
# Assistance" in README.md.

import io
from datetime import datetime, timezone

from alembic import command
from alembic.autogenerate import compare_metadata
from alembic.migration import MigrationContext
from alembic.script import ScriptDirectory
from fastapi.testclient import TestClient
import sqlalchemy as sa
from sqlalchemy import inspect

from app import migrate
from app.config import get_settings
from app.db import Base
from app.main import app


def test_migrations_match_models(engine):
    """Fails if a model changes without a matching migration."""
    with engine.connect() as connection:
        diff = compare_metadata(
            MigrationContext.configure(connection, opts={"compare_type": True}),
            Base.metadata,
        )

    assert diff == []


def test_migrations_are_at_head(engine):
    with engine.connect() as connection:
        current = MigrationContext.configure(connection).get_current_revision()

    head = ScriptDirectory.from_config(migrate.alembic_config()).get_current_head()
    assert current == head


def test_downgrade_to_base_removes_tables(engine):
    with engine.begin() as connection:
        migrate.downgrade(connection, "base")
        assert inspect(connection).get_table_names() == ["alembic_version"]
        migrate.upgrade(connection)
        assert {"tournaments", "teams", "matches"} <= set(
            inspect(connection).get_table_names()
        )


def test_downgrade_from_teams_keeps_tournaments(engine):
    with engine.begin() as connection:
        migrate.downgrade(connection, "0001")
        inspector = inspect(connection)
        assert "teams" not in inspector.get_table_names()
        columns = {c["name"] for c in inspector.get_columns("tournaments")}
        assert "bracket_generated" not in columns
        migrate.upgrade(connection)
        columns = {c["name"] for c in inspect(connection).get_columns("tournaments")}
        assert "bracket_generated" in columns


def test_downgrade_from_matches_keeps_teams(engine):
    with engine.begin() as connection:
        migrate.downgrade(connection, "0002")
        tables = set(inspect(connection).get_table_names())
        assert "matches" not in tables
        assert {"tournaments", "teams"} <= tables
        migrate.upgrade(connection)
        assert "matches" in inspect(connection).get_table_names()


def test_downgrade_from_scores_keeps_matches(engine):
    with engine.begin() as connection:
        migrate.downgrade(connection, "0003")
        inspector = inspect(connection)
        match_columns = {c["name"] for c in inspector.get_columns("matches")}
        assert {"team1_score", "team2_score"}.isdisjoint(match_columns)
        assert "winner_id" in match_columns
        tournament_columns = {c["name"] for c in inspector.get_columns("tournaments")}
        assert "completed_at" not in tournament_columns
        assert "bracket_generated" in tournament_columns
        migrate.upgrade(connection)
        inspector = inspect(connection)
        assert {"team1_score", "team2_score"} <= {
            c["name"] for c in inspector.get_columns("matches")
        }
        assert "completed_at" in {
            c["name"] for c in inspector.get_columns("tournaments")
        }


def test_downgrade_from_swiss_thresholds_keeps_completion(engine):
    with engine.begin() as connection:
        migrate.downgrade(connection, "0004")
        columns = {c["name"] for c in inspect(connection).get_columns("tournaments")}
        assert {"wins_to_advance", "losses_to_eliminate"}.isdisjoint(columns)
        assert "completed_at" in columns
        migrate.upgrade(connection)
        columns = {c["name"] for c in inspect(connection).get_columns("tournaments")}
        assert {"wins_to_advance", "losses_to_eliminate"} <= columns


def test_swiss_tournament_survives_a_downgrade_and_upgrade(engine):
    """Upgrading back to 0005 gives Swiss rows the default thresholds instead
    of NULLs, which would break every Swiss read."""
    tournaments = sa.table(
        "tournaments",
        sa.column("id", sa.String),
        sa.column("name", sa.String),
        sa.column("game", sa.String),
        sa.column("format", sa.String),
        sa.column("admin_token_hash", sa.String),
        sa.column("created_at", sa.DateTime(timezone=True)),
        sa.column("wins_to_advance", sa.Integer),
        sa.column("losses_to_eliminate", sa.Integer),
    )
    row = {
        "name": "Cup",
        "game": "CS2",
        "admin_token_hash": "x" * 64,
        "created_at": datetime(2026, 12, 1, tzinfo=timezone.utc),
    }
    with engine.begin() as connection:
        connection.execute(
            tournaments.insert(),
            [
                {
                    **row,
                    "id": "swiss1",
                    "format": "swiss",
                    "wins_to_advance": 2,
                    "losses_to_eliminate": 4,
                },
                {
                    **row,
                    "id": "single1",
                    "format": "single_elimination",
                    "wins_to_advance": None,
                    "losses_to_eliminate": None,
                },
            ],
        )
        migrate.downgrade(connection, "0004")
        migrate.upgrade(connection)
        selected = connection.execute(
            sa.select(
                tournaments.c.id,
                tournaments.c.wins_to_advance,
                tournaments.c.losses_to_eliminate,
            )
        ).all()
        rows = {tid: (wins, losses) for tid, wins, losses in selected}
    assert rows == {"swiss1": (3, 3), "single1": (None, None)}


def test_downgrade_from_visibility_keeps_swiss_thresholds(engine):
    with engine.begin() as connection:
        migrate.downgrade(connection, "0005")
        columns = {c["name"] for c in inspect(connection).get_columns("tournaments")}
        assert "visibility" not in columns
        assert {"wins_to_advance", "losses_to_eliminate"} <= columns
        migrate.upgrade(connection)
        columns = {c["name"] for c in inspect(connection).get_columns("tournaments")}
        assert "visibility" in columns


def test_existing_tournaments_become_private(engine):
    """Tournaments created before 0006 were never chosen to be listed."""
    tournaments = sa.table(
        "tournaments",
        sa.column("id", sa.String),
        sa.column("name", sa.String),
        sa.column("game", sa.String),
        sa.column("format", sa.String),
        sa.column("admin_token_hash", sa.String),
        sa.column("created_at", sa.DateTime(timezone=True)),
        sa.column("visibility", sa.String),
    )
    with engine.begin() as connection:
        migrate.downgrade(connection, "0005")
        connection.execute(
            tournaments.insert().values(
                id="old1",
                name="Cup",
                game="CS2",
                format="single_elimination",
                admin_token_hash="x" * 64,
                created_at=datetime(2026, 12, 1, tzinfo=timezone.utc),
            )
        )
        migrate.upgrade(connection)
        visibility = connection.execute(
            sa.select(tournaments.c.visibility).where(tournaments.c.id == "old1")
        ).scalar_one()
    assert visibility == "private"


def test_offline_sql_for_postgres(monkeypatch):
    """Render the Postgres DDL without needing a database."""
    monkeypatch.setenv("DATABASE_URL", "postgresql://user:pw@localhost/te")
    get_settings.cache_clear()
    buffer = io.StringIO()
    config = migrate.alembic_config()
    config.output_buffer = buffer
    try:
        command.upgrade(config, "head", sql=True)
    finally:
        get_settings.cache_clear()

    sql = buffer.getvalue()
    assert "CREATE TABLE tournaments" in sql
    assert "created_at TIMESTAMP WITH TIME ZONE NOT NULL" in sql
    assert "CREATE TABLE alembic_version" in sql
    assert "CREATE TABLE teams" in sql
    assert "id SERIAL NOT NULL" in sql
    assert (
        "FOREIGN KEY(tournament_id) REFERENCES tournaments (id) ON DELETE CASCADE"
        in sql
    )
    assert "ADD COLUMN bracket_generated BOOLEAN DEFAULT false NOT NULL" in sql
    assert "CREATE TABLE matches" in sql
    assert "FOREIGN KEY(next_match_id) REFERENCES matches (id)" in sql
    assert "FOREIGN KEY(winner_id) REFERENCES teams (id)" in sql
    assert "ALTER TABLE matches ADD COLUMN team1_score INTEGER" in sql
    assert "ALTER TABLE matches ADD COLUMN team2_score INTEGER" in sql
    assert (
        "ALTER TABLE tournaments ADD COLUMN completed_at TIMESTAMP WITH TIME ZONE"
        in sql
    )
    assert "ALTER TABLE tournaments ADD COLUMN wins_to_advance INTEGER" in sql
    assert "ALTER TABLE tournaments ADD COLUMN losses_to_eliminate INTEGER" in sql
    assert (
        "ALTER TABLE tournaments ADD COLUMN visibility VARCHAR(16) "
        "DEFAULT 'private' NOT NULL" in sql
    )


def test_app_startup_does_not_create_tables(monkeypatch):
    def fail(*args, **kwargs):
        raise AssertionError("create_all must not run at startup")

    monkeypatch.setattr(Base.metadata, "create_all", fail)

    with TestClient(app) as client:
        assert client.get("/api/health").json() == {"status": "ok"}
