# AI-generated: this whole file was written by Claude Code (Claude Opus 5.5),
# in TE-11 (PR #17). Every commit to it is co-authored by Claude. See "AI
# Assistance" in README.md.

"""Live updates for the public page (TE-11): a Server-Sent Events stream.

``GET /api/tournaments/{id}/live`` sends the same snapshot as ``/public``
whenever it changes. How it works, and why, given where it runs (Cloud Run
with a 60 s request timeout, up to two instances, Neon behind a pooler):

* **The database is the source of truth.** Each stream re-reads the snapshot
  every ``POLL_INTERVAL_SECONDS`` and sends it only if its hash changed. A
  score reported on the other instance is seen just the same, and nothing
  needs LISTEN/NOTIFY (which Neon's transaction pooler doesn't support) or an
  in-memory publisher (which only reaches viewers on its own instance).
* **Short streams.** Each stream ends after ``STREAM_LIFETIME_SECONDS``, well
  inside Cloud Run's timeout, and the browser's EventSource reconnects on its
  own after ``RETRY_MILLISECONDS``. The event id is the snapshot's hash, which
  the browser sends back as ``Last-Event-ID``, so a reconnect only resends the
  snapshot if something changed in between.
* **No connection held.** Each poll opens a short session, reads, and closes
  it, in a worker thread. Between polls a stream holds no database connection
  and no thread.
* **Capped.** An open stream takes one of the instance's request slots
  (Cloud Run ``--concurrency=80``), so a process serves at most
  ``MAX_STREAMS`` at once and answers 503 beyond that. Requests still doing
  their first read count too, so a burst of simultaneous requests can't get
  past the cap. The page keeps working without live updates and tries again
  later.
"""

import asyncio
import hashlib
import logging
import time
from collections.abc import AsyncIterator, Callable
from typing import Annotated

from anyio import to_thread
from fastapi import APIRouter, Depends, Header, HTTPException, status
from fastapi.responses import StreamingResponse
from sqlalchemy.orm import Session

from app.db import get_session_factory
from app.routers.public import get_public_view

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/api/tournaments/{tournament_id}", tags=["public"])

# How often each stream re-reads the snapshot. A change reaches open pages
# within about this long. Every poll reads the whole snapshot whether or not
# anything changed, which counts against Neon's data-transfer allowance, so
# this is as slow as "within a few seconds" allows.
POLL_INTERVAL_SECONDS = 5.0
# Ends each stream before Cloud Run's 60 s request timeout would cut it.
STREAM_LIFETIME_SECONDS = 45.0
# A comment line this often, so proxies don't treat a quiet stream as dead.
KEEPALIVE_SECONDS = 15.0
# How long the browser waits before reconnecting after a stream ends.
RETRY_MILLISECONDS = 2000
# Streams one process serves at once. Cloud Run sends an instance at most 80
# requests (--concurrency=80); this leaves the rest for page loads and the API.
# In practice it is also about the total: Cloud Run adds a second instance at
# around 60% of --concurrency (48), which 40 streams alone don't reach.
MAX_STREAMS = 40

SessionFactory = Callable[[], Session]

# Streams open in this process, and requests still doing their first read
# (counted so simultaneous requests can't all pass the cap). Only touched on
# the event loop, so no lock.
_open_streams = 0
_opening = 0


def open_streams() -> int:
    return _open_streams


def read_snapshot(
    session_factory: SessionFactory, tournament_id: str
) -> tuple[str, str] | None:
    """The public snapshot as (event id, JSON), or None if the tournament is
    gone. Opens and closes its own session, so no connection outlives it."""
    with session_factory() as db:
        try:
            view = get_public_view(tournament_id, db)
        except HTTPException as exc:
            if exc.status_code == status.HTTP_404_NOT_FOUND:
                return None
            raise
    data = view.model_dump_json()
    # JSON escapes newlines inside strings, so ``data`` is a single line, as
    # an SSE data field must be.
    event_id = hashlib.sha256(data.encode()).hexdigest()[:20]
    return event_id, data


def format_event(event_id: str, data: str) -> str:
    return f"id: {event_id}\nevent: snapshot\ndata: {data}\n\n"


async def _events(
    session_factory: SessionFactory,
    tournament_id: str,
    first: tuple[str, str],
    last_event_id: str | None,
) -> AsyncIterator[str]:
    global _open_streams
    _open_streams += 1
    try:
        started = last_sent = time.monotonic()
        yield f"retry: {RETRY_MILLISECONDS}\n\n"
        current = first
        sent_id = last_event_id
        while True:
            if current[0] != sent_id:
                yield format_event(*current)
                sent_id = current[0]
                last_sent = time.monotonic()
            now = time.monotonic()
            if now - started + POLL_INTERVAL_SECONDS > STREAM_LIFETIME_SECONDS:
                return
            if now - last_sent >= KEEPALIVE_SECONDS:
                yield ": keepalive\n\n"
                last_sent = now
            await asyncio.sleep(POLL_INTERVAL_SECONDS)
            try:
                latest = await to_thread.run_sync(
                    read_snapshot, session_factory, tournament_id
                )
            except Exception:
                # A failed read (Neon waking up, a dropped connection) ends
                # this stream; the browser reconnects and the next one retries.
                logger.warning(
                    "Live updates: reading the snapshot failed", exc_info=True
                )
                return
            if latest is None:
                return  # The tournament was deleted.
            current = latest
    finally:
        _open_streams -= 1


@router.get(
    "/live",
    response_class=StreamingResponse,
    responses={
        200: {"content": {"text/event-stream": {}}},
        404: {"description": "Tournament not found."},
        503: {"description": "Too many live streams open; try again later."},
    },
)
async def live_updates(
    tournament_id: str,
    session_factory: Annotated[SessionFactory, Depends(get_session_factory)],
    last_event_id: Annotated[str | None, Header()] = None,
) -> StreamingResponse:
    """Public, read-only: a Server-Sent Events stream of the ``/public``
    snapshot. Sends it on connect (unless ``Last-Event-ID`` already matches)
    and again whenever it changes, then ends after about 45 seconds; the
    browser reconnects by itself."""
    global _opening
    if _open_streams + _opening >= MAX_STREAMS:
        raise HTTPException(
            status.HTTP_503_SERVICE_UNAVAILABLE,
            "Too many live viewers right now. The page still works; refresh for new results.",
            headers={"Retry-After": "30"},
        )
    # Counted until the stream itself counts (in _events), so a client that
    # leaves before the stream starts can't leak a slot.
    _opening += 1
    try:
        first = await to_thread.run_sync(read_snapshot, session_factory, tournament_id)
    finally:
        _opening -= 1
    if first is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Tournament not found.")
    return StreamingResponse(
        _events(session_factory, tournament_id, first, last_event_id),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache",
            # Tells nginx-style proxies not to buffer the stream.
            "X-Accel-Buffering": "no",
        },
    )
