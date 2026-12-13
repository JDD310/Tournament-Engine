# AI-generated: this whole file was written by Claude Code (Claude Opus 5.5),
# in TE-5 (PR #4), TE-7 (PR #10). Every commit to it is co-authored by Claude.
# See "AI Assistance" in README.md.

"""Team rules shared by the API and, later, bracket generation (TE-6)."""

from collections.abc import Sequence

from app.models import Team

# A bracket needs at least this many teams.
MIN_BRACKET_TEAMS = 2

# Upper limit on teams per tournament: a full 8-round single-elimination
# bracket. Far above any expected event, and it keeps each request's work
# (load and sort every team) and the seeding body small.
MAX_TEAMS = 256


def too_many_teams_message() -> str:
    return f"A tournament can have at most {MAX_TEAMS} teams."


def team_name_key(name: str) -> str:
    """The form of a team name used for the uniqueness check.

    Names are compared ignoring case, surrounding whitespace and repeated inner
    whitespace, so "Team  Liquid " and "team liquid" count as the same name.
    """
    return " ".join(name.split()).casefold()


def seed_order(teams: Sequence[Team]) -> list[Team]:
    """Seeded teams by seed (1 first), then unseeded teams in the order added."""
    return sorted(teams, key=lambda t: (t.seed is None, t.seed or 0, t.id))


def renumber_seeds(ordered: Sequence[Team]) -> None:
    """Number the seeded teams in ``ordered`` 1..n, closing any gaps."""
    seed = 1
    for team in ordered:
        if team.seed is not None:
            team.seed = seed
            seed += 1


def bracket_readiness_error(team_count: int, *, swiss: bool = False) -> str | None:
    """Why a bracket (or, with ``swiss``, a Swiss stage) can't start yet, or
    None if it can.

    Bracket generation (TE-6) and Swiss round 1 (TE-7) call this and refuse if
    it returns a message, then set ``Tournament.bracket_generated`` to lock the
    teams.
    """
    if team_count < MIN_BRACKET_TEAMS:
        what = "the Swiss stage can start" if swiss else "a bracket can be generated"
        return f"A tournament needs at least {MIN_BRACKET_TEAMS} teams before {what}."
    return None
