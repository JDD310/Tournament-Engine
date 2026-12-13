# AI-generated: this whole file was written by Claude Code (Claude Opus 5.5),
# in TE-4 (PR #1), TE-5 (PR #4), TE-6 (PR #5), TE-9 (PR #6), TE-10 (PR #7),
# TE-7 (PR #10), TE-8 (PR #11), TE-12 (PR #18). Every commit to it is
# co-authored by Claude. See "AI Assistance" in README.md.

from datetime import datetime
from enum import Enum
from typing import Literal

from pydantic import (
    BaseModel,
    ConfigDict,
    Field,
    StrictInt,
    ValidationInfo,
    field_validator,
    model_validator,
)

from app.models import TEAM_NAME_MAX_LENGTH
from app.swiss import SwissStatus
from app.teams import MAX_TEAMS, too_many_teams_message

NAME_MAX_LENGTH = 100
GAME_MAX_LENGTH = 100
# Well inside a Postgres INTEGER, and far beyond any real game's score.
MAX_SCORE = 999_999

# Swiss win/loss thresholds (TE-7). The default is the usual 3 and 3. The cap
# keeps a stage to at most 2 * 10 - 1 = 19 rounds.
DEFAULT_SWISS_THRESHOLD = 3
MIN_SWISS_THRESHOLD = 1
MAX_SWISS_THRESHOLD = 10
SWISS_THRESHOLD_LABELS = {
    "wins_to_advance": "Wins to advance",
    "losses_to_eliminate": "Losses to eliminate",
}


class TournamentFormat(str, Enum):
    single_elimination = "single_elimination"
    swiss = "swiss"


class TournamentVisibility(str, Enum):
    """Who can find a tournament (TE-12). Anyone with the link can open either."""

    # Listed on the home page.
    public = "public"
    # Not listed; only people with the link (or QR code) can find it.
    private = "private"


DEFAULT_VISIBILITY = TournamentVisibility.private


class TournamentStatus(str, Enum):
    """Where a tournament is. Derived from other columns, never stored."""

    # No bracket yet: the organizer is still adding and seeding teams.
    setting_up = "setting_up"
    # The bracket is generated and the final hasn't been reported.
    in_progress = "in_progress"
    # The final has been reported.
    complete = "complete"


def _required_text(value: object, label: str, max_length: int) -> str:
    if value is None:
        raise ValueError(f"{label} is required.")
    if not isinstance(value, str):
        raise ValueError(f"{label} must be text.")
    value = value.strip()
    if not value:
        raise ValueError(f"{label} is required.")
    if len(value) > max_length:
        raise ValueError(f"{label} must be {max_length} characters or fewer.")
    return value


class TournamentCreate(BaseModel):
    name: str = Field(description="Tournament name")
    game: str = Field(description="Game being played")
    format: TournamentFormat
    visibility: TournamentVisibility = Field(
        default=DEFAULT_VISIBILITY,
        description="public: listed on the home page. private (default): only "
        "people with the link can find it.",
    )
    # Swiss only; leave out (or null) for other formats. Default 3 for Swiss.
    wins_to_advance: int | None = Field(
        default=None,
        description="Swiss only: wins a team needs to advance (1-10, default 3)",
    )
    losses_to_eliminate: int | None = Field(
        default=None,
        description="Swiss only: losses that eliminate a team (1-10, default 3)",
    )

    @field_validator("name", mode="before")
    @classmethod
    def validate_name(cls, value: object) -> str:
        return _required_text(value, "Tournament name", NAME_MAX_LENGTH)

    @field_validator("game", mode="before")
    @classmethod
    def validate_game(cls, value: object) -> str:
        return _required_text(value, "Game", GAME_MAX_LENGTH)

    @field_validator("wins_to_advance", "losses_to_eliminate", mode="before")
    @classmethod
    def validate_threshold(cls, value: object, info: ValidationInfo) -> int | None:
        label = SWISS_THRESHOLD_LABELS[info.field_name]
        if "format" not in info.data:
            return None  # The format is invalid and already has its own error.
        if value is None:
            return None  # Filled in by swiss_defaults for Swiss.
        if info.data["format"] is not TournamentFormat.swiss:
            raise ValueError(f"{label} only applies to Swiss tournaments.")
        # bool is an int subclass in Python, and JSON true/false aren't counts.
        if isinstance(value, bool) or not isinstance(value, int):
            raise ValueError(f"{label} must be a whole number.")
        if not MIN_SWISS_THRESHOLD <= value <= MAX_SWISS_THRESHOLD:
            raise ValueError(
                f"{label} must be between {MIN_SWISS_THRESHOLD} and "
                f"{MAX_SWISS_THRESHOLD}."
            )
        return value

    @model_validator(mode="after")
    def swiss_defaults(self) -> "TournamentCreate":
        if self.format is TournamentFormat.swiss:
            if self.wins_to_advance is None:
                self.wins_to_advance = DEFAULT_SWISS_THRESHOLD
            if self.losses_to_eliminate is None:
                self.losses_to_eliminate = DEFAULT_SWISS_THRESHOLD
        return self


class TournamentUpdate(BaseModel):
    name: str | None = None
    game: str | None = None
    visibility: TournamentVisibility | None = None

    @field_validator("visibility", mode="before")
    @classmethod
    def visibility_not_null(cls, value: object) -> object:
        # Leaving the field out keeps the current visibility; null isn't one.
        if value is None:
            raise ValueError("Visibility must be public or private.")
        return value

    @field_validator("name", mode="before")
    @classmethod
    def validate_name(cls, value: object) -> str:
        return _required_text(value, "Tournament name", NAME_MAX_LENGTH)

    @field_validator("game", mode="before")
    @classmethod
    def validate_game(cls, value: object) -> str:
        return _required_text(value, "Game", GAME_MAX_LENGTH)


class TournamentPublic(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    name: str
    game: str
    format: TournamentFormat
    created_at: datetime
    public_path: str
    visibility: TournamentVisibility
    # Set when the tournament is Complete: the final is reported, or every
    # Swiss team has advanced or been eliminated.
    completed_at: datetime | None = None
    status: TournamentStatus
    # Swiss only; None for other formats.
    wins_to_advance: int | None = None
    losses_to_eliminate: int | None = None


class TournamentCreated(TournamentPublic):
    admin_token: str
    admin_path: str


class TournamentList(BaseModel):
    """The public tournaments on the home page, newest first."""

    tournaments: list[TournamentPublic]


class TeamName(BaseModel):
    """Body for adding or renaming a team."""

    name: str = Field(description="Team name")

    @model_validator(mode="before")
    @classmethod
    def missing_name_is_none(cls, data: object) -> object:
        # Lets the field validator report a missing name as "Team name is
        # required." (the generic handler would call it "Tournament name").
        if isinstance(data, dict) and "name" not in data:
            return {**data, "name": None}
        return data

    @field_validator("name", mode="before")
    @classmethod
    def validate_name(cls, value: object) -> str:
        return _required_text(value, "Team name", TEAM_NAME_MAX_LENGTH)


class TeamSeeding(BaseModel):
    team_ids: list[StrictInt] = Field(
        description="IDs of the seeded teams, top seed first. Teams that are "
        "left out become unseeded.",
        json_schema_extra={"maxItems": MAX_TEAMS},
    )

    @field_validator("team_ids", mode="before")
    @classmethod
    def not_too_long(cls, value: object) -> object:
        # Checked before the items are validated, with the same message as the
        # team cap, rather than Field(max_length=...)'s generic one.
        if isinstance(value, list) and len(value) > MAX_TEAMS:
            raise ValueError(too_many_teams_message())
        return value

    @field_validator("team_ids")
    @classmethod
    def no_duplicates(cls, value: list[int]) -> list[int]:
        if len(set(value)) != len(value):
            raise ValueError("Each team can only be seeded once.")
        return value


class TeamPublic(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    name: str
    seed: int | None


class TeamList(BaseModel):
    # True once the bracket is generated; the teams can't be changed after that.
    locked: bool
    # Seeded teams by seed, then unseeded teams in the order they were added.
    teams: list[TeamPublic]


class BracketTeam(BaseModel):
    """A team as shown in the bracket. ``seed`` is None for unseeded teams."""

    model_config = ConfigDict(from_attributes=True)

    id: int
    name: str
    seed: int | None


class MatchPublic(BaseModel):
    id: int
    round: int
    position: int
    # None while the team is still to be decided, and for team2 of a bye.
    team1: BracketTeam | None
    team2: BracketTeam | None
    winner_id: int | None
    is_bye: bool
    # The match the winner moves on to, and as team1 (1) or team2 (2). None for
    # the final.
    next_match_id: int | None
    next_slot: int | None
    # The reported score; both None until the match is reported (and for byes).
    team1_score: int | None = None
    team2_score: int | None = None


class RoundPublic(BaseModel):
    round: int
    name: str
    matches: list[MatchPublic]


class BracketPublic(BaseModel):
    generated: bool
    # Round 1 first; matches top to bottom. Empty until generated.
    rounds: list[RoundPublic]
    # The final's winner, once the final is reported (the tournament is then
    # Complete). None until then.
    champion: BracketTeam | None = None


class SwissOpponent(BaseModel):
    """One of a team's Swiss matches, from that team's side."""

    # None for a bye.
    team: BracketTeam | None
    # "win" or "loss" for this team; None until the result is reported. A
    # bye is a win.
    result: Literal["win", "loss"] | None


class SwissStanding(BaseModel):
    team: BracketTeam
    wins: int
    losses: int
    # Byes received; each one is already counted in ``wins``.
    byes: int
    status: SwissStatus
    # Tiebreaker for teams with the same record: the sum of the wins of every
    # opponent with a reported result against this team (byes add nothing).
    buchholz: int
    # Every match so far, round 1 first, including byes and the current
    # round's match before its result is in.
    opponents: list[SwissOpponent]


class SwissRound(BaseModel):
    round: int
    # Best record first; a bye (team2 None, already won) comes last.
    matches: list[MatchPublic]
    # Every match has a result.
    complete: bool


class SwissPublic(BaseModel):
    """A Swiss stage: its rounds so far and every team's record."""

    # Round 1 has been generated (the team list is then locked).
    started: bool
    wins_to_advance: int
    losses_to_eliminate: int
    # Round 1 first. Empty until the stage starts.
    rounds: list[SwissRound]
    # Advanced teams, then teams still playing, then eliminated teams; within
    # each, more wins first, then fewer losses, then higher Buchholz, then seed.
    standings: list[SwissStanding]
    # Every team has advanced or been eliminated.
    complete: bool
    # The round "generate next round" would create; None once complete.
    next_round: int | None
    # Why that round can't be generated yet, or None if it can.
    next_round_blocked_reason: str | None


class SwissRoundRequest(BaseModel):
    """Body for generating a Swiss round."""

    # The round the organizer's page offered to generate (``next_round``). A
    # page left open while another tab moved the stage on would otherwise
    # generate a later round than its button says.
    round: StrictInt = Field(description="The round to generate", ge=1)


class TournamentView(BaseModel):
    """Everything the public tournament page shows, read in one go."""

    tournament: TournamentPublic
    teams: TeamList
    # Single elimination. For a Swiss tournament it is never generated.
    bracket: BracketPublic
    # Swiss tournaments only; None for other formats.
    swiss: SwissPublic | None = None


def _score(value: object, label: str) -> int:
    # bool is an int subclass in Python, and JSON true/false aren't scores.
    if isinstance(value, bool) or not isinstance(value, int):
        raise ValueError(f"{label} must be a whole number.")
    if value < 0:
        raise ValueError(f"{label} can't be negative.")
    if value > MAX_SCORE:
        raise ValueError(f"{label} must be {MAX_SCORE:,} or less.")
    return value


class ScoreReport(BaseModel):
    """Body for reporting (or correcting) a match's score.

    The team with the higher score wins. Ties are refused by the endpoints
    with a message for the format, not here.
    """

    team1_score: int = Field(description="Score of team1", ge=0, le=MAX_SCORE)
    team2_score: int = Field(description="Score of team2", ge=0, le=MAX_SCORE)

    @field_validator("team1_score", mode="before")
    @classmethod
    def validate_team1_score(cls, value: object) -> int:
        return _score(value, "Team 1 score")

    @field_validator("team2_score", mode="before")
    @classmethod
    def validate_team2_score(cls, value: object) -> int:
        return _score(value, "Team 2 score")
