# AI-generated: this whole file was written by Claude Code (Claude Opus 5.5),
# in TE-7 (PR #10). Every commit to it is co-authored by Claude. See "AI
# Assistance" in README.md.

"""Swiss round generation and reports are serialized by the tournament lock.

``generate_round`` and ``report_swiss_score`` take ``lock_tournament`` before
they read any match and hold it until they commit. Without it, two clicks on
"generate next round" could both see a finished round and both add the next
one, and a correction landing while a round is generated would leave that
round paired on the old result. The ``postgres`` tests check this with real
concurrent transactions and are skipped on SQLite (which ignores
``FOR UPDATE``). Run them with::

    TEST_DATABASE_URL=postgresql://USER:PASS@HOST:5432/DB pytest tests/test_swiss_concurrency.py

``test_swiss_api.py`` checks on every database that both ask for the lock
before they read.
"""

import threading

import pytest
from fastapi import HTTPException
from sqlalchemy import select
from sqlalchemy.orm import sessionmaker

from app.models import Match
from app.routers import swiss as swiss_router
from app.routers.swiss import ROUND_CLOSED, wrong_round
from app.schemas import ScoreReport, SwissRoundRequest

from .test_team_concurrency import Request, postgres, start_while_locked

SWISS = {"name": "Swiss Cup", "game": "Counter-Strike 2", "format": "swiss"}


@pytest.fixture
def Session(engine):
    return sessionmaker(bind=engine, autoflush=False, expire_on_commit=False)


def round_one_played(client):
    """A-D seeded 1-4; round 1 (A v C, B v D) generated and won by A and B.
    Returns (id, token, {name: team id}, round 1 match IDs)."""
    created = client.post("/api/tournaments", json=SWISS).json()
    headers = {"X-Admin-Token": created["admin_token"]}
    base = f"/api/tournaments/{created['id']}"
    ids = {
        n: client.post(f"{base}/teams", json={"name": n}, headers=headers).json()["id"]
        for n in "ABCD"
    }
    client.put(
        f"{base}/teams/seeding", json={"team_ids": list(ids.values())}, headers=headers
    )
    view = client.post(
        f"{base}/swiss/rounds", json={"round": 1}, headers=headers
    ).json()
    match_ids = [m["id"] for m in view["rounds"][0]["matches"]]
    for match_id in match_ids:
        response = client.put(
            f"{base}/swiss/matches/{match_id}/score",
            json={"team1_score": 2, "team2_score": 0},
            headers=headers,
        )
        assert response.status_code == 200, response.text
    return created["id"], created["admin_token"], ids, match_ids


@pytest.fixture
def setup(client):
    return round_one_played(client)


def rounds(Session, tournament_id):
    with Session() as db:
        matches = db.scalars(
            select(Match)
            .where(Match.tournament_id == tournament_id)
            .order_by(Match.round, Match.position)
        ).all()
    by_round: dict[int, list[Match]] = {}
    for m in matches:
        by_round.setdefault(m.round, []).append(m)
    return by_round


@postgres
def test_generation_waits_for_a_correction_and_pairs_on_it(Session, setup):
    """A correction of round 1 (C beats A instead) is in flight when round 2
    is requested. Round 2 must pair B with C (both 1-0), not A with B."""
    tournament_id, token, ids, (a_v_c, _) = setup

    def correct_a_v_c(holder):
        match = holder.get(Match, a_v_c)
        match.team1_score, match.team2_score = 0, 2
        match.winner_id = match.team2_id

    generating = Request(
        Session,
        swiss_router.generate_round,
        tournament_id,
        SwissRoundRequest(round=2),
        x_admin_token=token,
    )
    start_while_locked(Session, tournament_id, generating, correct_a_v_c)

    assert generating.error is None
    round_two = rounds(Session, tournament_id)[2]
    pairs = {frozenset((m.team1_id, m.team2_id)) for m in round_two}
    assert pairs == {
        frozenset((ids["B"], ids["C"])),
        frozenset((ids["A"], ids["D"])),
    }


@postgres
def test_correction_waiting_on_generation_is_refused(Session, setup):
    tournament_id, token, _, (a_v_c, _) = setup

    def generate_round_two(holder):
        holder.add(
            Match(tournament_id=tournament_id, round=2, position=0)
        )  # Enough for round 1 to be closed.

    correction = Request(
        Session,
        swiss_router.report_swiss_score,
        tournament_id,
        a_v_c,
        ScoreReport(team1_score=0, team2_score=2),
        x_admin_token=token,
    )
    start_while_locked(Session, tournament_id, correction, generate_round_two)

    assert isinstance(correction.error, HTTPException)
    assert correction.error.status_code == 409
    assert correction.error.detail == ROUND_CLOSED
    with Session() as db:
        match = db.get(Match, a_v_c)
        assert match.winner_id == match.team1_id  # still A


@postgres
def test_two_generations_at_once_create_one_round(client, Session):
    """Two "generate next round" clicks at the same moment, many times over:
    one creates round 2 and the other is told round 2 already exists."""
    for _ in range(10):
        tournament_id, token, _, _ = round_one_played(client)
        barrier = threading.Barrier(2)

        def at_once(*args, **kwargs):
            barrier.wait()
            return swiss_router.generate_round(*args, **kwargs)

        requests = [
            Request(
                Session,
                at_once,
                tournament_id,
                SwissRoundRequest(round=2),
                x_admin_token=token,
            )
            for _ in range(2)
        ]
        for request in requests:
            request.start()
        for request in requests:
            request.join(20)

        errors = [r.error for r in requests if r.error is not None]
        assert len(errors) == 1
        assert errors[0].status_code == 409
        assert errors[0].detail == wrong_round(2, 3)
        by_round = rounds(Session, tournament_id)
        assert sorted(by_round) == [1, 2]
        assert len(by_round[2]) == 2
