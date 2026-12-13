# AI-generated: this whole file was written by Claude Code (Claude Opus 5.5),
# in TE-4 (PR #1), TE-69 (PR #2), TE-15 (PR #12), TE-16 (PR #13), TE-11 (PR
# #17). Every commit to it is co-authored by Claude. See "AI Assistance" in
# README.md.

"""Shared fixtures, and the guards that keep the tests off real databases.

Tests run against in-memory SQLite by default so they need no setup. Set
TEST_DATABASE_URL to run them against a real Postgres database instead. CI
does both (.github/workflows/tests.yml), the Postgres run against a throwaway
container.

The ``engine`` fixture drops every table when a test finishes, so
TEST_DATABASE_URL must point at a database nobody needs. Two guards:

* pytest refuses to start if TEST_DATABASE_URL can reach a database the app
  is configured with: DATABASE_URL from the environment, from backend/.env,
  the repo-root .env or the .env where pytest runs, or the app's default. Each
  source is checked on its own, and Postgres URLs are resolved the way libpq
  resolves them (query parameters, PG* environment variables, defaults).
* DATABASE_URL is replaced with the test database before the app is imported,
  so code that uses the app's own engine (app.db) can only reach the test
  database, never the one in .env.

The guard only knows the URLs above. It treats the usual local names
(localhost, 127.0.0.1, ::1, 0.0.0.0, host.docker.internal) as one host, but it
can't tell that two other host names, or a name and an IP address, are the
same server, and it doesn't read pg_service.conf.
"""

import getpass
import os
from pathlib import Path

import psycopg
import pytest
from dotenv import dotenv_values
from psycopg.conninfo import make_conninfo
from psycopg.pq import Conninfo
from sqlalchemy.engine import URL, make_url
from sqlalchemy.exc import ArgumentError

from app.config import Settings, get_settings, normalize_database_url

BACKEND_DIR = Path(__file__).resolve().parent.parent

TEST_DATABASE_URL = os.environ.get("TEST_DATABASE_URL")

# Names that reach a database on this machine. host.docker.internal is how a
# container reaches the host (README, Docker), and 0.0.0.0 connects locally.
LOCAL_HOSTS = {
    "",
    "localhost",
    "127.0.0.1",
    "::1",
    "0.0.0.0",
    "host.docker.internal",
}


def normalize_host(host: str) -> str:
    """Local names (and Unix socket directories) count as one host, and a Neon
    pooled host (``ep-x-pooler.…``) as its direct host (``ep-x.…``), since both
    reach the same database."""
    host = host.strip().lower().rstrip(".")
    if host in LOCAL_HOSTS or host.startswith("/"):
        return "localhost"
    label, dot, rest = host.partition(".")
    return label.removesuffix("-pooler") + dot + rest


def libpq_settings(url: URL) -> dict[str, str | None]:
    """The settings libpq connects with for ``url``: the URL's own (host, port
    and dbname can also be query parameters), then the PG* environment
    variables, then libpq's built-in defaults."""
    cargs, cparams = url.get_dialect()().create_connect_args(url)
    # psycopg.connect() takes arguments of its own (autocommit, ...) that libpq
    # rejects. Drop them so the rest still resolves here, not in the fallback.
    known = {option.keyword.decode() for option in Conninfo.get_defaults()}
    cparams = {k: v for k, v in cparams.items() if k in known | {"conninfo"}}
    settings = {}
    for option in Conninfo.parse(make_conninfo(*cargs, **cparams).encode()):
        value = option.val
        if value is None and option.envvar:
            value = os.environ.get(option.envvar.decode())
        if value is None:
            value = option.compiled
        if isinstance(value, bytes):
            value = value.decode()
        settings[option.keyword.decode()] = value
    return settings


def os_user() -> str:
    """libpq's default user, and so its default database name."""
    try:
        return getpass.getuser()
    except OSError:
        return ""


def database_identity(url: str) -> tuple:
    """What ``url`` connects to: (backend, hosts, ports, database).

    User, password and driver don't matter. Hosts and ports are sets because
    libpq takes comma-separated lists of them.
    """
    parsed = make_url(normalize_database_url(url))
    backend = parsed.get_backend_name()
    if backend == "postgresql":
        try:
            settings = libpq_settings(parsed)
        except psycopg.Error:
            # Options libpq doesn't accept. Fall back to the URL's own parts
            # rather than call it a different database.
            settings = {
                "host": parsed.host,
                "port": str(parsed.port or 5432),
                "dbname": parsed.database,
                "user": parsed.username,
            }
        hosts = {
            normalize_host(host)
            for key in ("host", "hostaddr")
            if settings.get(key)
            for host in settings[key].split(",")
        } or {"localhost"}
        ports = {port.strip() or "5432" for port in (settings["port"] or "").split(",")}
        # libpq's default database is the user name.
        database = settings["dbname"] or settings["user"] or os_user()
        return backend, frozenset(hosts), frozenset(ports), database
    database = parsed.database or ""
    if backend == "sqlite" and database not in ("", ":memory:"):
        database = str(Path(database).resolve())
    host = normalize_host(parsed.host or "")
    return backend, frozenset({host}), frozenset({str(parsed.port or "")}), database


def same_database(url: str, other: str) -> bool:
    """Whether two URLs can reach the same database. Host or port lists match
    if they share an entry. In-memory SQLite never matches."""
    try:
        identity, other_identity = database_identity(url), database_identity(other)
    except (ArgumentError, ValueError):
        return False
    backend, hosts, ports, database = identity
    if backend == "sqlite" and database in ("", ":memory:"):
        return False
    return (
        backend == other_identity[0]
        and database == other_identity[3]
        and bool(hosts & other_identity[1])
        and bool(ports & other_identity[2])
    )


def is_postgres(url: str | None) -> bool:
    if not url:
        return False
    try:
        return make_url(normalize_database_url(url)).get_backend_name() == "postgresql"
    except (ArgumentError, ValueError):
        return False


# Everywhere the app can get DATABASE_URL from, each read on its own so that
# one can't hide another: the environment (pydantic-settings ignores the case
# of the name), the .env files (backend/ when run as the README says, the repo
# root for Docker, and wherever pytest runs, since the app reads .env from its
# working directory), and the default. Read before DATABASE_URL is replaced.
ENV_FILES = (BACKEND_DIR / ".env", BACKEND_DIR.parent / ".env", Path.cwd() / ".env")
APP_DATABASE_URLS = {
    value
    for source in (os.environ, *(dotenv_values(path) for path in ENV_FILES))
    for key, value in source.items()
    if key.upper() == "DATABASE_URL" and value
} | {Settings.model_fields["database_url"].default}
os.environ["DATABASE_URL"] = TEST_DATABASE_URL or "sqlite://"
# In case anything read the settings already: app.db builds its engine from
# them on import, just below.
get_settings.cache_clear()

from fastapi.testclient import TestClient  # noqa: E402
from sqlalchemy import create_engine  # noqa: E402
from sqlalchemy.orm import sessionmaker  # noqa: E402
from sqlalchemy.pool import StaticPool  # noqa: E402

from app import migrate  # noqa: E402
from app.db import get_db, get_session_factory  # noqa: E402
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
            "separate, throwaway database. See the guard in tests/conftest.py."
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
    app.dependency_overrides[get_session_factory] = lambda: TestSession
    # Not used as a context manager, so no lifespan/startup hooks run. The
    # schema comes from the migrations applied by the engine fixture.
    yield TestClient(app)
    app.dependency_overrides.clear()
