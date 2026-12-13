# AI-generated: this whole file was written by Claude Code (Claude Opus 5.5),
# in TE-4 (PR #1), TE-70 (PR #3), TE-5 (PR #4), TE-9 (PR #6), TE-10 (PR #7),
# TE-7 (PR #10), TE-12 (PR #18). Every commit to it is co-authored by Claude.
# See "AI Assistance" in README.md.

from typing import Annotated

from fastapi import APIRouter, Depends, Header, HTTPException, status
from sqlalchemy import Select, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.db import get_db
from app.models import Tournament, generate_tournament_id
from app.schemas import (
    TournamentCreate,
    TournamentCreated,
    TournamentList,
    TournamentPublic,
    TournamentStatus,
    TournamentUpdate,
    TournamentVisibility,
)
from app.security import generate_admin_token, hash_admin_token, verify_admin_token

# A 48-bit ID collision is astronomically unlikely, but retrying costs nothing.
CREATE_ATTEMPTS = 3
# The home page's list of public tournaments shows this many, newest first.
# Search, filters and paging are TE-78.
PUBLIC_LIST_LIMIT = 50

router = APIRouter(prefix="/api/tournaments", tags=["tournaments"])

AdminToken = Annotated[str | None, Header(alias="X-Admin-Token")]
DbSession = Annotated[Session, Depends(get_db)]


def public_path(tournament_id: str) -> str:
    return f"/t/{tournament_id}"


def admin_path(tournament_id: str, token: str) -> str:
    # The token goes in the fragment, which browsers never send to the server,
    # so it stays out of access logs. The page sends it as X-Admin-Token.
    return f"/t/{tournament_id}/manage#token={token}"


def tournament_status(tournament: Tournament) -> TournamentStatus:
    # Derived rather than stored, so it can't drift from the columns it reads.
    # completed_at is set by reporting the final or the last Swiss result. A
    # Swiss correction that puts a team back in contention clears it again.
    if tournament.completed_at is not None:
        return TournamentStatus.complete
    if tournament.bracket_generated:
        return TournamentStatus.in_progress
    return TournamentStatus.setting_up


def to_public(tournament: Tournament) -> TournamentPublic:
    return TournamentPublic(
        id=tournament.id,
        name=tournament.name,
        game=tournament.game,
        format=tournament.format,
        created_at=tournament.created_at,
        public_path=public_path(tournament.id),
        visibility=tournament.visibility,
        completed_at=tournament.completed_at,
        status=tournament_status(tournament),
        wins_to_advance=tournament.wins_to_advance,
        losses_to_eliminate=tournament.losses_to_eliminate,
    )


def get_tournament_or_404(db: Session, tournament_id: str) -> Tournament:
    tournament = db.get(Tournament, tournament_id)
    if tournament is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Tournament not found.")
    return tournament


def tournament_lock_query(tournament_id: str) -> Select:
    return select(Tournament).where(Tournament.id == tournament_id).with_for_update()


def lock_tournament(db: Session, tournament_id: str) -> Tournament:
    """Load the tournament with a row lock held until the transaction ends.

    Every change to a tournament's teams takes this lock first, so changes to
    one tournament run one at a time and each sees the latest teams and
    ``bracket_generated``. Bracket generation (TE-6) must take it too, before it
    reads the teams, so no team change can land while the bracket is built.
    Score reports (TE-9) and Swiss round generation (TE-7) take it before they
    read any match.

    Postgres: ``SELECT ... FOR UPDATE``. SQLite ignores ``FOR UPDATE``, so this
    is just a read there (fine for tests and local use).
    """
    tournament = db.scalars(
        tournament_lock_query(tournament_id).execution_options(populate_existing=True)
    ).first()
    if tournament is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Tournament not found.")
    return tournament


def require_admin(
    db: Session, tournament_id: str, token: str | None, *, lock: bool = False
) -> Tournament:
    """The tournament, if ``token`` is its organizer token.

    With ``lock=True`` the tournament row is locked first (see lock_tournament).
    """
    if lock:
        tournament = lock_tournament(db, tournament_id)
    else:
        tournament = get_tournament_or_404(db, tournament_id)
    if not verify_admin_token(token, tournament.admin_token_hash):
        raise HTTPException(
            status.HTTP_403_FORBIDDEN,
            "A valid organizer link is required to manage this tournament.",
        )
    return tournament


@router.post("", status_code=status.HTTP_201_CREATED, response_model=TournamentCreated)
def create_tournament(payload: TournamentCreate, db: DbSession) -> TournamentCreated:
    token = generate_admin_token()
    for attempt in range(CREATE_ATTEMPTS):
        tournament = Tournament(
            id=generate_tournament_id(),
            name=payload.name,
            game=payload.game,
            format=payload.format.value,
            visibility=payload.visibility.value,
            admin_token_hash=hash_admin_token(token),
            wins_to_advance=payload.wins_to_advance,
            losses_to_eliminate=payload.losses_to_eliminate,
        )
        db.add(tournament)
        try:
            db.commit()
            break
        except IntegrityError:
            # The only unique constraint is the primary key, so this is an ID
            # collision. Roll back and try again with a fresh ID.
            db.rollback()
            if attempt == CREATE_ATTEMPTS - 1:
                raise
    return TournamentCreated(
        **to_public(tournament).model_dump(),
        admin_token=token,
        admin_path=admin_path(tournament.id, token),
    )


@router.get("", response_model=TournamentList)
def list_public_tournaments(db: DbSession) -> TournamentList:
    """Public tournaments, newest first, for the home page.

    Private tournaments are never listed, but anyone with a private
    tournament's link can still open it.
    """
    tournaments = db.scalars(
        select(Tournament)
        .where(Tournament.visibility == TournamentVisibility.public.value)
        .order_by(Tournament.created_at.desc(), Tournament.id)
        .limit(PUBLIC_LIST_LIMIT)
    ).all()
    return TournamentList(tournaments=[to_public(t) for t in tournaments])


@router.get("/{tournament_id}", response_model=TournamentPublic)
def get_tournament(tournament_id: str, db: DbSession) -> TournamentPublic:
    return to_public(get_tournament_or_404(db, tournament_id))


@router.get("/{tournament_id}/admin", response_model=TournamentPublic)
def get_tournament_admin(
    tournament_id: str, db: DbSession, x_admin_token: AdminToken = None
) -> TournamentPublic:
    """Used by the management page to confirm the organizer link is valid."""
    return to_public(require_admin(db, tournament_id, x_admin_token))


@router.patch("/{tournament_id}", response_model=TournamentPublic)
def update_tournament(
    tournament_id: str,
    payload: TournamentUpdate,
    db: DbSession,
    x_admin_token: AdminToken = None,
) -> TournamentPublic:
    tournament = require_admin(db, tournament_id, x_admin_token)
    # mode="json" turns the visibility enum into its string for the column.
    for field, value in payload.model_dump(mode="json", exclude_unset=True).items():
        setattr(tournament, field, value)
    db.commit()
    return to_public(tournament)
