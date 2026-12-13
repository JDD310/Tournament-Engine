"""Shared fixtures, and the guards that keep the tests off real databases.

Tests run against in-memory SQLite by default so they need no setup. Set
TEST_DATABASE_URL to run them against a real Postgres database instead. CI
does both (.github/workflows/tests.yml), the Postgres run against a throwaway
container.

The ``engine`` fixture drops every table when a test finishes, so
TEST_DATABASE_URL must point at a database nobody needs. Two guards:

* pytest refuses to start if TEST_DATABASE_URL names the same database as the
  app's DATABASE_URL (from the environment, backend/.env or the repo-root .env,
  or the app's default).
* DATABASE_URL is replaced with the test database before the app is imported,
  so code that uses the app's own engine (app.db) can only reach the test
  database, never the one in .env.
"""

import os
from pathlib import Path

import pytest
from sqlalchemy.engine import make_url
from sqlalchemy.exc import ArgumentError

from app.config import Settings, get_settings, normalize_database_url

BACKEND_DIR = Path(__file__).resolve().parent.parent

TEST_DATABASE_URL = os.environ.get("TEST_DATABASE_URL")

LOCAL_HOSTS = {"", "localhost", "127.0.0.1", "::1"}


def database_identity(url: str) -> tuple:
    """The parts of ``url`` that pick a database: backend, host, port and name.

    User, password, driver and query string are ignored. Local host names
    count as one, and a Neon pooled host (``ep-x-pooler.…``) as its direct
    host (``ep-x.…``), since both reach the same database.
    """
    parsed = make_url(normalize_database_url(url))
    backend = parsed.get_backend_name()
    host = (parsed.host or "").lower()
    if host in LOCAL_HOSTS:
        host = "localhost"
    label, dot, rest = host.partition(".")
    host = label.removesuffix("-pooler") + dot + rest
    port = parsed.port or (5432 if backend == "postgresql" else None)
    return backend, host, port, parsed.database or ""


def same_database(url: str, other: str) -> bool:
    """Whether two URLs reach the same database. In-memory SQLite never does."""
    try:
        identity = database_identity(url)
        if identity[0] == "sqlite" and identity[3] in ("", ":memory:"):
            return False
        return identity == database_identity(other)
    except (ArgumentError, ValueError):
        return False


def is_postgres(url: str | None) -> bool:
    if not url:
        return False
    try:
        return make_url(normalize_database_url(url)).get_backend_name() == "postgresql"
    except (ArgumentError, ValueError):
        return False


# Read before DATABASE_URL is replaced below. Settings gives the environment
# variable if it is set, otherwise the value in the given .env file, otherwise
# the app's default.
APP_DATABASE_URLS = {
    Settings(_env_file=env_file).database_url
    for env_file in (BACKEND_DIR / ".env", BACKEND_DIR.parent / ".env")
}
os.environ["DATABASE_URL"] = TEST_DATABASE_URL or "sqlite://"
# In case anything read the settings already: app.db builds its engine from
# them on import, just below.
get_settings.cache_clear()

from fastapi.testclient import TestClient  # noqa: E402
from sqlalchemy import create_engine  # noqa: E402
from sqlalchemy.orm import sessionmaker  # noqa: E402
from sqlalchemy.pool import StaticPool  # noqa: E402

from app import migrate  # noqa: E402
from app.db import get_db  # noqa: E402
from app.main import app  # noqa: E402

# Node ids of skipped tests and modules, for --require-postgres.
SKIPPED: list[str] = []


def pytest_addoption(parser):
    parser.addoption(
        "--require-postgres",
        action="store_true",
        help=(
            "Fail unless TEST_DATABASE_URL is a Postgres database and no test "
            "is skipped, so the Postgres-only tests can't be skipped silently. "
            "CI uses this."
        ),
    )


def pytest_configure(config):
    if TEST_DATABASE_URL and any(
        same_database(TEST_DATABASE_URL, url) for url in APP_DATABASE_URLS
    ):
        raise pytest.UsageError(
            "TEST_DATABASE_URL names the app's own database (DATABASE_URL from "
            "the environment or a .env file, or its default). The tests drop "
            "every table when they finish, so point TEST_DATABASE_URL at a "
            "separate, throwaway database."
        )
    if config.getoption("require_postgres") and not is_postgres(TEST_DATABASE_URL):
        raise pytest.UsageError(
            "--require-postgres needs TEST_DATABASE_URL set to a Postgres database."
        )


def pytest_runtest_logreport(report):
    if report.skipped and not hasattr(report, "wasxfail"):
        SKIPPED.append(report.nodeid)


def pytest_collectreport(report):
    # A whole module skipped at import, e.g. by pytest.importorskip.
    if report.skipped:
        SKIPPED.append(report.nodeid)


def pytest_terminal_summary(terminalreporter, config):
    if config.getoption("require_postgres") and SKIPPED:
        terminalreporter.section("--require-postgres", sep="=", red=True)
        terminalreporter.write_line(
            f"{len(SKIPPED)} skipped, and --require-postgres allows none:"
        )
        for nodeid in SKIPPED:
            terminalreporter.write_line(f"  {nodeid}")


def pytest_sessionfinish(session):
    if (
        session.config.getoption("require_postgres")
        and SKIPPED
        and session.exitstatus
        in (pytest.ExitCode.OK, pytest.ExitCode.NO_TESTS_COLLECTED)
    ):
        session.exitstatus = pytest.ExitCode.TESTS_FAILED


@pytest.fixture
def engine():
    if TEST_DATABASE_URL:
        engine = create_engine(normalize_database_url(TEST_DATABASE_URL))
    else:
        engine = create_engine(
            "sqlite://",
            connect_args={"check_same_thread": False},
            poolclass=StaticPool,
        )
    # Build the schema the same way production does: from the migrations.
    with engine.begin() as connection:
        migrate.upgrade(connection)
    yield engine
    with engine.begin() as connection:
        migrate.downgrade(connection, "base")
    engine.dispose()


@pytest.fixture
def db_session(engine):
    TestSession = sessionmaker(bind=engine, expire_on_commit=False)
    with TestSession() as session:
        yield session


@pytest.fixture
def client(engine):
    TestSession = sessionmaker(bind=engine, autoflush=False, expire_on_commit=False)

    def override_get_db():
        with TestSession() as session:
            yield session

    app.dependency_overrides[get_db] = override_get_db
    # Not used as a context manager, so no lifespan/startup hooks run. The
    # schema comes from the migrations applied by the engine fixture.
    yield TestClient(app)
    app.dependency_overrides.clear()
