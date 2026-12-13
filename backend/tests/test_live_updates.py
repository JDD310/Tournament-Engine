# AI-generated: this whole file was written by Claude Code (Claude Opus 5.5),
# in TE-11 (PR #17). Every commit to it is co-authored by Claude. See "AI
# Assistance" in README.md.

"""The live-updates stream for the public page (TE-11: TE-45).

Starlette's TestClient collects the whole response before returning it, so
these tests shorten the stream's lifetime and poll interval, and change the
database from inside the poll to stand in for a score reported meanwhile.
"""

import asyncio
import json
import time

import httpx
import pytest
from sqlalchemy import select

from app.main import app
from app.models import Match, Tournament
from app.routers import live

# The real settings, read before the fixture below shortens them.
LIFETIME, POLL_INTERVAL, MAX_STREAMS = (
    live.STREAM_LIFETIME_SECONDS,
    live.POLL_INTERVAL_SECONDS,
    live.MAX_STREAMS,
)
TOURNAMENT = {
    "name": "Friday Night Smash",
    "game": "Super Smash Bros.",
    "format": "single_elimination",
}


@pytest.fixture(autouse=True)
def short_streams(monkeypatch):
    monkeypatch.setattr(live, "POLL_INTERVAL_SECONDS", 0.01)
    monkeypatch.setattr(live, "STREAM_LIFETIME_SECONDS", 0.15)
    monkeypatch.setattr(live, "KEEPALIVE_SECONDS", 60.0)


@pytest.fixture
def tournament(client):
    return client.post("/api/tournaments", json=TOURNAMENT).json()


@pytest.fixture
def admin(tournament):
    return {"X-Admin-Token": tournament["admin_token"]}


def url(tournament, path=""):
    return f"/api/tournaments/{tournament['id']}{path}"


def parse(body: str) -> list[dict]:
    """Split an SSE body into its events: {field: value}, comments as ':'."""
    events = []
    for block in body.split("\n\n"):
        if not block:
            continue
        event = {}
        for line in block.split("\n"):
            field, _, value = line.partition(":")
            event[field or ":"] = value.removeprefix(" ")
        events.append(event)
    return events


def snapshots(events: list[dict]) -> list[dict]:
    return [e for e in events if e.get("event") == "snapshot"]


def stream(client, tournament, **headers):
    response = client.get(url(tournament, "/live"), headers=headers)
    assert response.status_code == 200
    return response, parse(response.text)


def bracket_with_teams(client, tournament, admin, names=("A", "B", "C", "D")):
    for name in names:
        client.post(url(tournament, "/teams"), json={"name": name}, headers=admin)
    response = client.post(url(tournament, "/bracket"), headers=admin)
    assert response.status_code == 201
    return response.json()


def test_sends_the_public_snapshot_on_connect(client, tournament):
    response, events = stream(client, tournament)

    assert response.headers["content-type"].startswith("text/event-stream")
    assert response.headers["cache-control"] == "no-cache"
    assert response.headers["x-accel-buffering"] == "no"
    assert events[0] == {"retry": str(live.RETRY_MILLISECONDS)}
    [snapshot] = snapshots(events)
    assert snapshot["id"]
    assert json.loads(snapshot["data"]) == client.get(url(tournament, "/public")).json()


def test_reconnect_with_the_current_id_sends_nothing_new(client, tournament):
    _, events = stream(client, tournament)
    current = snapshots(events)[0]["id"]

    _, events = stream(client, tournament, **{"Last-Event-ID": current})

    assert snapshots(events) == []


def test_reconnect_after_a_score_report_sends_the_new_snapshot(
    client, tournament, admin
):
    bracket = bracket_with_teams(client, tournament, admin)
    _, events = stream(client, tournament)
    before = snapshots(events)[0]["id"]

    match = bracket["rounds"][0]["matches"][0]
    reported = client.put(
        url(tournament, f"/matches/{match['id']}/score"),
        json={"team1_score": 3, "team2_score": 1},
        headers=admin,
    )
    assert reported.status_code == 200
    _, events = stream(client, tournament, **{"Last-Event-ID": before})

    [snapshot] = snapshots(events)
    assert snapshot["id"] != before
    data = json.loads(snapshot["data"])
    assert data == client.get(url(tournament, "/public")).json()
    first = data["bracket"]["rounds"][0]["matches"][0]
    assert (first["team1_score"], first["team2_score"]) == (3, 1)


def test_a_change_during_the_stream_is_sent_once(
    client, tournament, admin, engine, monkeypatch
):
    bracket = bracket_with_teams(client, tournament, admin)
    match_id = bracket["rounds"][0]["matches"][0]["id"]
    real_read = live.read_snapshot
    reads = []

    def read_and_report_once(session_factory, tournament_id):
        # The second read is the first poll: report a score just before it,
        # as an organizer on any instance would.
        reads.append(tournament_id)
        if len(reads) == 2:
            with session_factory() as db:
                match = db.get(Match, match_id)
                match.team1_score, match.team2_score = 2, 0
                match.winner_id = match.team1_id
                db.commit()
        return real_read(session_factory, tournament_id)

    monkeypatch.setattr(live, "read_snapshot", read_and_report_once)
    _, events = stream(client, tournament)

    assert len(reads) > 3, "the stream should keep polling after the change"
    first, second = snapshots(events)
    assert first["id"] != second["id"]
    before = json.loads(first["data"])["bracket"]["rounds"][0]["matches"][0]
    after = json.loads(second["data"])["bracket"]["rounds"][0]["matches"][0]
    assert before["team1_score"] is None
    assert (after["team1_score"], after["team2_score"]) == (2, 0)
    assert json.loads(second["data"]) == client.get(url(tournament, "/public")).json()


def test_stream_ends_when_the_tournament_is_deleted(client, tournament, monkeypatch):
    real_read = live.read_snapshot
    reads = []

    def read_then_delete(session_factory, tournament_id):
        reads.append(tournament_id)
        if len(reads) == 2:
            with session_factory() as db:
                db.delete(db.scalars(select(Tournament)).one())
                db.commit()
        return real_read(session_factory, tournament_id)

    monkeypatch.setattr(live, "read_snapshot", read_then_delete)
    _, events = stream(client, tournament)

    assert len(reads) == 2
    assert len(snapshots(events)) == 1


def test_a_failed_read_ends_the_stream_cleanly(client, tournament, monkeypatch):
    real_read = live.read_snapshot
    reads = []

    def read_then_fail(session_factory, tournament_id):
        reads.append(tournament_id)
        if len(reads) == 2:
            raise RuntimeError("database went away")
        return real_read(session_factory, tournament_id)

    monkeypatch.setattr(live, "read_snapshot", read_then_fail)
    response, events = stream(client, tournament)

    assert response.status_code == 200
    assert len(reads) == 2
    assert len(snapshots(events)) == 1
    assert live.open_streams() == 0


def test_keepalive_comments_on_a_quiet_stream(client, tournament, monkeypatch):
    monkeypatch.setattr(live, "KEEPALIVE_SECONDS", 0.02)
    _, events = stream(client, tournament)

    assert len(snapshots(events)) == 1
    assert {":": "keepalive"} in events


def test_unknown_tournament_is_a_json_404(client):
    response = client.get("/api/tournaments/nope/live")

    assert response.status_code == 404
    assert response.json() == {"detail": "Tournament not found."}


def test_too_many_streams_is_a_503_and_the_count_recovers(
    client, tournament, monkeypatch
):
    monkeypatch.setattr(live, "MAX_STREAMS", 0)
    response = client.get(url(tournament, "/live"))
    assert response.status_code == 503
    assert response.headers["retry-after"] == "30"

    monkeypatch.setattr(live, "MAX_STREAMS", 1)
    stream(client, tournament)
    stream(client, tournament)
    assert live.open_streams() == 0


def test_the_cap_holds_for_simultaneous_requests(client, tournament, monkeypatch):
    # Requests that arrive together all pass the check before any of them has
    # finished its first read, so those still opening must count as well.
    def slow_read(session_factory, tournament_id):
        time.sleep(0.05)
        return "x", "{}"

    monkeypatch.setattr(live, "read_snapshot", slow_read)
    monkeypatch.setattr(live, "MAX_STREAMS", 2)

    async def burst():
        transport = httpx.ASGITransport(app=app)
        async with httpx.AsyncClient(
            transport=transport, base_url="http://test"
        ) as http:
            responses = await asyncio.gather(
                *(http.get(url(tournament, "/live")) for _ in range(6))
            )
        return sorted(r.status_code for r in responses)

    assert asyncio.run(burst()) == [200, 200, 503, 503, 503, 503]
    assert (live.open_streams(), live._opening) == (0, 0)


def test_a_private_tournament_streams_like_public(client):
    # TE-12: private means unlisted, not hidden. Anyone with the link can open
    # the public page, and so its live updates too.
    created = client.post(
        "/api/tournaments", json={**TOURNAMENT, "visibility": "private"}
    ).json()
    assert created["visibility"] == "private"

    _, events = stream(client, created)

    [snapshot] = snapshots(events)
    assert json.loads(snapshot["data"]) == client.get(url(created, "/public")).json()


def test_stream_ends_before_cloud_runs_request_timeout():
    # Cloud Run cuts requests at 60 s (scripts/deploy-cloud-run.sh --timeout).
    assert LIFETIME + POLL_INTERVAL < 60
    assert MAX_STREAMS < 80  # --concurrency=80
    # "Within a few seconds", but no faster: each poll reads the whole
    # snapshot and counts against Neon's data-transfer allowance.
    assert POLL_INTERVAL == 5
