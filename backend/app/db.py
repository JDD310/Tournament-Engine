# AI-generated: this whole file was written by Claude Code (Claude Opus 5.5),
# in TE-4 (PR #1), TE-11 (PR #17). Every commit to it is co-authored by Claude.
# See "AI Assistance" in README.md.

from collections.abc import Iterator

from sqlalchemy import create_engine
from sqlalchemy.orm import DeclarativeBase, Session, sessionmaker

from app.config import get_settings, normalize_database_url


class Base(DeclarativeBase):
    pass


engine = create_engine(
    normalize_database_url(get_settings().database_url), pool_pre_ping=True
)
SessionLocal = sessionmaker(bind=engine, autoflush=False, expire_on_commit=False)


def get_db() -> Iterator[Session]:
    with SessionLocal() as session:
        yield session


def get_session_factory() -> sessionmaker[Session]:
    """For code that opens its own short sessions instead of one per request,
    such as the live-updates stream (routers/live.py), which must not hold a
    connection for as long as the stream is open."""
    return SessionLocal
