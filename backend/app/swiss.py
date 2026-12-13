# AI-generated: this whole file was written by Claude Code (Claude Opus 5.5),
# in TE-7 (PR #10), TE-8 (PR #11). Every commit to it is co-authored by
# Claude. See "AI Assistance" in README.md.

"""Swiss stage records, standings and pairings (TE-7, TE-8).

Pure functions with no database access, so the pairing and tiebreak rules can
be unit tested directly. ``routers/swiss.py`` loads the matches, calls these
and saves each new round as ``Match`` rows.

Standings (TE-8): Advanced teams first, then teams still playing, then
eliminated teams. Within each, more wins, then fewer losses, then the higher
Buchholz score, then the higher initial seed. Buchholz is the sum of the
current wins of every opponent a team has a reported result against. A bye
has no opponent, so it adds nothing to the team that gets it, but it is one
of the wins of that team, so it does count towards its opponents' Buchholz.
An unreported match adds nothing until its result is in.

Pairing rules:

* Every team plays once per round until it reaches ``wins_to_advance`` wins
  (Advanced) or ``losses_to_eliminate`` losses (Eliminated). From then on it
  is no longer paired. The stage is over when no team is left to pair.
* With an odd number of teams to pair, one team gets a bye, which counts as a
  win. A bye is a match with no second team. A team left alone (everyone
  else has advanced or been eliminated) gets a bye each round until it
  reaches the win threshold, so it always finishes Advanced. This was
  decided by the product owner.
* Pairing doesn't use Buchholz. The "standings" the rules below refer to are
  the pairing order: record, then seed.
* Round 1 comes from the seeds: with the teams in seed order, the top half
  plays the bottom half in order (1v5, 2v6, 3v7, 4v8 for 8 teams). With an
  odd count the lowest seed gets the bye.
* Later rounds pair teams with the same W-L record. Every team still in the
  stage has played every round, so teams with the same number of wins have
  the same record. Within a record group the top half plays the bottom half
  in seed order, as in round 1.
* When that "clean" pairing isn't possible (a group has an odd number of
  teams, or the only opponents left in the group are rematches), the closest
  valid pairing is used. Pairings are compared on, in order:

  1. rematches, including a second bye for the same team. Zero whenever any
     pairing without a rematch exists. Only when none does (a handful of
     teams left who have all played each other) is a rematch used, and then
     as few as possible.
  2. record mismatch: the sum over the matches of the square of the
     difference in wins. Squaring prefers moving two teams one group each
     to moving one team two groups. For this, the bye counts as an opponent
     one win below the lowest record, so it goes to the bottom group.
  3. how far teams that leave their group move: a match between groups costs
     the distance between the two teams in the standings, so the lowest team
     of a group plays the highest of the group below. The bye costs the
     distance from the bottom of the standings, so it goes to the lowest team
     that can take it.
  4. within a group, how far each match is from top half vs bottom half. A
     match between a top-half and a bottom-half team costs how far the
     bottom-half team is from the top-half team's standard opponent; a match
     inside one half costs more than any of those. So in a group of 4 where
     the 1st and 3rd have already met, the pairing is 1v4, 2v3 rather than
     1v2, 3v4.

  The best pairing is found as a minimum-cost perfect matching (Edmonds'
  blossom algorithm, from networkx) over every possible match, so it is the
  true optimum on these criteria, not a greedy approximation.

  Which teams float out of a group is only known after that matching, and
  the halves in rule 4 are meant to be those of the teams left in the group.
  So a second pass re-pairs, within each group, the teams the first pass
  paired with each other, with the halves measured over just those teams. For
  10 teams after round 1 (5 at 1-0, 5 at 0-1) the 5th seed floats down to
  play the 6th, and the remaining 0-1 teams pair 7v9, 8v10. The second pass
  only reorders teams already paired inside their group, so it never adds a
  rematch or a float.
"""

from collections.abc import Hashable, Mapping, Sequence
from dataclasses import dataclass, field
from enum import Enum
from typing import Generic, TypeVar

import networkx as nx

T = TypeVar("T", bound=Hashable)

# A pairing: (team1, team2). team2 is None for a bye. team1 is the team placed
# higher in the standings.
Pairing = tuple[T, T | None]


class SwissStatus(str, Enum):
    active = "active"
    advanced = "advanced"
    eliminated = "eliminated"


@dataclass(frozen=True)
class SwissResult(Generic[T]):
    """One match of the stage, as far as records are concerned."""

    team1: T
    team2: T | None  # None: team1 had a bye.
    winner: T | None  # None until the result is reported.


@dataclass(frozen=True)
class SwissGame(Generic[T]):
    """One of a team's matches, from that team's side."""

    opponent: T | None  # None: a bye.
    won: bool | None  # None until the result is reported. A bye is a win.


@dataclass
class SwissRecord(Generic[T]):
    team: T
    seed_rank: int  # 0-based place in the seed order: 0 is the top seed.
    wins: int = 0
    losses: int = 0
    byes: int = 0
    # Everyone this team has been paired against, reported or not.
    opponents: set[T] = field(default_factory=set)
    status: SwissStatus = SwissStatus.active
    # Sum of the wins of the opponents it has a reported result against.
    buchholz: int = 0
    # Its matches in the order given to tally() (round order), byes included.
    games: list[SwissGame[T]] = field(default_factory=list)


def tally(
    entrants: Sequence[T],
    results: Sequence[SwissResult[T]],
    wins_to_advance: int,
    losses_to_eliminate: int,
) -> list[SwissRecord[T]]:
    """Every entrant's record and Buchholz score, in seed order.

    ``entrants`` must be in seed order and unique; ``results`` in round order.
    A bye counts as a win. Unreported matches count as played for rematch
    purposes but add no win, loss or Buchholz.
    """
    records = {
        team: SwissRecord(team=team, seed_rank=rank)
        for rank, team in enumerate(entrants)
    }
    for result in results:
        first = records[result.team1]
        if result.team2 is None:
            first.byes += 1
            first.wins += 1
            first.games.append(SwissGame(None, True))
            continue
        second = records[result.team2]
        first.opponents.add(second.team)
        second.opponents.add(first.team)
        if result.winner is None:
            first.games.append(SwissGame(second.team, None))
            second.games.append(SwissGame(first.team, None))
            continue
        first_won = result.winner == first.team
        first.games.append(SwissGame(second.team, first_won))
        second.games.append(SwissGame(first.team, not first_won))
        winner, loser = (first, second) if first_won else (second, first)
        winner.wins += 1
        loser.losses += 1
    for record in records.values():
        record.buchholz = buchholz(record, records)
        if record.wins >= wins_to_advance:
            record.status = SwissStatus.advanced
        elif record.losses >= losses_to_eliminate:
            record.status = SwissStatus.eliminated
    return list(records.values())


def buchholz(record: SwissRecord[T], records: Mapping[T, SwissRecord[T]]) -> int:
    """The sum of the current wins of every opponent ``record`` has a reported
    result against. Byes and unreported matches add nothing."""
    return sum(
        records[game.opponent].wins
        for game in record.games
        if game.opponent is not None and game.won is not None
    )


_STATUS_ORDER = {
    SwissStatus.advanced: 0,
    SwissStatus.active: 1,
    SwissStatus.eliminated: 2,
}


def standings(records: Sequence[SwissRecord[T]]) -> list[SwissRecord[T]]:
    """Advanced teams first, then teams still playing, then eliminated teams;
    within each, more wins first, then fewer losses. Teams with the same
    record are ordered by Buchholz (higher first), then by seed.
    """
    return sorted(
        records,
        key=lambda r: (
            _STATUS_ORDER[r.status],
            -r.wins,
            r.losses,
            -r.buchholz,
            r.seed_rank,
        ),
    )


def pair_first_round(entrants: Sequence[T]) -> list[Pairing[T]]:
    """Round 1 from the seeds: top half vs bottom half, bye to the lowest seed.

    ``entrants`` must be in seed order (index 0 is seed 1) and unique.
    """
    if len(entrants) < 2:
        raise ValueError("A Swiss stage needs at least 2 teams.")
    teams = list(entrants)
    bye = teams.pop() if len(teams) % 2 else None
    half = len(teams) // 2
    pairings: list[Pairing[T]] = [(teams[i], teams[i + half]) for i in range(half)]
    if bye is not None:
        pairings.append((bye, None))
    return pairings


_BYE = object()  # The bye's node in the matching graph.


def pair_next_round(records: Sequence[SwissRecord[T]]) -> list[Pairing[T]]:
    """The next round's pairings for the teams still in the stage.

    See the module docstring for the rules. Matches are listed best record
    first; a bye comes last.
    """
    by_team = {r.team: r for r in records}
    regroup: dict[int, list[SwissRecord[T]]] = {}
    pairings: list[Pairing[T]] = []
    for a, b in _min_cost_pairings(records):
        if b is not None and by_team[a].wins == by_team[b].wins:
            regroup.setdefault(by_team[a].wins, []).extend((by_team[a], by_team[b]))
        else:
            pairings.append((a, b))  # Floats and the bye stay as chosen.
    # Second pass: top half vs bottom half over the teams left in each group.
    for group in regroup.values():
        pairings += _min_cost_pairings(group)

    rank = {r.team: i for i, r in enumerate(_standings_order(records))}
    return sorted(pairings, key=lambda p: (p[1] is None, rank[p[0]]))


def _standings_order(records: Sequence[SwissRecord[T]]) -> list[SwissRecord[T]]:
    """The teams still playing, in the order the pairing rules refer to."""
    return sorted(
        (r for r in records if r.status is SwissStatus.active),
        key=lambda r: (-r.wins, r.losses, r.seed_rank),
    )


def _min_cost_pairings(records: Sequence[SwissRecord[T]]) -> list[Pairing[T]]:
    """One minimum-cost perfect matching of the active teams in ``records``
    (the four criteria of the module docstring), team1 the higher placed."""
    # Standings order of the active teams: the order the rules refer to.
    active = _standings_order(records)
    if not active:
        raise ValueError("No teams are left to pair.")

    rank = {r.team: i for i, r in enumerate(active)}
    groups: dict[int, list[SwissRecord[T]]] = {}
    for record in active:
        groups.setdefault(record.wins, []).append(record)
    # Place within the record group, and the group's size.
    place = {r.team: (i, len(g)) for g in groups.values() for i, r in enumerate(g)}

    count = len(active)
    has_bye = count % 2 == 1
    bye_wins = min(r.wins for r in active) - 1

    def cost(a: SwissRecord[T], b: SwissRecord[T] | None) -> tuple[int, ...]:
        """The four criteria, most important first, for pairing a with b
        (None: the bye)."""
        if b is None:
            return (
                1 if a.byes else 0,
                (a.wins - bye_wins) ** 2,
                count - 1 - rank[a.team],  # 0 for the lowest team
                0,
            )
        if a.wins != b.wins:
            return (
                1 if b.team in a.opponents else 0,
                (a.wins - b.wins) ** 2,
                abs(rank[a.team] - rank[b.team]),
                0,
            )
        (i, size), (j, _) = sorted((place[a.team], place[b.team]))
        half = size // 2
        if i < half <= j:  # top half vs bottom half
            order = abs((j - half) - i)
        else:
            order = size + (j - i)
        return (1 if b.team in a.opponents else 0, 0, 0, order)

    candidates: list[tuple[object, object, tuple[int, ...]]] = []
    for i, a in enumerate(active):
        for b in active[i + 1 :]:
            candidates.append((a.team, b.team, cost(a, b)))
        if has_bye:
            candidates.append((a.team, _BYE, cost(a, None)))

    # Fold the criteria into one integer per match so that each one outweighs
    # everything below it summed over a whole round. Python ints don't
    # overflow, and networkx uses exact arithmetic for integer weights.
    matches_per_round = (count + 1) // 2
    levels = len(candidates[0][2])
    scales = [1] * levels
    for level in range(levels - 2, -1, -1):
        below = max(c[level + 1] for _, _, c in candidates)
        scales[level] = scales[level + 1] * (matches_per_round * below + 1)
    total = {
        (a, b): sum(value * scale for value, scale in zip(c, scales))
        for a, b, c in candidates
    }

    # Maximize (ceiling - cost) over perfect matchings = minimize total cost.
    # Every pair is a candidate, so a perfect matching always exists.
    ceiling = max(total.values()) + 1
    graph = nx.Graph()
    for (a, b), value in total.items():
        graph.add_edge(a, b, weight=ceiling - value)
    matching = nx.max_weight_matching(graph, maxcardinality=True)

    pairings: list[Pairing[T]] = []
    bye_team = None
    for a, b in matching:
        if a is _BYE or b is _BYE:
            bye_team = b if a is _BYE else a
            continue
        first, second = sorted((a, b), key=rank.__getitem__)
        pairings.append((first, second))
    pairings.sort(key=lambda p: rank[p[0]])
    if bye_team is not None:
        pairings.append((bye_team, None))
    return pairings
