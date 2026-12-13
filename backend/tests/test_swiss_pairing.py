# AI-generated: this whole file was written by Claude Code (Claude Opus 5.5),
# in TE-7 (PR #10). Every commit to it is co-authored by Claude. See "AI
# Assistance" in README.md.

"""Swiss records and pairing rules (TE-7: TE-30, TE-31, TE-32).

Pure-function tests of app/swiss.py; no database. ``test_swiss_api.py``
covers the endpoints.
"""

import random

import pytest

from app.swiss import (
    SwissRecord,
    SwissResult,
    SwissStatus,
    pair_first_round,
    pair_next_round,
    standings,
    tally,
)


def record(team, seed_rank, wins=0, losses=0, opponents=(), byes=0, status=None):
    return SwissRecord(
        team=team,
        seed_rank=seed_rank,
        wins=wins,
        losses=losses,
        byes=byes,
        opponents=set(opponents),
        status=status or SwissStatus.active,
    )


def teams_in(pairings):
    return [t for pair in pairings for t in pair if t is not None]


def rematches(pairings, records):
    by_team = {r.team: r for r in records}
    count = 0
    for a, b in pairings:
        if b is None:
            count += by_team[a].byes > 0
        else:
            count += b in by_team[a].opponents
    return count


def mismatch(pairings, records):
    by_team = {r.team: r for r in records}
    active = [r for r in records if r.status is SwissStatus.active]
    bye_wins = min(r.wins for r in active) - 1
    return sum(
        (by_team[a].wins - (by_team[b].wins if b is not None else bye_wins)) ** 2
        for a, b in pairings
    )


# --- Round 1 ----------------------------------------------------------------


def test_round_one_pairs_top_half_against_bottom_half():
    assert pair_first_round(list("ABCDEFGH")) == [
        ("A", "E"),
        ("B", "F"),
        ("C", "G"),
        ("D", "H"),
    ]


def test_round_one_with_an_odd_count_gives_the_lowest_seed_the_bye():
    assert pair_first_round(list("ABCDE")) == [("A", "C"), ("B", "D"), ("E", None)]


def test_round_one_with_two_teams():
    assert pair_first_round(["A", "B"]) == [("A", "B")]


def test_round_one_with_three_teams():
    assert pair_first_round(["A", "B", "C"]) == [("A", "B"), ("C", None)]


@pytest.mark.parametrize("entrants", [[], ["A"]])
def test_round_one_needs_two_teams(entrants):
    with pytest.raises(ValueError):
        pair_first_round(entrants)


# --- Records ----------------------------------------------------------------


def test_tally_counts_wins_losses_byes_and_opponents():
    results = [
        SwissResult("A", "C", "A"),
        SwissResult("B", "D", "D"),
        SwissResult("E", None, "E"),
    ]
    records = {r.team: r for r in tally(list("ABCDE"), results, 3, 3)}

    assert (records["A"].wins, records["A"].losses) == (1, 0)
    assert (records["B"].wins, records["B"].losses) == (0, 1)
    assert (records["D"].wins, records["D"].losses) == (1, 0)
    assert records["A"].opponents == {"C"}
    assert records["C"].opponents == {"A"}
    assert (records["E"].wins, records["E"].byes, records["E"].opponents) == (
        1,
        1,
        set(),
    )
    assert [r.seed_rank for r in tally(list("ABCDE"), results, 3, 3)] == [
        0,
        1,
        2,
        3,
        4,
    ]


def test_unreported_match_counts_as_played_but_not_as_a_result():
    records = {
        r.team: r for r in tally(["A", "B"], [SwissResult("A", "B", None)], 3, 3)
    }
    assert (records["A"].wins, records["A"].losses) == (0, 0)
    assert records["A"].opponents == {"B"}


def test_thresholds_mark_teams_advanced_and_eliminated():
    results = [
        SwissResult("A", "B", "A"),
        SwissResult("A", "C", "A"),
        SwissResult("B", "C", "B"),
    ]
    records = {r.team: r for r in tally(list("ABC"), results, 2, 2)}

    assert records["A"].status is SwissStatus.advanced  # 2-0
    assert records["B"].status is SwissStatus.active  # 1-1
    assert records["C"].status is SwissStatus.eliminated  # 0-2


def test_standings_put_advanced_first_and_eliminated_last():
    records = [
        record("Elim 2-3", 0, 2, 3, status=SwissStatus.eliminated),
        record("Active 1-1", 1, 1, 1),
        record("Adv 3-2", 2, 3, 2, status=SwissStatus.advanced),
        record("Adv 3-0", 3, 3, 0, status=SwissStatus.advanced),
        record("Active 2-0", 4, 2, 0),
        record("Elim 0-3", 5, 0, 3, status=SwissStatus.eliminated),
    ]
    assert [r.team for r in standings(records)] == [
        "Adv 3-0",
        "Adv 3-2",
        "Active 2-0",
        "Active 1-1",
        "Elim 2-3",
        "Elim 0-3",
    ]


# --- Later rounds: clean pairings -------------------------------------------


def test_later_round_pairs_teams_with_the_same_record():
    entrants = list("ABCDEFGH")
    round_one = [SwissResult(a, b, a) for a, b in pair_first_round(entrants)]
    records = tally(entrants, round_one, 3, 3)

    # Winners A-D are 1-0, losers E-H are 0-1. Top half vs bottom half in each.
    assert pair_next_round(records) == [
        ("A", "C"),
        ("B", "D"),
        ("E", "G"),
        ("F", "H"),
    ]


def test_group_order_follows_seed_not_name():
    # 1-0 group in seed order: B (seed rank 0), A (1), D (2), C (3).
    records = [
        record("B", 0, 1, 0, opponents={"x"}),
        record("A", 1, 1, 0, opponents={"y"}),
        record("D", 2, 1, 0, opponents={"z"}),
        record("C", 3, 1, 0, opponents={"w"}),
    ]
    assert pair_next_round(records) == [("B", "D"), ("A", "C")]


def test_advanced_and_eliminated_teams_are_not_paired():
    records = [
        record("A", 0, 3, 0, status=SwissStatus.advanced),
        record("B", 1, 2, 1),
        record("C", 2, 2, 1),
        record("D", 3, 1, 2),
        record("E", 4, 1, 2),
        record("F", 5, 0, 3, status=SwissStatus.eliminated),
    ]
    pairings = pair_next_round(records)

    assert pairings == [("B", "C"), ("D", "E")]


def test_no_teams_left_to_pair_is_an_error():
    records = [
        record("A", 0, 3, 0, status=SwissStatus.advanced),
        record("B", 1, 0, 3, status=SwissStatus.eliminated),
    ]
    with pytest.raises(ValueError):
        pair_next_round(records)


# --- Rematch avoidance ------------------------------------------------------


def test_rematch_is_avoided_within_the_record_group():
    # All 1-1. The standard pairing would be A-C and B-D, but A has already
    # played C. Swapping partners inside the group keeps everyone on 1-1.
    records = [
        record("A", 0, 1, 1, opponents={"C", "x1"}),
        record("B", 1, 1, 1, opponents={"x2", "x3"}),
        record("C", 2, 1, 1, opponents={"A", "x4"}),
        record("D", 3, 1, 1, opponents={"x5", "x6"}),
    ]
    pairings = pair_next_round(records)

    assert rematches(pairings, records) == 0
    assert mismatch(pairings, records) == 0
    assert pairings == [("A", "D"), ("B", "C")]


def test_rematch_is_avoided_by_floating_when_the_group_has_no_other_option():
    # A and B are the only 2-0 teams and have played each other, so the
    # closest valid pairing floats them down to the 1-1 teams, one each.
    records = [
        record("A", 0, 2, 0, opponents={"B", "E"}),
        record("B", 1, 2, 0, opponents={"A", "F"}),
        record("C", 2, 1, 1, opponents={"E", "x1"}),
        record("D", 3, 1, 1, opponents={"F", "x2"}),
        record("E", 4, 0, 2, opponents={"A", "C"}),
        record("F", 5, 0, 2, opponents={"B", "D"}),
    ]
    pairings = pair_next_round(records)

    assert rematches(pairings, records) == 0
    # Two teams each moved one group up or down: (2-1)^2 * 2 = 2, and E-F.
    assert mismatch(pairings, records) == 2
    assert ("E", "F") in pairings
    assert {frozenset(p) for p in pairings if "E" not in p} in (
        {frozenset("AC"), frozenset("BD")},
        {frozenset("AD"), frozenset("BC")},
    )


def test_rematch_in_the_whole_tournament_history_is_avoided():
    # C's only same-record option is D, whom C played two rounds ago.
    records = [
        record("A", 0, 2, 1, opponents={"x1", "x2", "B"}),
        record("B", 1, 2, 1, opponents={"x3", "x4", "A"}),
        record("C", 2, 1, 2, opponents={"D", "x5", "x6"}),
        record("D", 3, 1, 2, opponents={"C", "x7", "x8"}),
    ]
    pairings = pair_next_round(records)

    assert rematches(pairings, records) == 0
    assert all(b not in {r.team: r for r in records}[a].opponents for a, b in pairings)


def test_odd_group_floats_its_lowest_team_to_the_top_of_the_group_below():
    records = [
        record("A", 0, 1, 0),
        record("B", 1, 1, 0),
        record("C", 2, 1, 0),
        record("D", 3, 0, 1),
        record("E", 4, 0, 1),
        record("F", 5, 0, 1),
    ]
    assert pair_next_round(records) == [("A", "B"), ("C", "D"), ("E", "F")]


def higher_seed_wins_round_one(team_count):
    entrants = list(range(1, team_count + 1))
    results = [SwissResult(a, b, a) for a, b in pair_first_round(entrants)]
    return tally(entrants, results, 3, 3)


def test_group_that_loses_a_floater_pairs_its_remaining_halves():
    """10 teams, higher seed wins round 1: 1-5 at 1-0, 6-10 at 0-1. Seed 5
    floats down to seed 6; the rest of each group is top half vs bottom
    half over the teams left (7v9, 8v10, not 7v8, 9v10)."""
    assert pair_next_round(higher_seed_wins_round_one(10)) == [
        (1, 3),
        (2, 4),
        (5, 6),
        (7, 9),
        (8, 10),
    ]


def test_fourteen_teams_after_a_float():
    assert pair_next_round(higher_seed_wins_round_one(14)) == [
        (1, 4),
        (2, 5),
        (3, 6),
        (7, 8),
        (9, 12),
        (10, 13),
        (11, 14),
    ]


def standard_halves(group):
    """Top half vs bottom half, in standings order."""
    half = len(group) // 2
    return [(group[i], group[i + half]) for i in range(half)]


@pytest.mark.parametrize("seed", range(150))
def test_every_group_uses_top_half_vs_bottom_half_when_it_can(seed):
    """For each record group, take the teams paired inside it. Whenever the
    standard top-vs-bottom pairing of those teams has no rematch, that is
    the pairing used."""
    rng = random.Random(seed)
    records = random_stage(rng, rng.randint(6, 32), rng.randint(1, 5))
    if not any(r.status is SwissStatus.active for r in records):
        return
    by_team = {r.team: r for r in records}
    pairings = pair_next_round(records)

    inside: dict[int, list] = {}
    for a, b in pairings:
        if b is not None and by_team[a].wins == by_team[b].wins:
            inside.setdefault(by_team[a].wins, []).extend((a, b))
    for teams in inside.values():
        group = sorted(teams, key=lambda t: (by_team[t].losses, by_team[t].seed_rank))
        standard = standard_halves(group)
        if all(b not in by_team[a].opponents for a, b in standard):
            used = {frozenset(p) for p in pairings if set(p) <= set(group)}
            assert used == {frozenset(p) for p in standard}


def test_unavoidable_rematch_uses_as_few_as_possible():
    # Only B and C are left, and they have met. A rematch is the only way to
    # keep the stage going, so it is used.
    records = [
        record("A", 0, 3, 0, status=SwissStatus.advanced),
        record("B", 1, 2, 1, opponents={"C", "A", "D"}),
        record("C", 2, 1, 2, opponents={"B", "A", "D"}),
        record("D", 3, 0, 3, status=SwissStatus.eliminated),
    ]
    assert pair_next_round(records) == [("B", "C")]


# --- Byes -------------------------------------------------------------------


def test_bye_goes_to_the_lowest_team_in_the_lowest_group():
    records = [
        record("A", 0, 1, 0),
        record("B", 1, 1, 0),
        record("C", 2, 0, 1),
        record("D", 3, 0, 1),
        record("E", 4, 0, 1),
    ]
    pairings = pair_next_round(records)

    assert pairings[-1] == ("E", None)
    assert pairings[:-1] == [("A", "B"), ("C", "D")]


def test_no_team_gets_a_second_bye_if_another_can_take_it():
    records = [
        record("A", 0, 1, 0),
        record("B", 1, 1, 0),
        record("C", 2, 0, 1),
        record("D", 3, 0, 1),
        record("E", 4, 1, 0, byes=1),
    ]
    pairings = pair_next_round(records)

    assert ("E", None) not in pairings
    assert pairings[-1] == ("D", None)
    assert rematches(pairings, records) == 0


def test_last_team_standing_gets_a_bye():
    records = [
        record("A", 0, 3, 0, status=SwissStatus.advanced),
        record("B", 1, 2, 2),
        record("C", 2, 0, 3, status=SwissStatus.eliminated),
    ]
    assert pair_next_round(records) == [("B", None)]


# --- Properties -------------------------------------------------------------


def all_pairings(teams):
    """Every way to pair ``teams`` (None stands in for the bye)."""
    if not teams:
        yield []
        return
    first, rest = teams[0], teams[1:]
    for i, other in enumerate(rest):
        for tail in all_pairings(rest[:i] + rest[i + 1 :]):
            yield [(first, other), *tail]


def best_cost(records):
    active = [r for r in records if r.status is SwissStatus.active]
    teams = [r.team for r in active]
    if len(teams) % 2:
        teams.append(None)
    best = None
    for pairing in all_pairings(teams):
        normalized = [(a, b) if a is not None else (b, a) for a, b in pairing]
        cost = (rematches(normalized, records), mismatch(normalized, records))
        best = cost if best is None else min(best, cost)
    return best


def random_stage(rng, team_count, rounds):
    """Play ``rounds`` rounds with random winners; returns the records."""
    entrants = list(range(team_count))
    wins_to_advance, losses_to_eliminate = rng.randint(2, 4), rng.randint(2, 4)
    results = [
        SwissResult(a, b, a if b is None else rng.choice((a, b)))
        for a, b in pair_first_round(entrants)
    ]
    for _ in range(rounds - 1):
        records = tally(entrants, results, wins_to_advance, losses_to_eliminate)
        if not any(r.status is SwissStatus.active for r in records):
            break
        results += [
            SwissResult(a, b, a if b is None else rng.choice((a, b)))
            for a, b in pair_next_round(records)
        ]
    return tally(entrants, results, wins_to_advance, losses_to_eliminate)


@pytest.mark.parametrize("seed", range(120))
def test_pairing_is_the_closest_valid_pairing(seed):
    """Compared against every possible pairing, on rematches first and then
    record mismatch, for small random stages."""
    rng = random.Random(seed)
    records = random_stage(rng, rng.randint(2, 9), rng.randint(1, 5))
    if not any(r.status is SwissStatus.active for r in records):
        return
    pairings = pair_next_round(records)

    active = {r.team for r in records if r.status is SwissStatus.active}
    assert sorted(teams_in(pairings)) == sorted(active)
    assert sum(b is None for _, b in pairings) == len(active) % 2
    assert (rematches(pairings, records), mismatch(pairings, records)) == best_cost(
        records
    )


@pytest.mark.parametrize("seed", range(25))
def test_sixteen_team_stage_runs_clean(seed):
    """16 teams, 3 wins to advance and 3 losses to eliminate (the usual major
    format): 5 rounds, 8 advance and 8 go out, every round pairs teams with
    the same record, and nobody meets the same opponent twice."""
    rng = random.Random(seed)
    entrants = [f"T{i}" for i in range(16)]
    results = [
        SwissResult(a, b, rng.choice((a, b))) for a, b in pair_first_round(entrants)
    ]
    met = {frozenset(r[:2]) for r in ((x.team1, x.team2) for x in results)}
    rounds = 1
    while True:
        records = tally(entrants, results, 3, 3)
        if not any(r.status is SwissStatus.active for r in records):
            break
        pairings = pair_next_round(records)
        rounds += 1
        by_team = {r.team: r for r in records}
        for a, b in pairings:
            assert b is not None
            assert (by_team[a].wins, by_team[a].losses) == (
                by_team[b].wins,
                by_team[b].losses,
            )
            assert frozenset((a, b)) not in met
            met.add(frozenset((a, b)))
        results += [SwissResult(a, b, rng.choice((a, b))) for a, b in pairings]

    assert rounds == 5
    statuses = [r.status for r in tally(entrants, results, 3, 3)]
    assert statuses.count(SwissStatus.advanced) == 8
    assert statuses.count(SwissStatus.eliminated) == 8
