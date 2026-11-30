"""Ticket 03 des comptes : connexion, session, `Origin` et gardien (seam 1, F-014).

Tout passe par `create_app` avec un faux vérificateur d'identité et une horloge injectée. Les lectures
SQL ne prouvent que des propriétés de stockage (empreinte seule, `last_seen_at`, lignes créées).
"""

from __future__ import annotations

import hashlib
import json
import logging
from collections.abc import Iterator
from datetime import datetime
from pathlib import Path
from typing import Any

import pytest
from api_fakes import (
    ADMIN_EMAIL,
    ADMIN_TOKEN,
    ADMIN_UID,
    COOKIE_NAME,
    DOMAIN,
    MCP_TOKEN,
    ORIGIN,
    Api,
    FakeVerifier,
    parse_set_cookie,
    running,
)
from orchestrator_fakes import FakeClock

from app.identity.ports import IdentityUnavailable

STRANGER_TOKEN = "firebase-token-stranger"
FORGED_TOKEN = "forged-token-9f3a7c"
UNVERIFIED_TOKEN = "firebase-token-unverified"
DAY = 24 * 3600


@pytest.fixture
def verifier() -> FakeVerifier:
    fake = FakeVerifier()
    fake.accept(ADMIN_TOKEN, uid=ADMIN_UID, email=ADMIN_EMAIL)
    fake.accept(STRANGER_TOKEN, uid="uid-stranger", email="inconnu@example.org")
    fake.accept(UNVERIFIED_TOKEN, uid="uid-pirate", email=ADMIN_EMAIL, verified=False)
    return fake


@pytest.fixture
def clock() -> FakeClock:
    return FakeClock()


@pytest.fixture
def api(tmp_path: Path, verifier: FakeVerifier, clock: FakeClock) -> Iterator[Api]:
    with running(tmp_path, verifier, clock=clock) as api:
        yield api


def count(api: Api, table: str) -> int:
    return int(api.rows(f"SELECT COUNT(*) FROM {table}")[0][0])


def session_rows(api: Api) -> list[tuple[Any, ...]]:
    return api.rows("SELECT token_sha256, user_id, created_at, last_seen_at FROM sessions")


def assert_error(response: Any, status: int, error: str) -> None:
    assert response.status_code == status, f"{response.status_code} {response.text}"
    assert response.json()["error"] == error
    assert isinstance(response.json()["detail"], str)


# --- Connexion de l'administrateur (critère 1) ----------------------------------------------------


def test_admin_login_sets_a_hardened_session_cookie(api: Api) -> None:
    response = api.call("POST", "/api/session", json={"id_token": ADMIN_TOKEN})
    assert response.status_code == 200
    assert response.json() == {"email": ADMIN_EMAIL, "role": "admin"}
    headers = response.headers.get_list("set-cookie")
    assert len(headers) == 1
    name, value, attributes = parse_set_cookie(headers[0])
    assert name == COOKIE_NAME
    assert len(value) >= 32
    assert "httponly" in attributes
    assert "secure" in attributes
    assert attributes["samesite"].lower() == "strict"
    assert attributes["path"] == "/"
    assert attributes["max-age"] == str(30 * DAY)
    assert "domain" not in attributes


def test_admin_first_login_binds_the_firebase_uid(api: Api) -> None:
    assert api.rows("SELECT uid FROM users WHERE role = 'admin'") == [(None,)]
    api.login()
    assert api.rows("SELECT uid FROM users WHERE role = 'admin'") == [(ADMIN_UID,)]
    assert count(api, "users") == 1


def test_login_normalizes_the_verified_address(api: Api, verifier: FakeVerifier) -> None:
    verifier.accept("token-majuscules", uid=ADMIN_UID, email="  ADMIN@Example.ORG ")
    secret = api.login("token-majuscules")
    me = api.call("GET", "/api/me", secret=secret)
    assert me.status_code == 200
    assert me.json() == {"email": ADMIN_EMAIL, "role": "admin"}


def test_login_with_the_bound_uid_and_another_address_opens_the_same_account(
    api: Api, verifier: FakeVerifier
) -> None:
    api.login()
    verifier.accept("token-new-address", uid=ADMIN_UID, email="nouvelle@example.org")
    secret = api.login("token-new-address")
    me = api.call("GET", "/api/me", secret=secret)
    assert me.status_code == 200
    assert me.json() == {"email": ADMIN_EMAIL, "role": "admin"}
    assert count(api, "users") == 1


def test_login_with_the_admin_address_and_another_uid_is_refused(
    api: Api, verifier: FakeVerifier
) -> None:
    api.login()
    verifier.accept("token-other-uid", uid="uid-autre", email=ADMIN_EMAIL)
    response = api.call("POST", "/api/session", json={"id_token": "token-other-uid"})
    assert_error(response, 403, "access_denied")
    assert response.headers.get_list("set-cookie") == []
    assert count(api, "sessions") == 1
    assert api.rows("SELECT uid FROM users WHERE role = 'admin'") == [(ADMIN_UID,)]


# --- Refus de connexion (critères 2 et 3, par la route) ---------------------------------------------


@pytest.mark.parametrize(
    "token", [FORGED_TOKEN, UNVERIFIED_TOKEN], ids=["jeton-refuse", "adresse-non-verifiee"]
)
def test_refused_identity_answers_401_and_creates_nothing(api: Api, token: str) -> None:
    response = api.call("POST", "/api/session", json={"id_token": token})
    assert_error(response, 401, "unauthenticated")
    assert response.headers.get_list("set-cookie") == []
    assert count(api, "sessions") == 0
    assert count(api, "users") == 1
    assert api.rows("SELECT uid FROM users WHERE role = 'admin'") == [(None,)]


def test_unreachable_identity_keys_answer_503_and_create_nothing(
    api: Api, verifier: FakeVerifier
) -> None:
    verifier.fail("token-503", IdentityUnavailable("Vérification d'identité indisponible."))
    response = api.call("POST", "/api/session", json={"id_token": "token-503"})
    assert_error(response, 503, "identity_unavailable")
    assert response.headers.get_list("set-cookie") == []
    assert count(api, "sessions") == 0


def test_stranger_without_invitation_is_refused_and_nothing_is_created(api: Api) -> None:
    response = api.call("POST", "/api/session", json={"id_token": STRANGER_TOKEN})
    assert_error(response, 403, "access_denied")
    assert response.json()["detail"] == "Accès sur invitation."
    assert response.headers.get_list("set-cookie") == []
    assert count(api, "users") == 1
    assert count(api, "sessions") == 0


def test_a_refused_login_does_not_log_the_identity_token(
    api: Api, caplog: pytest.LogCaptureFixture
) -> None:
    with caplog.at_level(logging.DEBUG):
        response = api.call("POST", "/api/session", json={"id_token": FORGED_TOKEN})
    assert response.status_code == 401
    assert FORGED_TOKEN not in caplog.text


def test_an_unexpected_error_answers_500_without_detail_and_is_logged(
    api: Api, verifier: FakeVerifier, caplog: pytest.LogCaptureFixture
) -> None:
    verifier.fail("token-boom", RuntimeError("secret-interne-42"))
    with caplog.at_level(logging.ERROR):
        response = api.call("POST", "/api/session", json={"id_token": "token-boom"})
    assert_error(response, 500, "internal_error")
    assert "secret-interne-42" not in response.text
    assert any(record.levelno >= logging.ERROR for record in caplog.records)
    assert count(api, "sessions") == 0


# --- Stockage : empreinte seule (critère 5) ---------------------------------------------------------


def test_sessions_table_keeps_only_the_sha256_digest(api: Api) -> None:
    secret = api.login()
    rows = session_rows(api)
    assert len(rows) == 1
    assert rows[0][0] == hashlib.sha256(secret.encode()).hexdigest()
    assert secret.encode() not in api.database_bytes()


def test_each_login_draws_a_new_secret(api: Api) -> None:
    first = api.login()
    second = api.login()
    assert first != second
    assert count(api, "sessions") == 2


def test_a_cookie_sent_with_the_login_is_never_adopted(api: Api) -> None:
    chosen = "secret-choisi-par-un-attaquant-0123456789"
    secret = api.login(cookie=chosen)
    assert secret != chosen
    assert api.call("GET", "/api/me", secret=chosen).status_code == 401
    assert api.call("GET", "/api/me", secret=secret).status_code == 200


# --- Expiration et `last_seen_at` (critère 6) -----------------------------------------------------


def test_session_idle_for_more_than_seven_days_is_refused(api: Api, clock: FakeClock) -> None:
    secret = api.login()
    clock.advance(7 * DAY + 1)
    assert_error(api.call("GET", "/api/me", secret=secret), 401, "unauthenticated")


def test_session_idle_for_less_than_seven_days_stays_valid(api: Api, clock: FakeClock) -> None:
    secret = api.login()
    clock.advance(6 * DAY + 23 * 3600)
    assert api.call("GET", "/api/me", secret=secret).status_code == 200


def test_session_used_every_day_expires_thirty_days_after_login(api: Api, clock: FakeClock) -> None:
    secret = api.login()
    for day in range(1, 30):
        clock.advance(DAY)
        assert api.call("GET", "/api/me", secret=secret).status_code == 200, f"jour {day}"
    clock.advance(DAY + 1)
    assert_error(api.call("GET", "/api/me", secret=secret), 401, "unauthenticated")


def test_an_expired_session_row_is_deleted_when_read(api: Api, clock: FakeClock) -> None:
    secret = api.login()
    assert count(api, "sessions") == 1
    clock.advance(7 * DAY + 1)
    assert api.call("GET", "/api/me", secret=secret).status_code == 401
    assert count(api, "sessions") == 0


def test_last_seen_is_rewritten_only_after_an_hour(api: Api, clock: FakeClock) -> None:
    secret = api.login()
    login_time = clock.now
    clock.advance(30 * 60)
    assert api.call("GET", "/api/me", secret=secret).status_code == 200
    assert datetime.fromisoformat(session_rows(api)[0][3]) == login_time
    clock.advance(31 * 60)
    assert api.call("GET", "/api/me", secret=secret).status_code == 200
    rows = session_rows(api)
    assert datetime.fromisoformat(rows[0][3]) == clock.now
    assert datetime.fromisoformat(rows[0][2]) == login_time


def test_startup_purges_expired_sessions_and_keeps_the_others(
    tmp_path: Path, verifier: FakeVerifier, clock: FakeClock
) -> None:
    with running(tmp_path, verifier, clock=clock) as first:
        old = first.login()
        clock.advance(31 * DAY)
        recent = first.login()
        assert count(first, "sessions") == 2
        assert old != recent
    with running(tmp_path, verifier, clock=clock) as second:
        digests = [row[0] for row in session_rows(second)]
        assert digests == [hashlib.sha256(recent.encode()).hexdigest()]
        assert second.call("GET", "/api/me", secret=recent).status_code == 200


# --- Déconnexion (critère 7) ------------------------------------------------------------------------


def test_logout_deletes_the_session_and_clears_the_cookie(api: Api) -> None:
    secret = api.login()
    response = api.call("DELETE", "/api/session", secret=secret)
    assert response.status_code == 204
    headers = response.headers.get_list("set-cookie")
    assert len(headers) == 1
    name, value, attributes = parse_set_cookie(headers[0])
    assert (name, value) == (COOKIE_NAME, "")
    assert attributes["max-age"] == "0"
    assert "secure" in attributes
    assert attributes["path"] == "/"
    assert count(api, "sessions") == 0
    assert_error(api.call("GET", "/api/me", secret=secret), 401, "unauthenticated")


def test_logout_without_session_is_refused(api: Api) -> None:
    assert_error(api.call("DELETE", "/api/session"), 401, "unauthenticated")


# --- Origin (critère 8) -----------------------------------------------------------------------------

BAD_ORIGINS = [
    pytest.param(None, id="absente"),
    pytest.param("https://evil.example.org", id="autre-site"),
    pytest.param(f"http://{DOMAIN}", id="http"),
    pytest.param(f"https://sub.{DOMAIN}", id="sous-domaine"),
    pytest.param(f"https://{DOMAIN}.evil.org", id="suffixe"),
    pytest.param(f"https://{DOMAIN}/", id="barre-finale"),
    pytest.param("null", id="null"),
    pytest.param([ORIGIN, "https://evil.example.org"], id="deux-en-tetes"),
]


@pytest.mark.parametrize("origin", BAD_ORIGINS)
def test_login_with_a_wrong_origin_is_refused_before_the_token_is_read(
    api: Api, verifier: FakeVerifier, origin: Any
) -> None:
    response = api.call("POST", "/api/session", json={"id_token": ADMIN_TOKEN}, origin=origin)
    assert_error(response, 403, "forbidden")
    assert response.headers.get_list("set-cookie") == []
    assert verifier.calls == []
    assert count(api, "sessions") == 0
    assert api.rows("SELECT uid FROM users WHERE role = 'admin'") == [(None,)]


WRITES = [
    pytest.param("DELETE", "/api/session", id="delete-session"),
    pytest.param("POST", "/api/cards", id="post-cards"),
    pytest.param("PATCH", "/api/cards/1", id="patch-card"),
    pytest.param("POST", "/api/cards/1/move", id="move-card"),
    pytest.param("DELETE", "/api/cards/1", id="delete-card"),
]


@pytest.mark.parametrize(("method", "path"), WRITES)
@pytest.mark.parametrize("origin", BAD_ORIGINS)
def test_write_with_a_wrong_origin_is_refused_even_with_a_valid_session(
    api: Api, method: str, path: str, origin: Any
) -> None:
    secret = api.login()
    response = api.call(method, path, secret=secret, origin=origin, json={})
    assert_error(response, 403, "forbidden")
    assert count(api, "sessions") == 1
    assert api.call("GET", "/api/me", secret=secret).status_code == 200


@pytest.mark.parametrize(("method", "path"), WRITES)
def test_write_with_a_wrong_origin_is_refused_before_the_session_is_checked(
    api: Api, method: str, path: str
) -> None:
    response = api.call(method, path, origin="https://evil.example.org", json={})
    assert_error(response, 403, "forbidden")


def test_a_read_needs_no_origin(api: Api) -> None:
    secret = api.login()
    assert api.call("GET", "/api/me", secret=secret, origin=None).status_code == 200


def test_every_write_is_refused_when_the_domain_is_not_configured(
    tmp_path: Path, verifier: FakeVerifier
) -> None:
    with running(tmp_path, verifier, DOMAIN="") as api:
        for origin in (ORIGIN, "https://", "https://evil.example.org"):
            response = api.call("POST", "/api/session", json={"id_token": ADMIN_TOKEN}, origin=origin)
            assert_error(response, 403, "forbidden")
        assert count(api, "sessions") == 0


# --- Gardien : 401 et confusion des modes (critère 9) -----------------------------------------------


def test_me_without_cookie_answers_401(api: Api) -> None:
    assert_error(api.call("GET", "/api/me"), 401, "unauthenticated")


def test_me_with_an_unknown_cookie_answers_401(api: Api) -> None:
    api.login()
    assert_error(api.call("GET", "/api/me", secret="x" * 43), 401, "unauthenticated")


def test_a_valid_bearer_token_on_api_answers_401(api: Api) -> None:
    assert_error(api.call("GET", "/api/me", bearer=MCP_TOKEN), 401, "unauthenticated")


def test_two_session_cookies_answer_401(api: Api) -> None:
    secret = api.login()
    both = f"{COOKIE_NAME}={secret}; {COOKIE_NAME}={secret}"
    assert_error(api.call("GET", "/api/me", cookie_header=both), 401, "unauthenticated")


def test_an_oversized_session_cookie_answers_401(api: Api) -> None:
    api.login()
    assert_error(api.call("GET", "/api/me", secret="a" * 101), 401, "unauthenticated")


def test_the_session_cookie_does_not_open_mcp(api: Api) -> None:
    secret = api.login()
    body = json.dumps({"jsonrpc": "2.0", "id": 1, "method": "tools/list", "params": {}})
    base = {"Content-Type": "application/json", "Accept": "application/json, text/event-stream"}
    with_bearer = api.client.post(
        "/mcp", content=body, headers={**base, "Authorization": f"Bearer {MCP_TOKEN}"}
    )
    assert with_bearer.status_code == 200
    with_cookie = api.client.post(
        "/mcp", content=body, headers={**base, "Cookie": f"{COOKIE_NAME}={secret}"}
    )
    assert with_cookie.status_code == 401


def test_the_session_cookie_does_not_open_the_bearer_deliverable_route(api: Api) -> None:
    secret = api.login()
    with_bearer = api.client.get(
        "/cards/1/deliverable", headers={"Authorization": f"Bearer {MCP_TOKEN}"}
    )
    assert with_bearer.status_code == 404
    with_cookie = api.client.get("/cards/1/deliverable", headers={"Cookie": f"{COOKIE_NAME}={secret}"})
    assert with_cookie.status_code == 401


# --- GET /api/me et forme des réponses (critère 10, contrat d'erreurs) ---------------------------


def test_me_returns_the_address_and_the_role_of_the_session_account(api: Api) -> None:
    secret = api.login()
    response = api.call("GET", "/api/me", secret=secret)
    assert response.status_code == 200
    assert response.json() == {"email": ADMIN_EMAIL, "role": "admin"}


def test_json_responses_are_not_cacheable_and_not_sniffable(api: Api) -> None:
    secret = api.login()
    for response in (api.call("GET", "/api/me", secret=secret), api.call("GET", "/api/me")):
        assert response.headers["cache-control"] == "no-store"
        assert response.headers["x-content-type-options"] == "nosniff"


@pytest.mark.parametrize(
    "content",
    [
        pytest.param(b"pas du json", id="json-invalide"),
        pytest.param(b"[]", id="pas-un-objet"),
        pytest.param(b"{}", id="id-token-absent"),
        pytest.param(json.dumps({"id_token": 5}).encode(), id="id-token-numerique"),
        pytest.param(json.dumps({"id_token": ADMIN_TOKEN, "extra": 1}).encode(), id="cle-inconnue"),
        pytest.param(json.dumps({"id_token": ADMIN_TOKEN, "owner_id": 1}).encode(), id="champ-identite"),
    ],
)
def test_login_body_must_be_an_object_with_the_token_only(api: Api, content: bytes) -> None:
    response = api.call("POST", "/api/session", content=content)
    assert_error(response, 422, "invalid_input")
    assert count(api, "sessions") == 0


def test_an_oversized_body_answers_413(api: Api) -> None:
    response = api.call("POST", "/api/session", content=b'{"id_token": "' + b"a" * 300_000 + b'"}')
    assert_error(response, 413, "payload_too_large")
    assert count(api, "sessions") == 0


def test_an_unknown_api_route_answers_404_with_a_session_and_401_without(api: Api) -> None:
    secret = api.login()
    assert_error(api.call("GET", "/api/inexistante", secret=secret), 404, "not_found")
    assert_error(api.call("GET", "/api/inexistante"), 401, "unauthenticated")


def test_a_method_not_planned_answers_405(api: Api) -> None:
    secret = api.login()
    assert_error(api.call("GET", "/api/session", secret=secret), 405, "method_not_allowed")
