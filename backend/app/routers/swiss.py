# AI-generated: this whole file was written by Claude Code (Claude Opus 5.5),
# in TE-7 (PR #10), TE-8 (PR #11). Every commit to it is co-authored by
# Claude. See "AI Assistance" in README.md.

"""Swiss stage endpoints (TE-7, TE-8).

The pairing rules are in ``app/swiss.py``. Rounds are stored as ``Match`` rows
(see the ``Match`` docstring). Records, standings (with their Buchholz
tiebreaker) and Advanced/Eliminated are derived from the matches on every
read, never stored, so a reported result or a correction shows up in the very
next view and can't leave them out of date.
"""

from dataclasses import dataclass
from datetime import datetime, timezone

from fastapi import APIRouter, HTTPException, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import Match, Team, Tournament
from app.routers.matches import check_reportable, find_match, record_score
from app.routers.teams import load_teams
from app.routers.tournaments import (
    AdminToken,
    DbSession,
    get_tournament_or_404,
    require_admin,
)
from app.schemas import (
    BracketTeam,
    MatchPublic,
    ScoreReport,
    SwissOpponent,
    SwissPublic,
    SwissRound,
    SwissRoundRequest,
    SwissStanding,
    TournamentFormat,
)
from app.swiss import (
    Pairing,
    SwissGame,
    SwissRecord,
    SwissResult,
    SwissStatus,
    pair_first_round,
    pair_next_round,
    standings,
    tally,
)
from app.teams import bracket_readiness_error

NOT_SWISS = "This isn't a Swiss tournament."
STAGE_COMPLETE = (
    "The Swiss stage is complete: every team has advanced or been eliminated."
)
BYE_MATCH = "A bye has no score to report: it counts as a win."
TIE_NOT_ALLOWED = (
    "Swiss matches can't end in a tie: every match needs a winner for the W-L "
    "records. Enter the score that decided the winner."
)
ROUND_CLOSED = (
    "This result can't be changed: the next round has already been generated."
)

router = APIRouter(prefix="/api/tournaments/{tournament_id}/swiss", tags=["swiss"])


def wrong_round(requested: int, next_round: int) -> str:
    return (
        f"Round {requested} can't be generated: the next round is round "
        f"{next_round}. Reload the page to see the latest results."
    )


def round_not_finished(round_number: int, unreported: int) -> str:
    matches = "match" if unreported == 1 else "matches"
    return (
        f"Round {round_number} still has {unreported} {matches} without a "
        f"result. Report every result before generating round {round_number + 1}."
    )


@dataclass
class SwissState:
    tournament: Tournament
    teams: list[Team]  # In seed order.
    rounds: list[list[Match]]  # Round 1 first; matches by position.
    records: list[SwissRecord[int]]  # In seed order.

    @property
    def started(self) -> bool:
        return bool(self.rounds)

    @property
    def complete(self) -> bool:
        return self.started and not any(
            r.status is SwissStatus.active for r in self.records
        )

    def unreported(self) -> int:
        """Matches of the latest round without a result."""
        return sum(m.winner_id is None for m in self.rounds[-1]) if self.rounds else 0

    def blocked_reason(self) -> str | None:
        """Why the next round can't be generated now, or None if it can."""
        if not self.started:
            return bracket_readiness_error(len(self.teams), swiss=True)
        if self.complete:
            return STAGE_COMPLETE
        unreported = self.unreported()
        if unreported:
            return round_not_finished(len(self.rounds), unreported)
        return None


def require_swiss(tournament: Tournament) -> None:
    if tournament.format != TournamentFormat.swiss.value:
        raise HTTPException(status.HTTP_409_CONFLICT, NOT_SWISS)


def load_state(db: Session, tournament: Tournament) -> SwissState:
    teams = load_teams(db, tournament.id)
    matches = db.scalars(
        select(Match)
        .where(Match.tournament_id == tournament.id)
        .order_by(Match.round, Match.position)
        .execution_options(populate_existing=True)
    ).all()
    rounds: list[list[Match]] = []
    for match in matches:
        if match.round > len(rounds):
            rounds.append([])
        rounds[-1].append(match)
    results = [SwissResult(m.team1_id, m.team2_id, m.winner_id) for m in matches]
    records = tally(
        [team.id for team in teams],
        results,
        tournament.wins_to_advance,
        tournament.losses_to_eliminate,
    )
    return SwissState(tournament, teams, rounds, records)


def sync_completion(state: SwissState) -> None:
    """Complete the tournament once no team is left in contention, and reopen
    it if a correction puts one back (e.g. a 3-2 "advanced" team corrected to
    2-3 with 4 losses to eliminate)."""
    tournament = state.tournament
    if state.complete:
        if tournament.completed_at is None:
            tournament.completed_at = datetime.now(timezone.utc)
    else:
        tournament.completed_at = None


def swiss_response(state: SwissState) -> SwissPublic:
    tournament = state.tournament
    teams = {team.id: BracketTeam.model_validate(team) for team in state.teams}
    rounds = [
        SwissRound(
            round=number,
            matches=[
                MatchPublic(
                    id=m.id,
                    round=m.round,
                    position=m.position,
                    team1=teams.get(m.team1_id),
                    team2=teams.get(m.team2_id),
                    winner_id=m.winner_id,
                    is_bye=m.is_bye,
                    next_match_id=None,
                    next_slot=None,
                    team1_score=m.team1_score,
                    team2_score=m.team2_score,
                )
                for m in matches
            ],
            complete=all(m.winner_id is not None for m in matches),
        )
        for number, matches in enumerate(state.rounds, start=1)
    ]
    complete = state.complete
    return SwissPublic(
        started=state.started,
        wins_to_advance=tournament.wins_to_advance,
        losses_to_eliminate=tournament.losses_to_eliminate,
        rounds=rounds,
        standings=[
            SwissStanding(
                team=teams[r.team],
                wins=r.wins,
                losses=r.losses,
                byes=r.byes,
                status=r.status,
                buchholz=r.buchholz,
                opponents=[opponent(game, teams) for game in r.games],
            )
            for r in standings(state.records)
        ],
        complete=complete,
        next_round=None if complete else len(state.rounds) + 1,
        next_round_blocked_reason=None if complete else state.blocked_reason(),
    )


def opponent(game: SwissGame[int], teams: dict[int, BracketTeam]) -> SwissOpponent:
    return SwissOpponent(
        team=None if game.opponent is None else teams[game.opponent],
        result=None if game.won is None else "win" if game.won else "loss",
    )


def swiss_view(db: Session, tournament: Tournament) -> SwissPublic | None:
    """The Swiss view for the public page; None for other formats."""
    if tournament.format != TournamentFormat.swiss.value:
        return None
    return swiss_response(load_state(db, tournament))


@router.get("", response_model=SwissPublic)
def get_swiss(tournament_id: str, db: DbSession) -> SwissPublic:
    """Public: the rounds so far and every team's record and status."""
    tournament = get_tournament_or_404(db, tournament_id)
    require_swiss(tournament)
    return swiss_response(load_state(db, tournament))


@router.post("/rounds", status_code=status.HTTP_201_CREATED, response_model=SwissPublic)
def generate_round(
    tournament_id: str,
    payload: SwissRoundRequest,
    db: DbSession,
    x_admin_token: AdminToken = None,
) -> SwissPublic:
    """Generate the next Swiss round.

    ``round`` must be the round being generated (the view's ``next_round``),
    so a stale page can't skip a round. Round 1 pairs the seeds top half vs
    bottom half and locks the team list. Later rounds pair teams with the
    same record without rematches (see app/swiss.py), and can only be
    generated once every match of the current round has a result.
    """
    # Lock first, so no team change or score report can land between reading
    # the results and committing the round, and two generations can't both
    # pass the "round is finished" check.
    tournament = require_admin(db, tournament_id, x_admin_token, lock=True)
    require_swiss(tournament)
    state = load_state(db, tournament)
    next_round = len(state.rounds) + 1
    if not state.complete and payload.round != next_round:
        raise HTTPException(
            status.HTTP_409_CONFLICT, wrong_round(payload.round, next_round)
        )
    reason = state.blocked_reason()
    if reason:
        raise HTTPException(status.HTTP_409_CONFLICT, reason)

    pairings: list[Pairing[int]]
    if state.started:
        pairings = pair_next_round(state.records)
    else:
        pairings = pair_first_round([team.id for team in state.teams])
        tournament.bracket_generated = True  # Locks the team list.
    round_number = next_round
    for position, (team1, team2) in enumerate(pairings):
        db.add(
            Match(
                tournament_id=tournament_id,
                round=round_number,
                position=position,
                team1_id=team1,
                team2_id=team2,
                is_bye=team2 is None,
                winner_id=team1 if team2 is None else None,
            )
        )
    db.flush()
    state = load_state(db, tournament)
    # A round of only a bye (one team left) can finish the stage by itself.
    sync_completion(state)
    db.commit()
    return swiss_response(state)


@router.put("/matches/{match_id}/score", response_model=SwissPublic)
def report_swiss_score(
    tournament_id: str,
    match_id: int,
    payload: ScoreReport,
    db: DbSession,
    x_admin_token: AdminToken = None,
) -> SwissPublic:
    """Report a Swiss match's score, or correct it.

    The higher score wins; ties are refused. A result can be corrected only
    until the next round is generated, since that round's pairings were
    based on it. Reporting the last result completes the tournament.
    Returns the updated Swiss view.
    """
    # Same lock as everything else that changes the tournament's matches.
    tournament = require_admin(db, tournament_id, x_admin_token, lock=True)
    require_swiss(tournament)
    match = find_match(db, tournament_id, match_id)
    check_reportable(match, payload, bye=BYE_MATCH, tie=TIE_NOT_ALLOWED)
    latest_round = db.scalar(
        select(Match.round)
        .where(Match.tournament_id == tournament_id)
        .order_by(Match.round.desc())
        .limit(1)
    )
    if match.round != latest_round:
        raise HTTPException(status.HTTP_409_CONFLICT, ROUND_CLOSED)

    record_score(match, payload)
    db.flush()
    state = load_state(db, tournament)
    sync_completion(state)
    db.commit()
    return swiss_response(state)
