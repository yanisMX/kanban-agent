"""Ticket 04 des comptes : invitations, comptes, plafonds et routes `/api/admin` (seam 1, F-014).

Tout passe par `create_app` avec un faux vérificateur d'identité. Les lectures SQL ne prouvent que des
propriétés de stockage (lignes créées, sessions supprimées, invitation retirée).
"""

from __future__ import annotations

import sqlite3
from collections.abc import Iterator
from datetime import timedelta
from pathlib import Path
from typing import Any

import pytest
from api_fakes import ADMIN_EMAIL, ADMIN_TOKEN, ADMIN_UID, Api, FakeVerifier, running
from orchestrator_fakes import T0, FakeClock

PROCHE_EMAIL = "proche@example.org"
PROCHE_TOKEN = "firebase-token-proche"
PROCHE_UID = "uid-proche"
STRANGER_TOKEN = "firebase-token-stranger"
UNVERIFIED_TOKEN = "firebase-token-proche-unverified"
INVITATION_KEYS = {"id", "email", "invited_by", "created_at", "consumed_at"}
USER_KEYS = {"id", "email", "role", "status", "daily_budget_usd", "spent_today_usd"}


@pytest.fixture
def verifier() -> FakeVerifier:
    fake = FakeVerifier()
    fake.accept(ADMIN_TOKEN, uid=ADMIN_UID, email=ADMIN_EMAIL)
    fake.accept(PROCHE_TOKEN, uid=PROCHE_UID, email=PROCHE_EMAIL)
    fake.accept(STRANGER_TOKEN, uid="uid-stranger", email="inconnu@example.org")
    fake.accept(UNVERIFIED_TOKEN, uid="uid-pirate", email=PROCHE_EMAIL, verified=False)
    return fake


@pytest.fixture
def api(tmp_path: Path, verifier: FakeVerifier) -> Iterator[Api]:
    with running(tmp_path, verifier, clock=FakeClock()) as api:
        yield api


@pytest.fixture
def admin(api: Api) -> str:
    return api.login()


def count(api: Api, table: str) -> int:
    return int(api.rows(f"SELECT COUNT(*) FROM {table}")[0][0])


def assert_error(response: Any, status: int, error: str) -> None:
    assert response.status_code == status, f"{response.status_code} {response.text}"
    assert response.json()["error"] == error
    assert isinstance(response.json()["detail"], str)


def invite(api: Api, admin: str, email: str = PROCHE_EMAIL) -> Any:
    response = api.call("POST", "/api/admin/invitations", secret=admin, json={"email": email})
    assert response.status_code == 201, f"invitation refusée : {response.status_code} {response.text}"
    return response.json()


def invitations(api: Api, admin: str) -> list[dict[str, Any]]:
    response = api.call("GET", "/api/admin/invitations", secret=admin)
    assert response.status_code == 200, f"{response.status_code} {response.text}"
    found: list[dict[str, Any]] = response.json()["invitations"]
    return found


def users(api: Api, admin: str) -> list[dict[str, Any]]:
    response = api.call("GET", "/api/admin/users", secret=admin)
    assert response.status_code == 200, f"{response.status_code} {response.text}"
    found: list[dict[str, Any]] = response.json()["users"]
    return found


def user_of(api: Api, admin: str, email: str) -> dict[str, Any]:
    matching = [user for user in users(api, admin) if user["email"] == email]
    assert len(matching) == 1, f"compte {email} attendu une fois : {matching}"
    return matching[0]


def member_in(api: Api, admin: str) -> tuple[str, int]:
    """Invite le proche, le connecte ; rend son cookie et l'identifiant de son compte."""
    invite(api, admin)
    secret = api.login(PROCHE_TOKEN)
    return secret, int(user_of(api, admin, PROCHE_EMAIL)["id"])


def patch_user(api: Api, admin: str, account_id: int, body: Any = None, **kwargs: Any) -> Any:
    return api.call("PATCH", f"/api/admin/users/{account_id}", secret=admin, json=body, **kwargs)


def add_run(api: Api, owner_id: int, *, cost: float, started_at: str, status: str = "success") -> None:
    """Pose une carte du compte et une exécution terminée, directement dans le fichier."""
    connection = sqlite3.connect(api.database)
    try:
        cursor = connection.execute(
            "INSERT INTO cards (role, title, description, status, failed, failure_reason, "
            "revision_count, params, created_at, updated_at, owner_id) VALUES ('report', 't', 'd', "
            "'todo', 0, NULL, 0, '{}', ?, ?, ?)",
            (started_at, started_at, owner_id),
        )
        connection.execute(
            "INSERT INTO runs (card_id, kind, status, cost_usd, duration_ms, started_at, ended_at) "
            "VALUES (?, 'work', ?, ?, 1, ?, ?)",
            (cursor.lastrowid, status, cost, started_at, started_at),
        )
        connection.commit()
    finally:
        connection.close()


def login_response(api: Api, token: str) -> Any:
    return api.call("POST", "/api/session", json={"id_token": token})


# --- Invitations (critère 11) -----------------------------------------------------------------------


def test_the_admin_invites_lists_and_sees_the_invitation(api: Api, admin: str) -> None:
    assert invitations(api, admin) == []
    created = invite(api, admin, "  Proche@Example.ORG ")
    assert set(created) >= INVITATION_KEYS
    assert created["email"] == PROCHE_EMAIL
    assert created["consumed_at"] is None
    assert isinstance(created["created_at"], str)
    listed = invitations(api, admin)
    assert len(listed) == 1
    assert listed[0]["email"] == PROCHE_EMAIL
    assert listed[0]["consumed_at"] is None
    admin_id = user_of(api, admin, ADMIN_EMAIL)["id"]
    assert listed[0]["invited_by"] == admin_id


def test_inviting_an_address_already_invited_is_a_conflict(api: Api, admin: str) -> None:
    invite(api, admin)
    again = api.call("POST", "/api/admin/invitations", secret=admin, json={"email": PROCHE_EMAIL})
    assert_error(again, 409, "conflict")
    variant = api.call(
        "POST", "/api/admin/invitations", secret=admin, json={"email": " PROCHE@example.ORG"}
    )
    assert_error(variant, 409, "conflict")
    assert len(invitations(api, admin)) == 1


def test_inviting_an_address_already_linked_to_an_account_is_a_conflict(api: Api, admin: str) -> None:
    member_in(api, admin)
    again = api.call("POST", "/api/admin/invitations", secret=admin, json={"email": PROCHE_EMAIL})
    assert_error(again, 409, "conflict")


def test_inviting_the_admin_address_is_a_conflict(api: Api, admin: str) -> None:
    response = api.call("POST", "/api/admin/invitations", secret=admin, json={"email": ADMIN_EMAIL})
    assert_error(response, 409, "conflict")
    assert invitations(api, admin) == []


@pytest.mark.parametrize(
    "body", [{"email": "pas-une-adresse"}, {"email": 12}, {}, {"email": "a@b.co", "x": 1}]
)
def test_inviting_an_invalid_body_is_refused_with_422(
    api: Api, admin: str, body: dict[str, Any]
) -> None:
    response = api.call("POST", "/api/admin/invitations", secret=admin, json=body)
    assert_error(response, 422, "invalid_input")
    assert invitations(api, admin) == []


def test_revoking_an_unused_invitation_removes_it_and_closes_the_door(api: Api, admin: str) -> None:
    created = invite(api, admin)
    response = api.call("DELETE", f"/api/admin/invitations/{created['id']}", secret=admin)
    assert response.status_code == 204
    assert invitations(api, admin) == []
    assert count(api, "invitations") == 0
    denied = login_response(api, PROCHE_TOKEN)
    assert_error(denied, 403, "access_denied")
    assert count(api, "users") == 1
    invite(api, admin)  # retirer puis réinviter est permis


def test_revoking_a_consumed_invitation_is_refused(api: Api, admin: str) -> None:
    member_in(api, admin)
    consumed = invitations(api, admin)
    assert len(consumed) == 1
    response = api.call("DELETE", f"/api/admin/invitations/{consumed[0]['id']}", secret=admin)
    assert_error(response, 409, "conflict")
    assert len(invitations(api, admin)) == 1


def test_revoking_an_unknown_invitation_answers_404(api: Api, admin: str) -> None:
    created = invite(api, admin)
    path = f"/api/admin/invitations/{created['id']}"
    assert api.call("DELETE", path, secret=admin).status_code == 204
    response = api.call("DELETE", path, secret=admin)
    assert_error(response, 404, "not_found")


# --- Connexion d'un proche (critères 1, 3 et 4) -----------------------------------------------------


def test_the_first_login_of_an_invited_verified_address_creates_the_member(api: Api, admin: str) -> None:
    invite(api, admin, "  Proche@Example.ORG ")
    response = login_response(api, PROCHE_TOKEN)
    assert response.status_code == 200
    assert response.json() == {"email": PROCHE_EMAIL, "role": "member"}
    assert len(response.headers.get_list("set-cookie")) == 1
    assert api.rows("SELECT role, status, uid, daily_budget_usd FROM users WHERE role = 'member'") == [
        ("member", "active", PROCHE_UID, 1.0)
    ]
    consumed = invitations(api, admin)
    assert len(consumed) == 1
    assert isinstance(consumed[0]["consumed_at"], str)


def test_the_member_session_opens_the_member_account(api: Api, admin: str) -> None:
    secret, _ = member_in(api, admin)
    me = api.call("GET", "/api/me", secret=secret)
    assert me.status_code == 200
    assert me.json() == {"email": PROCHE_EMAIL, "role": "member"}


def test_a_second_login_of_the_same_member_opens_the_same_account(api: Api, admin: str) -> None:
    member_in(api, admin)
    second = login_response(api, PROCHE_TOKEN)
    assert second.status_code == 200
    assert second.json() == {"email": PROCHE_EMAIL, "role": "member"}
    assert count(api, "users") == 2
    assert count(api, "invitations") == 1


@pytest.mark.factory_green_ok(reason="sans invitation, le refus existe déjà depuis le ticket 03")
def test_login_without_invitation_is_refused_and_creates_nothing(api: Api, admin: str) -> None:
    users_before, sessions_before = count(api, "users"), count(api, "sessions")
    response = login_response(api, STRANGER_TOKEN)
    assert_error(response, 403, "access_denied")
    assert response.headers.get_list("set-cookie") == []
    assert count(api, "users") == users_before
    assert count(api, "sessions") == sessions_before


def test_login_with_an_unverified_address_does_not_consume_the_invitation(api: Api, admin: str) -> None:
    invite(api, admin)
    response = login_response(api, UNVERIFIED_TOKEN)
    assert_error(response, 401, "unauthenticated")
    assert response.headers.get_list("set-cookie") == []
    assert count(api, "users") == 1
    assert count(api, "sessions") == 1
    assert invitations(api, admin)[0]["consumed_at"] is None


def test_the_same_uid_with_another_address_opens_the_same_account(
    api: Api, admin: str, verifier: FakeVerifier
) -> None:
    member_in(api, admin)
    verifier.accept("token-new-address", uid=PROCHE_UID, email="nouvelle@example.org")
    secret = api.login("token-new-address")
    me = api.call("GET", "/api/me", secret=secret)
    assert me.status_code == 200
    assert me.json() == {"email": PROCHE_EMAIL, "role": "member"}
    assert count(api, "users") == 2


def test_the_same_address_with_another_uid_is_refused(
    api: Api, admin: str, verifier: FakeVerifier
) -> None:
    member_in(api, admin)
    sessions_before = count(api, "sessions")
    verifier.accept("token-other-uid", uid="uid-autre", email=PROCHE_EMAIL)
    response = login_response(api, "token-other-uid")
    assert_error(response, 403, "access_denied")
    assert response.headers.get_list("set-cookie") == []
    assert count(api, "users") == 2
    assert count(api, "sessions") == sessions_before
    assert api.rows("SELECT uid FROM users WHERE email = ?", (PROCHE_EMAIL,)) == [(PROCHE_UID,)]


def test_every_login_refusal_has_the_same_body(api: Api, admin: str, verifier: FakeVerifier) -> None:
    member_in(api, admin)
    verifier.accept("token-other-uid", uid="uid-autre", email=PROCHE_EMAIL)
    verifier.accept("token-never-invited", uid="uid-jamais", email="jamais@example.org")
    account_id = int(user_of(api, admin, PROCHE_EMAIL)["id"])
    disabled = patch_user(api, admin, account_id, {"status": "disabled"})
    assert disabled.status_code == 200, disabled.text
    bodies = [
        login_response(api, token).json()
        for token in (PROCHE_TOKEN, "token-other-uid", "token-never-invited")
    ]
    assert bodies[0]["error"] == "access_denied"
    assert bodies[0] == bodies[1] == bodies[2]


# --- Comptes : liste, désactivation, réactivation (critère 12) --------------------------------------


def test_the_admin_lists_accounts_with_spending_and_budget_but_no_uid(api: Api, admin: str) -> None:
    member_in(api, admin)
    listed = users(api, admin)
    assert len(listed) == 2
    for user in listed:
        assert set(user) >= USER_KEYS
        assert "uid" not in user
        assert user["spent_today_usd"] == 0
    admin_row = user_of(api, admin, ADMIN_EMAIL)
    assert (admin_row["role"], admin_row["status"], admin_row["daily_budget_usd"]) == (
        "admin",
        "active",
        3.0,
    )
    member_row = user_of(api, admin, PROCHE_EMAIL)
    assert (member_row["role"], member_row["status"], member_row["daily_budget_usd"]) == (
        "member",
        "active",
        1.0,
    )


def test_disabling_an_account_cuts_all_its_sessions_at_the_next_request(api: Api, admin: str) -> None:
    first, account_id = member_in(api, admin)
    second = api.login(PROCHE_TOKEN)
    assert api.call("GET", "/api/me", secret=first).status_code == 200
    response = patch_user(api, admin, account_id, {"status": "disabled"})
    assert response.status_code == 200, response.text
    assert response.json()["status"] == "disabled"
    assert_error(api.call("GET", "/api/me", secret=first), 401, "unauthenticated")
    assert_error(api.call("GET", "/api/me", secret=second), 401, "unauthenticated")
    assert api.rows("SELECT COUNT(*) FROM sessions WHERE user_id = ?", (account_id,)) == [(0,)]
    assert api.call("GET", "/api/me", secret=admin).status_code == 200
    assert user_of(api, admin, PROCHE_EMAIL)["status"] == "disabled"


def test_reactivating_an_account_allows_a_new_login_but_not_the_old_sessions(
    api: Api, admin: str
) -> None:
    old, account_id = member_in(api, admin)
    assert patch_user(api, admin, account_id, {"status": "disabled"}).status_code == 200
    assert_error(login_response(api, PROCHE_TOKEN), 403, "access_denied")
    back = patch_user(api, admin, account_id, {"status": "active"})
    assert back.status_code == 200, back.text
    assert back.json()["status"] == "active"
    assert_error(api.call("GET", "/api/me", secret=old), 401, "unauthenticated")
    fresh = api.login(PROCHE_TOKEN)
    assert api.call("GET", "/api/me", secret=fresh).json() == {"email": PROCHE_EMAIL, "role": "member"}


def test_the_admin_cannot_disable_his_own_account(api: Api, admin: str) -> None:
    admin_id = int(user_of(api, admin, ADMIN_EMAIL)["id"])
    response = patch_user(api, admin, admin_id, {"status": "disabled"})
    assert_error(response, 409, "conflict")
    assert user_of(api, admin, ADMIN_EMAIL)["status"] == "active"
    assert api.call("GET", "/api/me", secret=admin).status_code == 200


def test_updating_an_unknown_account_answers_404(api: Api, admin: str) -> None:
    _, account_id = member_in(api, admin)
    assert patch_user(api, admin, account_id, {"daily_budget_usd": 2}).status_code == 200
    response = patch_user(api, admin, 999, {"status": "disabled"})
    assert_error(response, 404, "not_found")


@pytest.mark.parametrize(
    "body",
    [{"role": "admin"}, {"status": "banned"}, {"status": 1}, {"email": "x@example.org"}, {}],
    ids=["role", "statut-inconnu", "statut-entier", "champ-inconnu", "vide"],
)
def test_an_account_update_outside_the_allowed_fields_is_refused_with_422(
    api: Api, admin: str, body: dict[str, Any]
) -> None:
    _, account_id = member_in(api, admin)
    response = patch_user(api, admin, account_id, body)
    assert_error(response, 422, "invalid_input")
    member_row = user_of(api, admin, PROCHE_EMAIL)
    assert (member_row["role"], member_row["status"]) == ("member", "active")


# --- Rôle (critère 13) ------------------------------------------------------------------------------

ADMIN_ROUTES = [
    ("GET", "/api/admin/users", None),
    ("PATCH", "/api/admin/users/1", {"status": "disabled"}),
    ("GET", "/api/admin/invitations", None),
    ("POST", "/api/admin/invitations", {"email": "autre@example.org"}),
    ("DELETE", "/api/admin/invitations/1", None),
    ("GET", "/api/admin/settings", None),
    ("PATCH", "/api/admin/settings", {"api_key_daily_budget_usd": 9}),
]


@pytest.mark.parametrize(
    ("method", "path", "body"),
    ADMIN_ROUTES,
    ids=[f"{method} {path}" for method, path, _ in ADMIN_ROUTES],
)
def test_a_member_gets_403_on_every_admin_route(
    api: Api, admin: str, method: str, path: str, body: Any
) -> None:
    secret, _ = member_in(api, admin)
    response = api.call(method, path, secret=secret, json=body)
    assert_error(response, 403, "admin_only")


def test_a_member_cannot_invite_or_change_anything(api: Api, admin: str) -> None:
    secret, account_id = member_in(api, admin)
    api.call("POST", "/api/admin/invitations", secret=secret, json={"email": "autre@example.org"})
    api.call("PATCH", f"/api/admin/users/{account_id}", secret=secret, json={"daily_budget_usd": 99})
    api.call("PATCH", "/api/admin/settings", secret=secret, json={"api_key_daily_budget_usd": 99})
    assert [item["email"] for item in invitations(api, admin)] == [PROCHE_EMAIL]
    assert user_of(api, admin, PROCHE_EMAIL)["daily_budget_usd"] == 1.0
    assert api.call("GET", "/api/admin/settings", secret=admin).json() == {
        "api_key_daily_budget_usd": 5.0
    }


# --- Plafonds (critère 25, validation) --------------------------------------------------------------


@pytest.mark.parametrize(
    "raw",
    [b'{"daily_budget_usd": true}', b'{"daily_budget_usd": -1}', b'{"daily_budget_usd": "1"}',
     b'{"daily_budget_usd": 1e999}', b'{"daily_budget_usd": NaN}', b'{"daily_budget_usd": 1001}',
     b'{"daily_budget_usd": null}'],
    ids=["booleen", "negatif", "chaine", "infini", "nan", "trop-grand", "null"],
)  # fmt: skip
def test_an_invalid_account_budget_is_refused_with_422(api: Api, admin: str, raw: bytes) -> None:
    _, account_id = member_in(api, admin)
    response = api.call(
        "PATCH",
        f"/api/admin/users/{account_id}",
        secret=admin,
        content=raw,
    )
    assert_error(response, 422, "invalid_input")
    assert user_of(api, admin, PROCHE_EMAIL)["daily_budget_usd"] == 1.0


@pytest.mark.parametrize(
    "raw",
    [b'{"api_key_daily_budget_usd": true}', b'{"api_key_daily_budget_usd": -0.5}',
     b'{"api_key_daily_budget_usd": "5"}', b'{"api_key_daily_budget_usd": 1e999}',
     b'{"api_key_daily_budget_usd": NaN}', b'{"api_key_daily_budget_usd": 1001}',
     b'{"other": 1}'],
    ids=["booleen", "negatif", "chaine", "infini", "nan", "trop-grand", "cle-inconnue"],
)  # fmt: skip
def test_an_invalid_api_key_budget_is_refused_with_422(api: Api, admin: str, raw: bytes) -> None:
    response = api.call("PATCH", "/api/admin/settings", secret=admin, content=raw)
    assert_error(response, 422, "invalid_input")
    assert api.call("GET", "/api/admin/settings", secret=admin).json() == {
        "api_key_daily_budget_usd": 5.0
    }


@pytest.mark.parametrize("value", [0, 2, 2.5, 1000])
def test_the_admin_sets_the_budget_of_an_account(api: Api, admin: str, value: float) -> None:
    _, account_id = member_in(api, admin)
    response = patch_user(api, admin, account_id, {"daily_budget_usd": value})
    assert response.status_code == 200, response.text
    assert response.json()["daily_budget_usd"] == value
    assert user_of(api, admin, PROCHE_EMAIL)["daily_budget_usd"] == value


def test_the_admin_reads_and_sets_the_api_key_budget(api: Api, admin: str) -> None:
    initial = api.call("GET", "/api/admin/settings", secret=admin)
    assert initial.status_code == 200
    assert initial.json() == {"api_key_daily_budget_usd": 5.0}
    changed = api.call(
        "PATCH", "/api/admin/settings", secret=admin, json={"api_key_daily_budget_usd": 7.5}
    )
    assert changed.status_code == 200, changed.text
    assert changed.json() == {"api_key_daily_budget_usd": 7.5}
    assert api.call("GET", "/api/admin/settings", secret=admin).json() == {
        "api_key_daily_budget_usd": 7.5
    }
    assert api.rows("SELECT api_key_daily_budget_usd FROM settings") == [(7.5,)]


@pytest.mark.factory_green_ok(
    reason="la dépense du jour existe déjà ; le test comble un trou de la review 04-1"
)
def test_the_listed_spending_of_the_day_counts_each_account_since_midnight_utc(
    api: Api, admin: str
) -> None:
    _, member_id = member_in(api, admin)
    admin_id = int(user_of(api, admin, ADMIN_EMAIL)["id"])
    midnight = T0.replace(hour=0, minute=0, second=0, microsecond=0)
    today = T0.replace(hour=1).isoformat()
    before_midnight = (midnight - timedelta(seconds=1)).isoformat()
    add_run(api, member_id, cost=0.25, started_at=today)
    add_run(api, member_id, cost=0.5, started_at=today)
    add_run(api, member_id, cost=7.0, started_at=before_midnight)
    add_run(api, admin_id, cost=1.5, started_at=today)

    assert user_of(api, admin, PROCHE_EMAIL)["spent_today_usd"] == pytest.approx(0.75)
    assert user_of(api, admin, ADMIN_EMAIL)["spent_today_usd"] == pytest.approx(1.5)


@pytest.mark.factory_green_ok(reason="la dépense existe déjà ; le test comble un trou de la review 04-1")
def test_an_account_update_answers_with_the_spending_of_the_day(api: Api, admin: str) -> None:
    _, member_id = member_in(api, admin)
    add_run(api, member_id, cost=0.4, started_at=T0.replace(hour=2).isoformat())
    response = patch_user(api, admin, member_id, {"daily_budget_usd": 2})
    assert response.status_code == 200
    assert response.json()["spent_today_usd"] == pytest.approx(0.4)


@pytest.mark.factory_green_ok(
    reason="le refus existe déjà ; le test ajoute le contrôle des lignes (review 04-1)"
)
def test_a_refused_disabled_login_creates_no_row_and_no_session(api: Api, admin: str) -> None:
    _, account_id = member_in(api, admin)
    assert patch_user(api, admin, account_id, {"status": "disabled"}).status_code == 200
    users_before, sessions_before = count(api, "users"), count(api, "sessions")
    response = login_response(api, PROCHE_TOKEN)
    assert_error(response, 403, "access_denied")
    assert response.headers.get_list("set-cookie") == []
    assert count(api, "users") == users_before
    assert count(api, "sessions") == sessions_before


@pytest.mark.parametrize("value", ["1" + "0" * 400, "-1" + "0" * 400], ids=["positif", "negatif"])
def test_a_huge_integer_account_budget_is_refused_with_422(api: Api, admin: str, value: str) -> None:
    _, account_id = member_in(api, admin)
    response = api.call(
        "PATCH",
        f"/api/admin/users/{account_id}",
        secret=admin,
        content=f'{{"daily_budget_usd": {value}}}'.encode(),
    )
    assert_error(response, 422, "invalid_input")
    assert user_of(api, admin, PROCHE_EMAIL)["daily_budget_usd"] == 1.0


@pytest.mark.parametrize("value", ["1" + "0" * 400, "-1" + "0" * 400], ids=["positif", "negatif"])
def test_a_huge_integer_api_key_budget_is_refused_with_422(api: Api, admin: str, value: str) -> None:
    response = api.call(
        "PATCH",
        "/api/admin/settings",
        secret=admin,
        content=f'{{"api_key_daily_budget_usd": {value}}}'.encode(),
    )
    assert_error(response, 422, "invalid_input")
    assert api.call("GET", "/api/admin/settings", secret=admin).json() == {
        "api_key_daily_budget_usd": 5.0
    }
