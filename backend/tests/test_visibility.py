# AI-generated: this whole file was written by Claude Code (Claude Opus 5.5),
# in TE-12 (PR #18). Every commit to it is co-authored by Claude. See "AI
# Assistance" in README.md.

from datetime import datetime, timedelta, timezone

import pytest

from app.models import Tournament
from app.routers import tournaments

VALID = {
    "name": "Friday Night Smash",
    "game": "Super Smash Bros.",
    "format": "single_elimination",
}


def create(client, **overrides):
    response = client.post("/api/tournaments", json={**VALID, **overrides})
    assert response.status_code == 201, response.json()
    return response.json()


def patch(client, created, body):
    return client.patch(
        f"/api/tournaments/{created['id']}",
        json=body,
        headers={"X-Admin-Token": created["admin_token"]},
    )


def listed_ids(client):
    response = client.get("/api/tournaments")
    assert response.status_code == 200
    return [t["id"] for t in response.json()["tournaments"]]


def test_new_tournament_is_private_by_default(client, db_session):
    created = create(client)

    assert created["visibility"] == "private"
    assert db_session.get(Tournament, created["id"]).visibility == "private"


@pytest.mark.parametrize("visibility", ["public", "private"])
def test_create_with_visibility(client, db_session, visibility):
    created = create(client, visibility=visibility)

    assert created["visibility"] == visibility
    assert db_session.get(Tournament, created["id"]).visibility == visibility
    fetched = client.get(f"/api/tournaments/{created['id']}").json()
    assert fetched["visibility"] == visibility


@pytest.mark.parametrize("value", ["unlisted", "PUBLIC", 1, True, None])
def test_create_rejects_unknown_visibility(client, value):
    response = client.post("/api/tournaments", json={**VALID, "visibility": value})

    assert response.status_code == 422
    errors = {e["field"]: e["message"] for e in response.json()["errors"]}
    assert errors == {"visibility": "Visibility must be public or private."}


def test_organizer_can_switch_visibility(client, db_session):
    created = create(client)

    response = patch(client, created, {"visibility": "public"})
    assert response.status_code == 200
    assert response.json()["visibility"] == "public"
    assert listed_ids(client) == [created["id"]]

    response = patch(client, created, {"visibility": "private"})
    assert response.status_code == 200
    assert response.json()["visibility"] == "private"
    assert listed_ids(client) == []
    db_session.expire_all()
    assert db_session.get(Tournament, created["id"]).visibility == "private"


def test_patch_without_visibility_keeps_it(client):
    created = create(client, visibility="public")

    response = patch(client, created, {"name": "Renamed"})

    assert response.status_code == 200
    assert response.json()["visibility"] == "public"


@pytest.mark.parametrize("value", ["unlisted", None, 0])
def test_patch_rejects_invalid_visibility(client, value):
    created = create(client)

    response = patch(client, created, {"visibility": value})

    assert response.status_code == 422
    errors = {e["field"]: e["message"] for e in response.json()["errors"]}
    assert errors == {"visibility": "Visibility must be public or private."}


def test_changing_visibility_needs_the_organizer_token(client):
    created = create(client)

    response = client.patch(
        f"/api/tournaments/{created['id']}",
        json={"visibility": "public"},
        headers={"X-Admin-Token": "wrong"},
    )

    assert response.status_code == 403
    assert listed_ids(client) == []


def test_list_shows_only_public_tournaments(client):
    public = create(client, name="Open Cup", visibility="public")
    create(client, name="Secret Cup", visibility="private")
    create(client, name="Default Cup")

    response = client.get("/api/tournaments")

    assert response.status_code == 200
    listed = response.json()["tournaments"]
    assert [t["id"] for t in listed] == [public["id"]]
    entry = listed[0]
    assert entry["name"] == "Open Cup"
    assert entry["game"] == VALID["game"]
    assert entry["format"] == "single_elimination"
    assert entry["status"] == "setting_up"
    assert entry["visibility"] == "public"
    assert entry["public_path"] == f"/t/{public['id']}"


def test_list_never_exposes_organizer_tokens(client):
    created = create(client, visibility="public")

    body = client.get("/api/tournaments").text

    assert created["admin_token"] not in body
    assert "admin_token" not in body
    assert "admin_path" not in body


def test_list_is_newest_first(client, db_session):
    ids = [create(client, name=f"Cup {i}", visibility="public")["id"] for i in range(3)]
    base = datetime(2026, 12, 1, tzinfo=timezone.utc)
    for offset, tournament_id in enumerate(ids):
        db_session.get(Tournament, tournament_id).created_at = base + timedelta(
            days=offset
        )
    db_session.commit()

    assert listed_ids(client) == list(reversed(ids))


def test_list_is_capped(client, monkeypatch):
    monkeypatch.setattr(tournaments, "PUBLIC_LIST_LIMIT", 2)
    for i in range(3):
        create(client, name=f"Cup {i}", visibility="public")

    assert len(listed_ids(client)) == 2


def test_list_is_empty_without_public_tournaments(client):
    create(client)

    assert client.get("/api/tournaments").json() == {"tournaments": []}


def test_private_tournament_is_still_viewable_by_link(client):
    created = create(client, visibility="private")
    tournament_id = created["id"]

    assert client.get(f"/api/tournaments/{tournament_id}").status_code == 200
    view = client.get(f"/api/tournaments/{tournament_id}/public")
    assert view.status_code == 200
    assert view.json()["tournament"]["visibility"] == "private"
    assert client.get(f"/api/tournaments/{tournament_id}/teams").status_code == 200
    assert client.get(f"/api/tournaments/{tournament_id}/bracket").status_code == 200


def test_list_shows_the_derived_status(client):
    created = create(client, visibility="public")
    headers = {"X-Admin-Token": created["admin_token"]}
    for name in ("Alpha", "Bravo"):
        client.post(
            f"/api/tournaments/{created['id']}/teams",
            json={"name": name},
            headers=headers,
        )
    assert (
        client.post(
            f"/api/tournaments/{created['id']}/bracket", headers=headers
        ).status_code
        == 201
    )

    [entry] = client.get("/api/tournaments").json()["tournaments"]

    assert entry["status"] == "in_progress"
