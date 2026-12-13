# AI-generated: this whole file was written by Claude Code (Claude Opus 5.5),
# in TE-8 (PR #11). Every commit to it is co-authored by Claude. See "AI
# Assistance" in README.md.

"""Swiss standings and the Buchholz tiebreaker (TE-8: TE-34, TE-35).

Pure-function tests of app/swiss.py; no database. ``test_swiss_api.py``
covers the standings in the API.
"""

from app.swiss import (
    SwissGame,
    SwissRecord,
    SwissResult,
    SwissStatus,
    buchholz,
    standings,
    tally,
)


def records_by_team(entrants, results, wins=3, losses=3):
    return {r.team: r for r in tally(entrants, results, wins, losses)}


def order(entrants, results, wins=3, losses=3):
    return [r.team for r in standings(tally(entrants, results, wins, losses))]


# Six teams, seeded A-F, two rounds:
#   Round 1: A beat B, C beat D, E beat F.
#   Round 2: A beat E, D beat B, F beat C.
# A is 2-0, B 0-2, and C, D, E and F are all 1-1.
SIX = list("ABCDEF")
TWO_ROUNDS = [
    SwissResult("A", "B", "A"),
    SwissResult("C", "D", "C"),
    SwissResult("E", "F", "E"),
    SwissResult("A", "E", "A"),
    SwissResult("D", "B", "D"),
    SwissResult("F", "C", "F"),
]


# --- Buchholz ---------------------------------------------------------------


def test_buchholz_is_the_sum_of_the_opponents_wins():
    records = records_by_team(SIX, TWO_ROUNDS)

    assert {team: r.buchholz for team, r in records.items()} == {
        "A": 0 + 1,  # B (0-2), E (1-1)
        "B": 2 + 1,  # A (2-0), D (1-1)
        "C": 1 + 1,  # D, F
        "D": 1 + 0,  # C, B
        "E": 1 + 2,  # F, A
        "F": 1 + 1,  # E, C
    }


def test_buchholz_uses_the_opponents_current_wins():
    """A beat B in round 1, when B had no wins. B's later wins still count
    towards A's Buchholz."""
    results = [SwissResult("A", "B", "A")]
    assert records_by_team(list("ABCD"), results)["A"].buchholz == 0

    results += [SwissResult("B", "C", "B"), SwissResult("B", "D", "B")]
    assert records_by_team(list("ABCD"), results)["A"].buchholz == 2


def test_a_bye_adds_nothing_to_its_team_but_counts_as_a_win_for_its_opponents():
    # Round 1: A beat B, C had the bye. Round 2: C beat A.
    results = [
        SwissResult("A", "B", "A"),
        SwissResult("C", None, "C"),
        SwissResult("C", "A", "C"),
    ]
    records = records_by_team(list("ABC"), results)

    assert records["C"].buchholz == 1  # only A (1-1); the bye adds nothing
    assert records["A"].buchholz == 0 + 2  # B (0-1) and C (2-0, one a bye)
    assert records["B"].buchholz == 1


def test_an_unreported_match_adds_nothing_until_its_result_is_in():
    results = [SwissResult("A", "B", "A"), SwissResult("C", "D", "C")]
    pending = [*results, SwissResult("A", "C", None)]

    records = records_by_team(list("ABCD"), pending)

    assert (records["A"].buchholz, records["C"].buchholz) == (0, 0)
    reported = records_by_team(list("ABCD"), [*results, SwissResult("A", "C", "C")])
    assert (reported["A"].buchholz, reported["C"].buchholz) == (0 + 2, 0 + 1)


def test_no_matches_no_buchholz():
    assert all(r.buchholz == 0 for r in tally(SIX, [], 3, 3))


def test_buchholz_helper_reads_the_given_records():
    records = {
        "A": SwissRecord("A", 0, wins=1, games=[SwissGame("B", True)]),
        "B": SwissRecord("B", 1, wins=3, losses=1, games=[SwissGame("A", False)]),
    }
    assert buchholz(records["A"], records) == 3
    assert buchholz(records["B"], records) == 1


# --- Games (opponents played) -----------------------------------------------


def test_games_list_each_opponent_and_result_in_round_order():
    results = [
        SwissResult("A", "B", "A"),
        SwissResult("C", None, "C"),
        SwissResult("C", "A", "C"),
        SwissResult("B", None, "B"),
        SwissResult("A", "B", None),  # current round, not reported yet
    ]
    records = records_by_team(list("ABC"), results)

    assert records["A"].games == [
        SwissGame("B", True),
        SwissGame("C", False),
        SwissGame("B", None),
    ]
    assert records["B"].games == [
        SwissGame("A", False),
        SwissGame(None, True),
        SwissGame("A", None),
    ]
    assert records["C"].games == [SwissGame(None, True), SwissGame("A", True)]


# --- Standings order ---------------------------------------------------------


def test_same_record_is_ordered_by_buchholz_then_seed():
    """The 1-1 teams: E has Buchholz 3, C and F 2, D 1. E (seed 5) goes above
    C (seed 2); C and F tie on Buchholz, so the higher seed, C, goes first."""
    assert order(SIX, TWO_ROUNDS) == ["A", "E", "C", "F", "D", "B"]


def test_buchholz_never_outranks_a_better_record():
    """B has the highest Buchholz (3) but the worst record, so it stays last."""
    records = records_by_team(SIX, TWO_ROUNDS)
    assert records["B"].buchholz == max(r.buchholz for r in records.values())
    assert order(SIX, TWO_ROUNDS)[-1] == "B"


def test_full_tie_falls_back_to_the_initial_seed():
    # A beat C, B beat D: A and B are 1-0 with Buchholz 0, C and D 0-1 with 1.
    results = [SwissResult("A", "C", "A"), SwissResult("B", "D", "B")]
    assert order(list("ABCD"), results) == ["A", "B", "C", "D"]
    assert order(list("BADC"), results) == ["B", "A", "D", "C"]


def test_status_groups_still_come_first():
    """With 1 win to advance and 1 loss to eliminate, every round 1 winner is
    Advanced and every loser Eliminated; Buchholz only orders within those."""
    results = [
        SwissResult("A", "B", "A"),
        SwissResult("C", "D", "C"),
    ]
    records = records_by_team(list("ABCD"), results, wins=1, losses=1)
    assert records["A"].status is SwissStatus.advanced
    assert records["D"].status is SwissStatus.eliminated

    assert order(list("ABCD"), results, wins=1, losses=1) == ["A", "C", "B", "D"]


def test_standings_order_within_a_group_changes_as_results_come_in():
    """C and D are both 1-1 before round 3 is reported. Whoever's round 1
    opponent wins in round 3 moves ahead."""
    base = [
        SwissResult("A", "C", "C"),  # C beat A
        SwissResult("B", "D", "D"),  # D beat B
        SwissResult("C", "E", "E"),  # E beat C
        SwissResult("D", "F", "F"),  # F beat D
    ]
    entrants = list("ABCDEF")
    assert order(entrants, base).index("C") < order(entrants, base).index("D")

    b_wins = [*base, SwissResult("B", "A", "B")]  # D's opponent B gains a win

    assert order(entrants, b_wins).index("D") < order(entrants, b_wins).index("C")
