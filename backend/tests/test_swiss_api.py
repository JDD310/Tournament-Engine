# AI-generated: this whole file was written by Claude Code (Claude Opus 5.5),
# in TE-7 (PR #10), TE-8 (PR #11). Every commit to it is co-authored by
# Claude. See "AI Assistance" in README.md.

"""Swiss stage API (TE-7: TE-30, TE-31, TE-33; TE-8: TE-34).

The pairing rules themselves are tested in ``test_swiss_pairing.py``; these
tests cover the endpoints, the stored rounds and the rules around them.
"""

from datetime import datetime, timezone

import pytest
from sqlalchemy.orm import Session

from app.models import Tournament
from app.routers import swiss as swiss_router
from app.routers import tournaments as tournaments_router
from app.routers.bracket import NOT_SINGLE_ELIMINATION
from app.routers.matches import SWISS_MATCH
from app.routers.swiss import (
    BYE_MATCH,
    NOT_SWISS,
    ROUND_CLOSED,
    STAGE_COMPLETE,
    TIE_NOT_ALLOWED,
    SwissState,
    round_not_finished,
    sync_completion,
    wrong_round,
)
from app.routers.teams import SWISS_TEAMS_LOCKED
from app.swiss import SwissRecord, SwissStatus

SWISS = {"name": "Swiss Cup", "game": "Counter-Strike 2", "format": "swiss"}
SINGLE = {
    "name": "Friday Night Smash",
    "game": "Super Smash Bros.",
    "format": "single_elimination",
}


def create(client, **overrides):
    return client.post("/api/tournaments", json={**SWISS, **overrides})


def errors_by_field(response):
    return {e["field"]: e["message"] for e in response.json()["errors"]}


@pytest.fixture
def tournament(client):
    response = create(client)
    assert response.status_code == 201, response.text
    return response.json()


@pytest.fixture
def admin(tournament):
    return {"X-Admin-Token": tournament["admin_token"]}


def url(tournament, path=""):
    return f"/api/tournaments/{tournament['id']}{path}"


def add_teams(client, tournament, admin, names):
    """Add ``names`` and seed them in that order. Returns {name: id}."""
    ids = {}
    for name in names:
        response = client.post(
            url(tournament, "/teams"), json={"name": name}, headers=admin
        )
        assert response.status_code == 201, response.text
        ids[name] = response.json()["id"]
    response = client.put(
        url(tournament, "/teams/seeding"),
        json={"team_ids": list(ids.values())},
        headers=admin,
    )
    assert response.status_code == 200, response.text
    return ids


def swiss(client, tournament):
    response = client.get(url(tournament, "/swiss"))
    assert response.status_code == 200, response.text
    return response.json()


def generate(client, tournament, admin, round_number=None):
    """Generate a round. By default the one the view offers (next_round), as
    the organizer's page does."""
    if round_number is None:
        round_number = swiss(client, tournament)["next_round"] or 1
    return client.post(
        url(tournament, "/swiss/rounds"), json={"round": round_number}, headers=admin
    )


def report(client, tournament, admin, match_id, team1_score, team2_score):
    return client.put(
        url(tournament, f"/swiss/matches/{match_id}/score"),
        json={"team1_score": team1_score, "team2_score": team2_score},
        headers=admin,
    )


def names(match):
    return tuple(t and t["name"] for t in (match["team1"], match["team2"]))


def latest_round(view):
    return view["rounds"][-1]


def play_round(client, tournament, admin, view, winner=1):
    """Report every unplayed match of the latest round: team ``winner`` wins."""
    for match in latest_round(view)["matches"]:
        if match["is_bye"]:
            continue
        scores = (2, 0) if winner == 1 else (0, 2)
        response = report(client, tournament, admin, match["id"], *scores)
        assert response.status_code == 200, response.text
        view = response.json()
    return view


def standing(view, name):
    return next(s for s in view["standings"] if s["team"]["name"] == name)


# --- Creating a Swiss tournament (TE-30) ------------------------------------


def test_swiss_defaults_to_three_wins_and_three_losses(tournament):
    assert tournament["format"] == "swiss"
    assert tournament["wins_to_advance"] == 3
    assert tournament["losses_to_eliminate"] == 3
    assert tournament["status"] == "setting_up"


def test_organizer_sets_the_thresholds(client):
    response = create(client, wins_to_advance=2, losses_to_eliminate=4)

    assert response.status_code == 201
    created = response.json()
    assert (created["wins_to_advance"], created["losses_to_eliminate"]) == (2, 4)
    fetched = client.get(f"/api/tournaments/{created['id']}").json()
    assert (fetched["wins_to_advance"], fetched["losses_to_eliminate"]) == (2, 4)


def test_single_elimination_has_no_thresholds(client):
    created = client.post("/api/tournaments", json=SINGLE).json()
    assert created["wins_to_advance"] is None
    assert created["losses_to_eliminate"] is None


def test_thresholds_are_refused_for_single_elimination(client):
    response = client.post("/api/tournaments", json={**SINGLE, "wins_to_advance": 3})

    assert response.status_code == 422
    assert errors_by_field(response) == {
        "wins_to_advance": "Wins to advance only applies to Swiss tournaments."
    }


def test_null_thresholds_are_fine_for_single_elimination(client):
    response = client.post(
        "/api/tournaments",
        json={**SINGLE, "wins_to_advance": None, "losses_to_eliminate": None},
    )
    assert response.status_code == 201


@pytest.mark.parametrize(
    ("field", "value", "message"),
    [
        ("wins_to_advance", 0, "Wins to advance must be between 1 and 10."),
        ("wins_to_advance", 11, "Wins to advance must be between 1 and 10."),
        ("losses_to_eliminate", -1, "Losses to eliminate must be between 1 and 10."),
        ("losses_to_eliminate", "3", "Losses to eliminate must be a whole number."),
        ("wins_to_advance", 2.5, "Wins to advance must be a whole number."),
        ("wins_to_advance", True, "Wins to advance must be a whole number."),
    ],
)
def test_invalid_thresholds_have_clear_messages(client, field, value, message):
    response = create(client, **{field: value})

    assert response.status_code == 422
    assert errors_by_field(response) == {field: message}


def test_bad_format_does_not_also_blame_the_thresholds(client):
    response = create(client, format="round_robin", wins_to_advance=3)

    assert response.status_code == 422
    assert set(errors_by_field(response)) == {"format"}


# --- Before the stage starts ------------------------------------------------


def test_view_before_round_one(client, tournament, admin):
    add_teams(client, tournament, admin, ["A", "B", "C"])

    view = swiss(client, tournament)

    assert view["started"] is False
    assert view["rounds"] == []
    assert view["complete"] is False
    assert view["next_round"] == 1
    assert view["next_round_blocked_reason"] is None
    assert [s["team"]["name"] for s in view["standings"]] == ["A", "B", "C"]
    assert all(
        (s["wins"], s["losses"], s["status"]) == (0, 0, "active")
        for s in view["standings"]
    )


def test_round_one_needs_two_teams(client, tournament, admin):
    add_teams(client, tournament, admin, ["A"])
    message = "A tournament needs at least 2 teams before the Swiss stage can start."
    assert swiss(client, tournament)["next_round_blocked_reason"] == message

    response = generate(client, tournament, admin)

    assert response.status_code == 409
    assert response.json()["detail"] == message
    assert swiss(client, tournament)["started"] is False


def test_generating_needs_the_organizer_token(client, tournament, admin):
    add_teams(client, tournament, admin, ["A", "B"])

    assert generate(client, tournament, {}).status_code == 403
    assert generate(client, tournament, {"X-Admin-Token": "wrong"}).status_code == 403
    assert swiss(client, tournament)["started"] is False


def test_unknown_tournament_is_404(client):
    assert client.get("/api/tournaments/nope/swiss").status_code == 404


# --- Round 1 (TE-30) --------------------------------------------------------


def test_round_one_pairs_top_half_of_the_seeds_against_bottom_half(
    client, tournament, admin
):
    add_teams(client, tournament, admin, list("ABCDEFGH"))

    response = generate(client, tournament, admin)

    assert response.status_code == 201
    view = response.json()
    assert view["started"] is True
    assert [names(m) for m in view["rounds"][0]["matches"]] == [
        ("A", "E"),
        ("B", "F"),
        ("C", "G"),
        ("D", "H"),
    ]
    assert view["rounds"][0]["complete"] is False
    assert view == swiss(client, tournament)


def test_round_one_follows_the_seeding_not_the_order_added(client, tournament, admin):
    ids = add_teams(client, tournament, admin, list("ABCD"))
    client.put(
        url(tournament, "/teams/seeding"),
        json={"team_ids": [ids["D"], ids["C"], ids["B"], ids["A"]]},
        headers=admin,
    )

    view = generate(client, tournament, admin).json()

    assert [names(m) for m in view["rounds"][0]["matches"]] == [("D", "B"), ("C", "A")]


def test_starting_locks_the_teams_and_puts_the_tournament_in_progress(
    client, tournament, admin
):
    add_teams(client, tournament, admin, ["A", "B"])
    generate(client, tournament, admin)

    response = client.post(
        url(tournament, "/teams"), json={"name": "Late"}, headers=admin
    )
    assert response.status_code == 409
    assert response.json()["detail"] == SWISS_TEAMS_LOCKED
    assert client.get(url(tournament, "/teams")).json()["locked"] is True
    assert client.get(url(tournament)).json()["status"] == "in_progress"


def test_odd_team_count_gives_the_lowest_seed_a_bye_that_counts_as_a_win(
    client, tournament, admin
):
    add_teams(client, tournament, admin, list("ABCDE"))

    view = generate(client, tournament, admin).json()

    matches = view["rounds"][0]["matches"]
    assert [names(m) for m in matches] == [("A", "C"), ("B", "D"), ("E", None)]
    bye = matches[-1]
    assert bye["is_bye"] is True
    assert bye["winner_id"] == bye["team1"]["id"]
    assert (standing(view, "E")["wins"], standing(view, "E")["byes"]) == (1, 1)

    response = report(client, tournament, admin, bye["id"], 1, 0)
    assert response.status_code == 409
    assert response.json()["detail"] == BYE_MATCH


# --- Reporting --------------------------------------------------------------


@pytest.fixture
def started(client, tournament, admin):
    """A-H seeded 1-8, round 1 generated: A-E, B-F, C-G, D-H."""
    add_teams(client, tournament, admin, list("ABCDEFGH"))
    return generate(client, tournament, admin).json()


def test_report_updates_records(client, tournament, admin, started):
    match = started["rounds"][0]["matches"][0]  # A v E

    response = report(client, tournament, admin, match["id"], 1, 2)

    assert response.status_code == 200
    view = response.json()
    reported = view["rounds"][0]["matches"][0]
    assert (reported["team1_score"], reported["team2_score"]) == (1, 2)
    assert reported["winner_id"] == match["team2"]["id"]
    assert (standing(view, "E")["wins"], standing(view, "E")["losses"]) == (1, 0)
    assert (standing(view, "A")["wins"], standing(view, "A")["losses"]) == (0, 1)


def test_ties_are_refused(client, tournament, admin, started):
    match = started["rounds"][0]["matches"][0]

    response = report(client, tournament, admin, match["id"], 1, 1)

    assert response.status_code == 422
    assert response.json()["detail"] == TIE_NOT_ALLOWED


def test_result_can_be_corrected_during_its_round(client, tournament, admin, started):
    match = started["rounds"][0]["matches"][0]
    report(client, tournament, admin, match["id"], 2, 0)

    view = report(client, tournament, admin, match["id"], 0, 2).json()

    assert (standing(view, "A")["wins"], standing(view, "A")["losses"]) == (0, 1)
    assert (standing(view, "E")["wins"], standing(view, "E")["losses"]) == (1, 0)


def test_result_cannot_be_changed_once_the_next_round_exists(
    client, tournament, admin, started
):
    view = play_round(client, tournament, admin, started)
    generate(client, tournament, admin)
    match = view["rounds"][0]["matches"][0]

    response = report(client, tournament, admin, match["id"], 0, 2)

    assert response.status_code == 409
    assert response.json()["detail"] == ROUND_CLOSED


def test_report_needs_the_organizer_token(client, tournament, admin, started):
    match = started["rounds"][0]["matches"][0]
    assert report(client, tournament, {}, match["id"], 2, 0).status_code == 403
    assert swiss(client, tournament) == started


def test_match_from_another_tournament_is_404(client, tournament, admin, started):
    other = create(client).json()
    other_admin = {"X-Admin-Token": other["admin_token"]}
    match = started["rounds"][0]["matches"][0]

    response = report(client, other, other_admin, match["id"], 2, 0)

    assert response.status_code == 404


# --- Later rounds (TE-31) ---------------------------------------------------


def test_next_round_waits_for_every_result(client, tournament, admin, started):
    first = started["rounds"][0]["matches"][0]
    view = report(client, tournament, admin, first["id"], 2, 0).json()
    assert view["next_round"] == 2
    assert view["next_round_blocked_reason"] == round_not_finished(1, 3)

    response = generate(client, tournament, admin)

    assert response.status_code == 409
    assert response.json()["detail"] == round_not_finished(1, 3)
    assert len(swiss(client, tournament)["rounds"]) == 1


def test_page_left_open_cannot_skip_a_round(client, tournament, admin, started):
    """Tab A shows "Generate round 2". Meanwhile tab B generates round 2 and
    reports it. Tab A's click must not create round 3."""
    view = play_round(client, tournament, admin, started)
    assert view["next_round"] == 2  # What tab A is showing.
    view = play_round(
        client, tournament, admin, generate(client, tournament, admin, 2).json()
    )

    response = generate(client, tournament, admin, 2)

    assert response.status_code == 409
    assert response.json()["detail"] == wrong_round(2, 3)
    assert len(swiss(client, tournament)["rounds"]) == 2


def test_round_number_ahead_of_the_stage_is_refused(client, tournament, admin, started):
    response = generate(client, tournament, admin, 5)

    assert response.status_code == 409
    assert response.json()["detail"] == wrong_round(5, 2)


def test_starting_also_names_round_one(client, tournament, admin):
    add_teams(client, tournament, admin, ["A", "B"])
    assert generate(client, tournament, admin, 2).status_code == 409
    assert swiss(client, tournament)["started"] is False
    assert generate(client, tournament, admin, 1).status_code == 201


@pytest.mark.parametrize(
    ("body", "message"),
    [
        (None, "Request body is required."),
        ({}, "Round is required."),
        ({"round": 0}, "Input should be greater than or equal to 1"),
        ({"round": "2"}, "Input should be a valid integer"),
    ],
)
def test_round_number_is_validated(client, tournament, admin, body, message):
    add_teams(client, tournament, admin, ["A", "B"])
    response = client.post(url(tournament, "/swiss/rounds"), json=body, headers=admin)

    assert response.status_code == 422
    assert response.json()["detail"] == message or message in str(
        response.json()["errors"]
    )


def test_one_match_left_message_is_singular():
    assert round_not_finished(2, 1).startswith("Round 2 still has 1 match without")


def test_round_two_pairs_teams_with_the_same_record(client, tournament, admin, started):
    view = play_round(client, tournament, admin, started)
    assert view["rounds"][0]["complete"] is True
    assert view["next_round_blocked_reason"] is None

    response = generate(client, tournament, admin)

    assert response.status_code == 201
    view = response.json()
    # Winners A-D (1-0) and losers E-H (0-1), top half vs bottom half in each.
    assert [names(m) for m in view["rounds"][1]["matches"]] == [
        ("A", "C"),
        ("B", "D"),
        ("E", "G"),
        ("F", "H"),
    ]


def test_full_stage_marks_teams_advanced_and_eliminated(client, tournament, admin):
    """8 teams, 2 wins to advance and 2 losses to eliminate. Team1 always
    wins. Teams that reach a threshold are no longer paired; once nobody is
    left the tournament is Complete."""
    created = create(client, wins_to_advance=2, losses_to_eliminate=2).json()
    headers = {"X-Admin-Token": created["admin_token"]}
    add_teams(client, created, headers, list("ABCDEFGH"))
    view = generate(client, created, headers).json()
    met = set()
    while True:
        for match in latest_round(view)["matches"]:
            pair = frozenset(t["id"] for t in (match["team1"], match["team2"]) if t)
            assert pair not in met, "rematch"
            met.add(pair)
            for team in (match["team1"], match["team2"]):
                if team:
                    assert standing(view, team["name"])["status"] == "active"
        view = play_round(client, created, headers, view)
        if view["complete"]:
            break
        view = generate(client, created, headers).json()

    assert len(view["rounds"]) == 3
    statuses = {s["team"]["name"]: s["status"] for s in view["standings"]}
    assert list(statuses.values()).count("advanced") == 4
    assert list(statuses.values()).count("eliminated") == 4
    # Standings: advanced first (2-0 before 2-1), eliminated last.
    assert [(s["wins"], s["losses"]) for s in view["standings"]] == [
        (2, 0),
        (2, 0),
        (2, 1),
        (2, 1),
        (1, 2),
        (1, 2),
        (0, 2),
        (0, 2),
    ]
    assert view["next_round"] is None
    assert view["next_round_blocked_reason"] is None

    tournament = client.get(f"/api/tournaments/{created['id']}").json()
    assert tournament["status"] == "complete"
    assert tournament["completed_at"] is not None

    response = generate(client, created, headers)
    assert response.status_code == 409
    assert response.json()["detail"] == STAGE_COMPLETE


def test_last_team_left_gets_a_bye_that_can_finish_the_stage(client):
    """3 teams, 1 win to advance, 2 losses to eliminate. Round 1: A beats B,
    C has the bye. B is the only team left, so round 2 is just B's bye, and
    that finishes the stage."""
    created = create(client, wins_to_advance=1, losses_to_eliminate=2).json()
    headers = {"X-Admin-Token": created["admin_token"]}
    add_teams(client, created, headers, list("ABC"))
    view = play_round(
        client, created, headers, generate(client, created, headers).json()
    )
    assert standing(view, "B")["status"] == "active"

    view = generate(client, created, headers).json()

    assert [names(m) for m in view["rounds"][1]["matches"]] == [("B", None)]
    assert view["complete"] is True
    assert all(s["status"] == "advanced" for s in view["standings"])
    assert (
        client.get(f"/api/tournaments/{created['id']}").json()["status"] == "complete"
    )


def test_correction_that_reopens_the_stage_clears_completion():
    tournament = Tournament(completed_at=datetime.now(timezone.utc))
    still_playing = SwissRecord(team=1, seed_rank=0, status=SwissStatus.active)
    state = SwissState(tournament, teams=[], rounds=[[]], records=[still_playing])

    sync_completion(state)

    assert tournament.completed_at is None


def test_completion_time_is_kept_when_still_complete():
    when = datetime(2026, 12, 1, tzinfo=timezone.utc)
    tournament = Tournament(completed_at=when)
    done = SwissRecord(team=1, seed_rank=0, status=SwissStatus.advanced)
    state = SwissState(tournament, teams=[], rounds=[[]], records=[done])

    sync_completion(state)

    assert tournament.completed_at == when


# --- Formats don't mix ------------------------------------------------------


def test_swiss_tournament_has_no_elimination_bracket(
    client, tournament, admin, started
):
    response = client.post(url(tournament, "/bracket"), headers=admin)
    assert response.status_code == 409
    assert response.json()["detail"] == NOT_SINGLE_ELIMINATION
    assert client.get(url(tournament, "/bracket")).json() == {
        "generated": False,
        "rounds": [],
        "champion": None,
    }


def test_elimination_score_endpoint_refuses_swiss_matches(
    client, tournament, admin, started
):
    match = started["rounds"][0]["matches"][0]

    response = client.put(
        url(tournament, f"/matches/{match['id']}/score"),
        json={"team1_score": 2, "team2_score": 0},
        headers=admin,
    )

    assert response.status_code == 409
    assert response.json()["detail"] == SWISS_MATCH
    assert swiss(client, tournament) == started


def test_swiss_endpoints_refuse_single_elimination(client):
    created = client.post("/api/tournaments", json=SINGLE).json()
    headers = {"X-Admin-Token": created["admin_token"]}
    base = f"/api/tournaments/{created['id']}/swiss"

    assert client.get(base).json()["detail"] == NOT_SWISS
    assert client.get(base).status_code == 409
    assert (
        client.post(f"{base}/rounds", json={"round": 1}, headers=headers).status_code
        == 409
    )
    response = client.put(
        f"{base}/matches/1/score",
        json={"team1_score": 2, "team2_score": 0},
        headers=headers,
    )
    assert response.status_code == 409


# --- Standings and tiebreakers (TE-8) ---------------------------------------


def opponents(view, name):
    """A team's opponents as (name or "bye", result)."""
    return [
        (o["team"]["name"] if o["team"] else "bye", o["result"])
        for o in standing(view, name)["opponents"]
    ]


def test_standings_start_with_no_opponents_and_no_buchholz(client, tournament, admin):
    add_teams(client, tournament, admin, list("ABC"))

    view = swiss(client, tournament)

    assert all((s["buchholz"], s["opponents"]) == (0, []) for s in view["standings"])


def test_standings_list_opponents_played_with_results(
    client, tournament, admin, started
):
    view = play_round(client, tournament, admin, started)  # A-D beat E-H
    view = generate(client, tournament, admin).json()  # A-C, B-D, E-G, F-H

    assert opponents(view, "A") == [("E", "win"), ("C", None)]
    assert opponents(view, "E") == [("A", "loss"), ("G", None)]
    assert standing(view, "A")["opponents"][0]["team"] == {
        "id": standing(view, "E")["team"]["id"],
        "name": "E",
        "seed": 5,
    }


def test_a_bye_is_listed_as_a_win_without_an_opponent(client, tournament, admin):
    add_teams(client, tournament, admin, list("ABC"))

    view = generate(client, tournament, admin).json()  # A v B, C has the bye

    assert opponents(view, "C") == [("bye", "win")]
    assert standing(view, "C")["buchholz"] == 0


def test_reporting_a_result_updates_the_tiebreakers_straight_away(
    client, tournament, admin, started
):
    """Round 2 of 8 teams: A v C, B v D, E v G, F v H. When A beats C, E
    (who lost to A in round 1) gains Buchholz before anything else is
    reported, in the report's response and in the public view."""
    view = play_round(client, tournament, admin, started)
    view = generate(client, tournament, admin).json()
    assert standing(view, "E")["buchholz"] == 1  # A is 1-0
    a_v_c = view["rounds"][1]["matches"][0]
    assert names(a_v_c) == ("A", "C")

    response = report(client, tournament, admin, a_v_c["id"], 2, 1)

    assert response.status_code == 200
    view = response.json()
    assert standing(view, "E")["buchholz"] == 2  # A is now 2-0
    assert standing(view, "A")["buchholz"] == 0 + 1  # E (0-1), C (1-1)
    assert standing(view, "C")["buchholz"] == 0 + 2  # G (0-1), A (2-0)
    assert client.get(url(tournament, "/public")).json()["swiss"] == view


def test_teams_with_the_same_record_are_ordered_by_buchholz_then_seed(
    client, tournament, admin, started
):
    """Round 1: E upsets A, B, C and D win. Round 2: B beats D, C beats E,
    A beats G, F beats H. The 1-1 teams are then:

    * E (seed 5): beat A (1-1), lost to C (2-0), Buchholz 3
    * D (seed 4): beat H (0-2), lost to B (2-0), Buchholz 2
    * F (seed 6): lost to B (2-0), beat H (0-2), Buchholz 2
    * A (seed 1): lost to E (1-1), beat G (0-2), Buchholz 1
    """
    a_v_e, *others = started["rounds"][0]["matches"]
    assert report(client, tournament, admin, a_v_e["id"], 0, 2).status_code == 200
    for match in others:
        assert report(client, tournament, admin, match["id"], 2, 0).status_code == 200
    view = generate(client, tournament, admin).json()
    assert [names(m) for m in latest_round(view)["matches"]] == [
        ("B", "D"),
        ("C", "E"),
        ("A", "G"),
        ("F", "H"),
    ]

    view = play_round(client, tournament, admin, view)

    assert [
        (s["team"]["name"], f"{s['wins']}-{s['losses']}", s["buchholz"])
        for s in view["standings"]
    ] == [
        ("B", "2-0", 1 + 1),  # F, D
        ("C", "2-0", 0 + 1),  # G, E
        ("E", "1-1", 3),
        ("D", "1-1", 2),
        ("F", "1-1", 2),
        ("A", "1-1", 1),
        ("G", "0-2", 2 + 1),  # C, A
        ("H", "0-2", 1 + 1),  # D, F
    ]
    assert view == swiss(client, tournament)


# --- Public view ------------------------------------------------------------


def test_public_view_includes_the_swiss_stage(client, tournament, admin, started):
    body = client.get(url(tournament, "/public")).json()

    assert body["swiss"] == swiss(client, tournament)
    assert body["bracket"]["generated"] is False
    assert body["tournament"]["wins_to_advance"] == 3
    assert "admin_token" not in str(body)


# --- Locking ----------------------------------------------------------------


def test_generating_takes_the_lock_before_reading_the_results(
    client, tournament, admin, monkeypatch
):
    add_teams(client, tournament, admin, ["A", "B"])
    events = []
    real_lock = tournaments_router.lock_tournament
    real_load = swiss_router.load_state

    def spy_lock(db, tid):
        events.append("lock")
        return real_lock(db, tid)

    def spy_load(db, t):
        events.append("load")
        return real_load(db, t)

    monkeypatch.setattr(tournaments_router, "lock_tournament", spy_lock)
    monkeypatch.setattr(swiss_router, "load_state", spy_load)

    assert generate(client, tournament, admin, 1).status_code == 201

    assert events[0] == "lock"
    assert "load" in events
    assert events.count("lock") == 1


def test_swiss_report_takes_the_lock_before_reading_a_match(
    client, tournament, admin, started, monkeypatch
):
    events = []
    real_lock = tournaments_router.lock_tournament
    real_get = Session.get

    def spy_lock(db, tid):
        events.append(("lock", tid))
        return real_lock(db, tid)

    def spy_get(self, entity, *args, **kwargs):
        events.append(("get", entity.__name__))
        return real_get(self, entity, *args, **kwargs)

    monkeypatch.setattr(tournaments_router, "lock_tournament", spy_lock)
    monkeypatch.setattr(Session, "get", spy_get)

    match = started["rounds"][0]["matches"][0]
    assert report(client, tournament, admin, match["id"], 2, 0).status_code == 200

    assert events[0] == ("lock", tournament["id"])
    assert ("get", "Match") in events
    assert events.count(("lock", tournament["id"])) == 1
