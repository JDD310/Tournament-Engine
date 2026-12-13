# AI-generated: this whole file was written by Claude Code (Claude Opus 5.5),
# in TE-15 (PR #12), TE-16 (PR #13). Every commit to it is co-authored by
# Claude. See "AI Assistance" in README.md.

"""The guards in conftest.py that keep the tests on a separate test database.

The hook tests copy conftest.py into a temporary directory and run pytest on
it in a subprocess, so they check the real hooks without touching this run.
None of them connect to a database: pytest stops before any test that would.
Every host here is fake (``.invalid`` can never resolve).
"""

import os
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

from app.config import get_settings
from app.db import engine as app_engine

from .conftest import TEST_DATABASE_URL, is_postgres, same_database

BACKEND_DIR = Path(__file__).resolve().parent.parent
CONFTEST = Path(__file__).resolve().parent / "conftest.py"

# Nothing listens here; the hook tests never get as far as connecting.
FAKE_POSTGRES = "postgresql://te:te@db.invalid:5432/te_test"
NEON_DIRECT = "postgresql://u:p@ep-cool-1.us-east-2.aws.neon.invalid/neondb"
NEON_POOLED = "postgresql://u:p@ep-cool-1-pooler.us-east-2.aws.neon.invalid/neondb"


def without_database_settings(environ) -> dict[str, str]:
    """``environ`` minus anything that picks a database: DATABASE_URL and
    TEST_DATABASE_URL in any case, and libpq's PG* variables."""
    return {
        key: value
        for key, value in environ.items()
        if key.upper() not in ("DATABASE_URL", "TEST_DATABASE_URL")
        and not key.startswith("PG")
    }


@pytest.fixture(autouse=True)
def no_libpq_environment(monkeypatch):
    """libpq fills in a missing host, port or database from PG* variables, so
    clear them to make the URL comparisons the same on every machine."""
    for key in list(os.environ):
        if key.startswith("PG"):
            monkeypatch.delenv(key)


@pytest.mark.parametrize(
    ("url", "other"),
    [
        ("postgresql://u:p@host/db", "postgresql://u:p@host/db"),
        # Different user, password, driver, scheme and query string.
        (
            "postgresql://a:1@host/db",
            "postgresql+psycopg://b:2@host:5432/db?sslmode=require",
        ),
        ("postgres://u:p@HOST/db", "postgresql://u:p@host/db"),
        ("postgresql://u:p@localhost/db", "postgresql://u:p@127.0.0.1:5432/db"),
        ("postgresql://u:p@localhost/db", "postgresql://u:p@/db"),
        # Neon's pooled and direct endpoints reach the same database.
        (NEON_POOLED, NEON_DIRECT),
        (NEON_DIRECT + "?sslmode=require&channel_binding=require", NEON_POOLED),
        ("sqlite:///./te.db", "sqlite:///./te.db"),
        # libpq takes host, port and dbname from query parameters too, and
        # they win over the ones in the URL.
        (
            "postgresql://u:p@decoy.invalid/db?host=prod.invalid",
            "postgresql://u:p@prod.invalid/db",
        ),
        ("postgresql://u:p@/db?host=prod.invalid", "postgresql://u:p@prod.invalid/db"),
        (
            "postgresql://u:p@prod.invalid/other?dbname=db",
            "postgresql://u:p@prod.invalid/db",
        ),
        (
            "postgresql://u:p@prod.invalid:5433/db?port=5432",
            "postgresql://u:p@prod.invalid/db",
        ),
        # A host list reaches every host in it.
        (
            "postgresql://u:p@/db?host=other.invalid&host=prod.invalid",
            "postgresql://u:p@prod.invalid/db",
        ),
        ("postgresql://u:p@/db?hostaddr=192.0.2.10", "postgresql://u:p@192.0.2.10/db"),
        # A fully qualified name with its trailing dot.
        ("postgresql://u:p@prod.invalid./db", "postgresql://u:p@prod.invalid/db"),
        # libpq's default database is the user name.
        ("postgresql://db:p@prod.invalid", "postgresql://u:p@prod.invalid/db"),
        # Options libpq doesn't know are left out, and the rest still resolves.
        (
            "postgresql://u:p@prod.invalid/db?no_such_option=1",
            "postgresql://u:p@prod.invalid/db",
        ),
        # psycopg.connect() arguments that libpq rejects mustn't hide a
        # ?host= override.
        (
            "postgresql://u:p@decoy.invalid/db?host=prod.invalid&autocommit=true",
            "postgresql://u:p@prod.invalid/db",
        ),
        (
            "postgresql://u:p@decoy.invalid/db?prepare_threshold=0&host=prod.invalid",
            "postgresql://u:p@prod.invalid/db",
        ),
        # Other names for this machine: Docker's name for the host, and 0.0.0.0.
        (
            "postgresql://u:p@host.docker.internal:5432/db",
            "postgresql://u:p@localhost:5432/db",
        ),
        ("postgresql://u:p@0.0.0.0/db", "postgresql://u:p@127.0.0.1/db"),
        ("postgresql://u:p@HOST.DOCKER.INTERNAL/db", "postgresql://u:p@0.0.0.0/db"),
    ],
)
def test_same_database(url, other):
    assert same_database(url, other)
    assert same_database(other, url)


@pytest.mark.parametrize(
    ("url", "other"),
    [
        ("postgresql://u:p@host/db", "postgresql://u:p@host/db_test"),
        ("postgresql://u:p@host/db", "postgresql://u:p@other/db"),
        ("postgresql://u:p@host/db", "postgresql://u:p@host:5433/db"),
        # Another Neon branch has its own endpoint.
        (NEON_POOLED, "postgresql://u:p@ep-calm-2.us-east-2.aws.neon.invalid/neondb"),
        ("sqlite://", "sqlite://"),
        ("sqlite:///:memory:", "sqlite:///:memory:"),
        ("sqlite:///./te.db", "sqlite:///./other.db"),
        ("not a url", "not a url"),
        ("postgresql://u:p@host:notaport/db", "postgresql://u:p@host:notaport/db"),
        # The query parameter wins, so this one goes to other.invalid.
        (
            "postgresql://u:p@prod.invalid/db?host=other.invalid",
            "postgresql://u:p@prod.invalid/db",
        ),
        (
            "postgresql://u:p@/db?host=a.invalid&host=b.invalid",
            "postgresql://u:p@/db?host=c.invalid",
        ),
    ],
)
def test_different_databases(url, other):
    assert not same_database(url, other)
    assert not same_database(other, url)


PROD = "postgresql://u:p@prod.invalid/db"


@pytest.mark.parametrize(
    ("variable", "value", "url", "target"),
    [
        ("PGHOST", "prod.invalid", "postgresql://u:p@/db", PROD),
        ("PGPORT", "6543", PROD, "postgresql://u:p@prod.invalid:6543/db"),
        ("PGDATABASE", "db", "postgresql://u:p@prod.invalid", PROD),
        # No database and no user: the database is PGUSER's name.
        ("PGUSER", "db", "postgresql://prod.invalid", PROD),
        # A psycopg-only argument doesn't stop PGHOST being read.
        ("PGHOST", "prod.invalid", "postgresql://u:p@/db?autocommit=true", PROD),
    ],
)
def test_libpq_environment_fills_in_a_missing_part(
    monkeypatch, variable, value, url, target
):
    """A URL that leaves out a part gets it from the PG* variable, as libpq does."""
    assert not same_database(url, target)

    monkeypatch.setenv(variable, value)

    assert same_database(url, target)


def test_relative_sqlite_path_is_the_same_file(monkeypatch, tmp_path):
    monkeypatch.chdir(tmp_path)

    assert same_database("sqlite:///te.db", f"sqlite:///{tmp_path / 'te.db'}")


@pytest.mark.parametrize(
    ("url", "expected"),
    [
        ("postgresql://u:p@host/db", True),
        ("postgres://u:p@host/db", True),
        ("postgresql+psycopg://u:p@host/db", True),
        ("sqlite://", False),
        ("", False),
        (None, False),
        ("not a url", False),
    ],
)
def test_is_postgres(url, expected):
    assert is_postgres(url) is expected


def test_app_uses_the_test_database():
    """The app's own engine is the test database, not DATABASE_URL from .env."""
    assert get_settings().database_url == (TEST_DATABASE_URL or "sqlite://")
    if TEST_DATABASE_URL:
        assert same_database(str(app_engine.url), TEST_DATABASE_URL)
    else:
        # A fresh in-memory database with no tables.
        assert app_engine.url.get_backend_name() == "sqlite"
        assert not app_engine.url.database


@pytest.fixture
def run_pytest(tmp_path):
    """Run pytest on ``test_file`` with a copy of conftest.py and ``env``."""
    tests = tmp_path / "tests"
    tests.mkdir()
    shutil.copy(CONFTEST, tests / "conftest.py")
    (tmp_path / "pytest.ini").write_text("[pytest]\n")

    def run(test_file: str, *args: str, env: dict[str, str], cwd: Path = tmp_path):
        (tests / "test_sample.py").write_text(test_file)
        result = subprocess.run(
            [
                sys.executable,
                "-m",
                "pytest",
                "-p",
                "no:cacheprovider",
                str(tests),
                *args,
            ],
            cwd=cwd,
            env={
                **without_database_settings(os.environ),
                "PYTHONPATH": str(BACKEND_DIR),
                **env,
            },
            capture_output=True,
            text=True,
        )
        return result.returncode, result.stdout + result.stderr

    return run


PASSING = "def test_ok():\n    pass\n"
SKIPPING = "import pytest\n\ndef test_skipped():\n    pytest.skip('needs postgres')\n"
SKIPPING_MODULE = (
    "import pytest\n\n"
    "pytest.skip('needs postgres', allow_module_level=True)\n\n"
    "def test_never_collected():\n    pass\n"
)
REFUSED = "TEST_DATABASE_URL names the app's own database"


def test_refuses_to_run_on_the_app_database(run_pytest):
    code, output = run_pytest(
        PASSING,
        env={
            "TEST_DATABASE_URL": FAKE_POSTGRES,
            "DATABASE_URL": "postgresql://other:pw@DB.invalid/te_test?sslmode=require",
        },
    )

    assert code == pytest.ExitCode.USAGE_ERROR, output
    assert REFUSED in output


def test_refuses_to_run_on_the_database_in_dotenv(run_pytest, tmp_path):
    """The copied conftest reads .env next to its parent, like backend/.env."""
    (tmp_path / ".env").write_text(f"DATABASE_URL={FAKE_POSTGRES}\n")

    code, output = run_pytest(PASSING, env={"TEST_DATABASE_URL": FAKE_POSTGRES})

    assert code == pytest.ExitCode.USAGE_ERROR, output
    assert REFUSED in output


def test_refuses_the_dotenv_database_when_database_url_is_set(run_pytest, tmp_path):
    """A DATABASE_URL in the environment mustn't hide the one in .env."""
    (tmp_path / ".env").write_text(f"DATABASE_URL={FAKE_POSTGRES}\n")

    code, output = run_pytest(
        PASSING,
        env={
            "TEST_DATABASE_URL": FAKE_POSTGRES,
            "DATABASE_URL": "postgresql://te:te@db.invalid:5432/dev",
        },
    )

    assert code == pytest.ExitCode.USAGE_ERROR, output
    assert REFUSED in output


def test_refuses_the_dotenv_database_where_pytest_runs(run_pytest, tmp_path):
    """The app reads .env from its working directory, wherever that is."""
    elsewhere = tmp_path / "elsewhere"
    elsewhere.mkdir()
    (elsewhere / ".env").write_text(f"DATABASE_URL={FAKE_POSTGRES}\n")

    code, output = run_pytest(
        PASSING, env={"TEST_DATABASE_URL": FAKE_POSTGRES}, cwd=elsewhere
    )

    assert code == pytest.ExitCode.USAGE_ERROR, output
    assert REFUSED in output


def test_refuses_a_lowercase_database_url(run_pytest):
    """pydantic-settings reads database_url too: it ignores the case."""
    code, output = run_pytest(
        PASSING,
        env={"TEST_DATABASE_URL": FAKE_POSTGRES, "database_url": FAKE_POSTGRES},
    )

    assert code == pytest.ExitCode.USAGE_ERROR, output
    assert REFUSED in output


def test_refuses_a_test_url_that_takes_its_host_from_pghost(run_pytest):
    code, output = run_pytest(
        PASSING,
        env={
            "TEST_DATABASE_URL": "postgresql://te:te@/te_test",
            "PGHOST": "db.invalid",
            "DATABASE_URL": FAKE_POSTGRES,
        },
    )

    assert code == pytest.ExitCode.USAGE_ERROR, output
    assert REFUSED in output


def test_refuses_to_run_on_the_apps_default_database(run_pytest):
    """With no DATABASE_URL anywhere the app uses localhost/tournament_engine."""
    code, output = run_pytest(
        PASSING,
        env={"TEST_DATABASE_URL": "postgresql://me:pw@localhost/tournament_engine"},
    )

    assert code == pytest.ExitCode.USAGE_ERROR, output
    assert REFUSED in output


def test_runs_on_a_separate_test_database(run_pytest):
    code, output = run_pytest(
        PASSING,
        env={
            "TEST_DATABASE_URL": FAKE_POSTGRES,
            "DATABASE_URL": "postgresql://te:te@db.invalid:5432/tournament_engine",
        },
    )

    assert code == pytest.ExitCode.OK, output


def test_require_postgres_needs_a_postgres_test_database(run_pytest):
    code, output = run_pytest(PASSING, "--require-postgres", env={})

    assert code == pytest.ExitCode.USAGE_ERROR, output
    assert "--require-postgres needs TEST_DATABASE_URL" in output


def test_require_postgres_fails_on_a_skipped_test(run_pytest):
    code, output = run_pytest(
        SKIPPING, "--require-postgres", env={"TEST_DATABASE_URL": FAKE_POSTGRES}
    )

    assert code == pytest.ExitCode.TESTS_FAILED, output
    assert "1 skipped, and --require-postgres allows none" in output
    assert "tests/test_sample.py::test_skipped" in output


def test_require_postgres_fails_on_a_skipped_module(run_pytest):
    code, output = run_pytest(
        SKIPPING_MODULE, "--require-postgres", env={"TEST_DATABASE_URL": FAKE_POSTGRES}
    )

    assert code == pytest.ExitCode.TESTS_FAILED, output
    assert "1 skipped, and --require-postgres allows none" in output
    assert "tests/test_sample.py" in output


def test_require_postgres_passes_when_nothing_is_skipped(run_pytest):
    code, output = run_pytest(
        PASSING, "--require-postgres", env={"TEST_DATABASE_URL": FAKE_POSTGRES}
    )

    assert code == pytest.ExitCode.OK, output


def test_skips_are_allowed_without_require_postgres(run_pytest):
    code, output = run_pytest(SKIPPING, env={})

    assert code == pytest.ExitCode.OK, output
