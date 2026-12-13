# AI-generated: this whole file was written by Claude Code (Claude Opus 5.5),
# in TE-4 (PR #1), TE-69 (PR #2), TE-5 (PR #4), TE-6 (PR #5), TE-9 (PR #6),
# TE-10 (PR #7), TE-14 (PR #8), TE-7 (PR #10), TE-16 (PR #13), TE-12 (PR #18),
# TE-11 (PR #17). Every commit to it is co-authored by Claude. See "AI
# Assistance" in README.md.

import logging
from pathlib import Path

from fastapi import Depends, FastAPI, Request, status
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from sqlalchemy import text
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session
from starlette.types import ASGIApp, Message, Receive, Scope, Send

from app.config import get_settings
from app.db import get_db
from app.migrate import head_revision
from app.routers import bracket, live, matches, public, swiss, teams, tournaments
from app.spa import install_spa

logger = logging.getLogger(__name__)

FIELD_LABELS = {
    "name": "Tournament name",
    "game": "Game",
    "format": "Format",
    "team_ids": "Team order",
    "team1_score": "Team 1 score",
    "team2_score": "Team 2 score",
    "wins_to_advance": "Wins to advance",
    "losses_to_eliminate": "Losses to eliminate",
    "round": "Round",
    "visibility": "Visibility",
}


# The schema is managed by Alembic. Run `python -m app.migrate` (or
# `alembic upgrade head`) before starting the app; it does not create tables.
app = FastAPI(title="Tournament Engine")


class ReferrerPolicyMiddleware:
    """Send ``Referrer-Policy: same-origin`` on every response.

    index.html already has the matching <meta> tag; the header also covers
    API responses and anything else the browser loads from this origin.
    """

    def __init__(self, app: ASGIApp) -> None:
        self.app = app

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return

        async def send_with_header(message: Message) -> None:
            if message["type"] == "http.response.start":
                headers = [
                    (k, v)
                    for k, v in message.get("headers", [])
                    if k.lower() != b"referrer-policy"
                ]
                headers.append((b"referrer-policy", b"same-origin"))
                message = {**message, "headers": headers}
            await send(message)

        await self.app(scope, receive, send_with_header)


app.add_middleware(ReferrerPolicyMiddleware)
app.include_router(tournaments.router)
app.include_router(teams.router)
app.include_router(bracket.router)
app.include_router(matches.router)
app.include_router(swiss.router)
app.include_router(public.router)
app.include_router(live.router)


def _field_name(error: dict) -> str:
    # loc starts with where the value came from ("body", "path", ...). The rest
    # names the field; integers there are character offsets or list indexes.
    return ".".join(part for part in error["loc"][1:] if isinstance(part, str))


def _body_message(error: dict) -> str:
    """Message for an error about the request body as a whole."""
    if error["type"] == "json_invalid":
        return "Request body must be valid JSON."
    if error["type"] == "missing":
        return "Request body is required."
    return "Request body must be a JSON object."


def _friendly_message(error: dict, field: str) -> str:
    label = FIELD_LABELS.get(field, field.capitalize())
    if error["type"] == "missing":
        return f"{label} is required."
    if error["type"] == "enum" and field == "format":
        return "Format must be single_elimination or swiss."
    if error["type"] == "enum" and field == "visibility":
        return "Visibility must be public or private."
    message = error["msg"]
    # Messages raised by our own validators come through as "Value error, ...".
    return message.removeprefix("Value error, ")


@app.exception_handler(RequestValidationError)
async def validation_error_handler(_: Request, exc: RequestValidationError):
    errors = []
    for err in exc.errors():
        field = _field_name(err)
        message = _friendly_message(err, field) if field else _body_message(err)
        errors.append({"field": field, "message": message})
    body_errors = [e["message"] for e in errors if not e["field"]]
    detail = body_errors[0] if body_errors else "Please fix the highlighted fields."
    return JSONResponse(
        status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
        content={"detail": detail, "errors": errors},
    )


@app.get("/api/health")
def health() -> dict[str, str]:
    """Liveness: the process is up. Doesn't touch the database, so a sleeping
    Neon compute can't fail a container start or Docker's HEALTHCHECK."""
    return {"status": "ok"}


@app.get("/api/health/ready")
def ready(db: Session = Depends(get_db)) -> JSONResponse:
    """Readiness: the database answers and its schema is at this code's newest
    migration. The deploy checks this on a new revision before sending it
    traffic (scripts/deploy-cloud-run.sh). It can take a few seconds when Neon
    has to wake up. Error details go to the log, not the response."""
    try:
        db.execute(text("SELECT 1"))
    except SQLAlchemyError:
        logger.warning("Readiness check: database query failed", exc_info=True)
        return _not_ready("The database is unreachable.")
    try:
        current = db.execute(
            text("SELECT version_num FROM alembic_version")
        ).scalar_one_or_none()
    except SQLAlchemyError:
        # No alembic_version table: no migration has ever run here.
        db.rollback()
        current = None
    if current != head_revision():
        logger.warning(
            "Readiness check: database schema is at %s, the code expects %s",
            current,
            head_revision(),
        )
        return _not_ready("The database schema does not match this version of the app.")
    return JSONResponse({"status": "ok"})


def _not_ready(detail: str) -> JSONResponse:
    return JSONResponse(
        status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
        content={"status": "unavailable", "detail": detail},
    )


# Registered last so the API routes above always take precedence.
if get_settings().frontend_dist:
    install_spa(app, Path(get_settings().frontend_dist))
