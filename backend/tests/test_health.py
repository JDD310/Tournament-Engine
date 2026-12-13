# AI-generated: this whole file was written by Claude Code (Claude Opus 5.5),
# in TE-16 (PR #13). Every commit to it is co-authored by Claude. See "AI
# Assistance" in README.md.

"""The health endpoints: /api/health (process up) and /api/health/ready
(database reachable and migrated), which the deploy checks before a new
revision gets traffic."""

from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from app import migrate
from app.db import get_db
from app.main import app


def test_health_is_ok(client):
    response = client.get("/api/health")

    assert response.status_code == 200
    assert response.json() == {"status": "ok"}


def test_ready_when_the_database_is_at_the_newest_migration(client):
    response = client.get("/api/health/ready")

    assert response.status_code == 200
    assert response.json() == {"status": "ok"}


def test_head_revision_is_the_newest_migration(engine):
    with engine.connect() as connection:
        current = connection.exec_driver_sql(
            "SELECT version_num FROM alembic_version"
        ).scalar_one()

    assert migrate.head_revision() == current


def test_not_ready_when_a_migration_has_not_run(client, engine):
    with engine.begin() as connection:
        migrate.downgrade(connection, "-1")

    response = client.get("/api/health/ready")

    assert response.status_code == 503
    assert response.json() == {
        "status": "unavailable",
        "detail": "The database schema does not match this version of the app.",
    }


def test_not_ready_when_every_migration_was_undone(client, engine):
    with engine.begin() as connection:
        migrate.downgrade(connection, "base")

    response = client.get("/api/health/ready")

    assert response.status_code == 503
    assert (
        response.json()["detail"]
        == "The database schema does not match this version of the app."
    )


def test_not_ready_on_a_database_that_was_never_migrated(client, engine):
    # A fresh database has no alembic_version table at all. That's a schema
    # problem, not an unreachable database.
    with engine.begin() as connection:
        migrate.downgrade(connection, "base")
        connection.exec_driver_sql("DROP TABLE alembic_version")

    response = client.get("/api/health/ready")

    assert response.status_code == 503
    assert (
        response.json()["detail"]
        == "The database schema does not match this version of the app."
    )


def test_not_ready_when_the_database_is_unreachable(client, tmp_path):
    # A SQLite file in a directory that doesn't exist can't be opened.
    broken = create_engine(f"sqlite:///{tmp_path / 'missing' / 'te.db'}")
    BrokenSession = sessionmaker(bind=broken)

    def unreachable_db():
        with BrokenSession() as session:
            yield session

    app.dependency_overrides[get_db] = unreachable_db
    try:
        response = client.get("/api/health/ready")
    finally:
        broken.dispose()

    assert response.status_code == 503
    assert response.json() == {
        "status": "unavailable",
        "detail": "The database is unreachable.",
    }
    # No driver error text, host or file name in the public response.
    assert "missing" not in response.text
