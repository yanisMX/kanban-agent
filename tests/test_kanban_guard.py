"""Ticket 01 : le gardien seul (seam 1) et la lecture des jetons, sans MCP."""

import asyncio
import json
from collections.abc import Mapping
from typing import Any

import pytest
from starlette.types import Message, Receive, Scope, Send

from app.kanban.guard import BearerGuard, TokenConfigError, actor_of, load_tokens
from app.kanban.model import Actor

ACTORS: tuple[Actor, ...] = ("user",)
TOKENS: dict[Actor, str] = {"user": "u" * 16 + "-user-token-" + "1" * 16}
VARIABLES: dict[Actor, str] = {"user": "KANBAN_TOKEN_USER"}
RETIRED = {
    "KANBAN_TOKEN_TRIAGE": "t" * 16 + "-triage-token-" + "2" * 16,
    "KANBAN_TOKEN_WORKER": "w" * 16 + "-worker-token-" + "3" * 16,
    "KANBAN_TOKEN_REVIEWER": "r" * 16 + "-reviewer-token-" + "4" * 16,
    "AGENT_TOKEN": "a" * 16 + "-api-token-" + "9" * 16,
}
REFUSAL_BODY = {"detail": "Jeton manquant ou invalide."}


class RecordingApp:
    """Application factice : note ses appels et renvoie l'acteur reçu en JSON."""

    def __init__(self) -> None:
        self.scopes: list[Scope] = []

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        self.scopes.append(scope)
        if scope["type"] != "http":
            return
        body = json.dumps({"actor": actor_of(scope)}).encode()
        await send(
            {
                "type": "http.response.start",
                "status": 200,
                "headers": [(b"content-type", b"application/json")],
            }
        )
        await send({"type": "http.response.body", "body": body})


def http_scope(
    headers: list[tuple[bytes, bytes]], client: tuple[str, int] = ("203.0.113.9", 4242)
) -> Scope:
    return {
        "type": "http",
        "asgi": {"version": "3.0"},
        "http_version": "1.1",
        "method": "POST",
        "scheme": "http",
        "path": "/mcp",
        "raw_path": b"/mcp",
        "query_string": b"",
        "headers": headers,
        "client": client,
        "server": ("testserver", 80),
    }


async def drive(guard: BearerGuard, scope: Scope) -> list[Message]:
    sent: list[Message] = []

    async def receive() -> Message:
        return {"type": "http.request", "body": b"", "more_body": False}

    async def send(message: Message) -> None:
        sent.append(message)

    await guard(scope, receive, send)
    return sent


def call(guard: BearerGuard, scope: Scope) -> tuple[int, dict[bytes, bytes], bytes]:
    sent = asyncio.run(drive(guard, scope))
    starts = [m for m in sent if m["type"] == "http.response.start"]
    if len(starts) != 1:
        raise AssertionError(f"le gardien devait répondre une fois, messages : {sent!r}")
    body = b"".join(m.get("body", b"") for m in sent if m["type"] == "http.response.body")
    headers = {name.lower(): value for name, value in starts[0]["headers"]}
    return starts[0]["status"], headers, body


def bearer(token: str) -> list[tuple[bytes, bytes]]:
    return [(b"authorization", f"Bearer {token}".encode())]


def make_guard() -> tuple[BearerGuard, RecordingApp]:
    app = RecordingApp()
    return BearerGuard(app, TOKENS), app


def assert_refused(headers: list[tuple[bytes, bytes]], client: tuple[str, int] | None = None) -> bytes:
    guard, app = make_guard()
    scope = http_scope(headers) if client is None else http_scope(headers, client)
    status, response_headers, body = call(guard, scope)
    assert status == 401
    assert response_headers.get(b"www-authenticate") == b"Bearer"
    assert response_headers.get(b"content-type", b"").startswith(b"application/json")
    assert json.loads(body) == REFUSAL_BODY
    assert app.scopes == []
    return body


def valid_env() -> dict[str, str]:
    """Jeton user plus les anciens jetons, encore présents dans un .env non nettoyé."""
    return {**{VARIABLES[actor]: TOKENS[actor] for actor in ACTORS}, **RETIRED}


def loaded(env: Mapping[str, str]) -> dict[Actor, str]:
    try:
        return load_tokens(env)
    except TokenConfigError as error:
        raise AssertionError(f"load_tokens refuse une configuration valide : {error}") from None


def refusal_message(env: Mapping[str, str]) -> str:
    try:
        load_tokens(env)
    except TokenConfigError as error:
        return str(error)
    raise AssertionError("load_tokens devait refuser cette configuration")


def assert_no_value_leaks(message: str, env: Mapping[str, str]) -> None:
    for value in env.values():
        if value:
            assert value not in message


# --- Le gardien : refus -------------------------------------------------------------


def test_missing_authorization_header_is_refused() -> None:
    assert_refused([])


def test_unknown_token_is_refused() -> None:
    assert_refused(bearer("x" * 40))


def test_basic_scheme_is_refused_even_with_a_valid_token() -> None:
    assert_refused([(b"authorization", f"Basic {TOKENS['user']}".encode())])


def test_bearer_without_token_is_refused() -> None:
    assert_refused([(b"authorization", b"Bearer")])
    assert_refused([(b"authorization", b"Bearer ")])


@pytest.mark.factory_green_ok(
    reason="adapté au jeton user seul : la règle vérifiée existe déjà dans le code actuel"
)
def test_two_authorization_headers_are_refused_even_if_both_valid() -> None:
    assert_refused(
        [
            (b"authorization", f"Bearer {TOKENS['user']}".encode()),
            (b"authorization", f"Bearer {TOKENS['user']}".encode()),
        ]
    )


def test_non_ascii_token_is_refused_not_a_server_error() -> None:
    assert_refused([(b"authorization", "Bearer jeton-é-ünïcode-".encode() + b"\xff\xfe")])


def test_token_is_compared_exactly_no_case_folding_no_trailing_space() -> None:
    assert_refused(bearer(TOKENS["user"].upper()))
    assert_refused(bearer(TOKENS["user"] + " "))
    assert_refused(bearer(TOKENS["user"][:-1]))


def test_every_cause_gives_the_same_refusal_body() -> None:
    bodies = {
        assert_refused([]),
        assert_refused(bearer("x" * 40)),
        assert_refused([(b"authorization", b"Basic abc")]),
        assert_refused([(b"authorization", b"Bearer")]),
    }
    assert len(bodies) == 1


def test_request_from_localhost_without_valid_token_is_refused() -> None:
    assert_refused([], client=("127.0.0.1", 5555))
    assert_refused(bearer("x" * 40), client=("127.0.0.1", 5555))
    assert_refused(
        [(b"x-forwarded-for", b"127.0.0.1"), (b"x-real-ip", b"127.0.0.1")], client=("127.0.0.1", 1)
    )


def test_missing_client_in_scope_is_still_refused() -> None:
    guard, app = make_guard()
    scope = http_scope([])
    scope["client"] = None
    status, _, _ = call(guard, scope)
    assert status == 401
    assert app.scopes == []


# --- Le gardien : acceptation -------------------------------------------------------


def test_each_token_gives_its_actor() -> None:
    for actor in ACTORS:
        guard, app = make_guard()
        status, _, body = call(guard, http_scope(bearer(TOKENS[actor])))
        assert status == 200
        assert json.loads(body) == {"actor": actor}
        assert len(app.scopes) == 1


@pytest.mark.factory_green_ok(
    reason="adapté au jeton user seul : la règle vérifiée existe déjà dans le code actuel"
)
def test_bearer_scheme_is_case_insensitive() -> None:
    for scheme in ("bearer", "BEARER", "BeArEr"):
        guard, _ = make_guard()
        headers = [(b"authorization", f"{scheme} {TOKENS['user']}".encode())]
        status, _, body = call(guard, http_scope(headers))
        assert status == 200
        assert json.loads(body) == {"actor": "user"}


@pytest.mark.factory_green_ok(
    reason="adapté au jeton user seul : la règle vérifiée existe déjà dans le code actuel"
)
def test_declared_actor_in_headers_does_not_change_the_actor() -> None:
    guard, _ = make_guard()
    headers = bearer(TOKENS["user"]) + [
        (b"x-actor", b"worker"),
        (b"x-kanban-actor", b"worker"),
        (b"kanban.actor", b"worker"),
    ]
    _, _, body = call(guard, http_scope(headers))
    assert json.loads(body) == {"actor": "user"}


def test_guard_does_not_mutate_the_callers_scope() -> None:
    guard, _ = make_guard()
    scope = http_scope(bearer(TOKENS["user"]))
    call(guard, scope)
    assert actor_of(scope) is None


def test_actor_of_is_none_without_the_guard() -> None:
    assert actor_of(http_scope(bearer(TOKENS["user"]))) is None


# --- Le gardien : autres types de scope ---------------------------------------------


def test_lifespan_scope_is_passed_through() -> None:
    guard, app = make_guard()
    scope: Scope = {"type": "lifespan", "asgi": {"version": "3.0"}}
    asyncio.run(drive(guard, scope))
    assert [s["type"] for s in app.scopes] == ["lifespan"]


def test_websocket_scope_is_refused_and_never_passed() -> None:
    guard, app = make_guard()
    scope = http_scope(bearer(TOKENS["user"]))
    scope["type"] = "websocket"
    sent = asyncio.run(drive(guard, scope))
    assert app.scopes == []
    assert any(m["type"] in ("websocket.close", "websocket.http.response.start") for m in sent)


# --- load_tokens --------------------------------------------------------------------


@pytest.mark.factory_green_ok(
    reason="adapté au jeton user seul : la règle vérifiée existe déjà dans le code actuel"
)
def test_load_tokens_returns_the_user_token_untouched() -> None:
    assert load_tokens(valid_env())["user"] == TOKENS["user"]


@pytest.mark.factory_green_ok(
    reason="adapté au jeton user seul : la règle vérifiée existe déjà dans le code actuel"
)
def test_load_tokens_accepts_exactly_32_characters() -> None:
    env = valid_env()
    env["KANBAN_TOKEN_USER"] = "a" * 32
    assert load_tokens(env)["user"] == "a" * 32


def test_load_tokens_does_not_strip_values() -> None:
    env = valid_env()
    env["KANBAN_TOKEN_USER"] = " " + "k" * 32 + " "
    assert load_tokens(env)["user"] == " " + "k" * 32 + " "


def test_load_tokens_refuses_each_missing_variable_and_names_it() -> None:
    for actor in ACTORS:
        env = valid_env()
        del env[VARIABLES[actor]]
        message = refusal_message(env)
        assert VARIABLES[actor] in message
        assert_no_value_leaks(message, env)


def test_load_tokens_refuses_each_empty_variable_and_names_it() -> None:
    for actor in ACTORS:
        env = valid_env()
        env[VARIABLES[actor]] = ""
        assert VARIABLES[actor] in refusal_message(env)


@pytest.mark.factory_green_ok(
    reason="adapté au jeton user seul : la règle vérifiée existe déjà dans le code actuel"
)
def test_load_tokens_refuses_31_characters_without_leaking_it() -> None:
    env = valid_env()
    env["KANBAN_TOKEN_USER"] = "s" * 31
    message = refusal_message(env)
    assert "KANBAN_TOKEN_USER" in message
    assert_no_value_leaks(message, env)


def test_load_tokens_error_has_no_chained_cause_and_no_env_in_args() -> None:
    env = valid_env()
    env["KANBAN_TOKEN_USER"] = "court"
    captured: Any = None
    try:
        load_tokens(env)
    except TokenConfigError as error:
        captured = error
    if captured is None:
        raise AssertionError("load_tokens devait refuser cette configuration")
    assert captured.__cause__ is None
    assert captured.__suppress_context__ is True
    assert all(not isinstance(arg, Mapping) for arg in captured.args)


# --- Ticket 09 : le jeton user est le seul ------------------------------------------


def test_load_tokens_loads_only_the_user_token_and_ignores_retired_variables() -> None:
    assert loaded(valid_env()) == TOKENS


def test_load_tokens_accepts_the_user_token_alone() -> None:
    assert loaded({"KANBAN_TOKEN_USER": TOKENS["user"]}) == TOKENS


@pytest.mark.factory_green_ok(reason="caractérisation : sans KANBAN_TOKEN_USER le refus existe déjà")
def test_load_tokens_refuses_to_start_without_the_user_token_even_with_retired_ones() -> None:
    message = refusal_message(dict(RETIRED))
    assert "KANBAN_TOKEN_USER" in message
    assert_no_value_leaks(message, RETIRED)


def test_load_tokens_does_not_validate_or_mention_retired_variables() -> None:
    env = {name: "court" for name in RETIRED}
    env["KANBAN_TOKEN_USER"] = "court"
    message = refusal_message(env)
    assert "KANBAN_TOKEN_USER" in message
    for name in RETIRED:
        assert name not in message


def test_a_retired_actor_token_is_refused_by_the_guard_built_from_the_environment() -> None:
    guard = BearerGuard(RecordingApp(), load_tokens(valid_env()))
    for name, token in RETIRED.items():
        status, _, body = call(guard, http_scope(bearer(token)))
        assert status == 401, f"le jeton {name} est encore accepté"
        assert json.loads(body) == REFUSAL_BODY


def test_actor_of_knows_only_the_user() -> None:
    guard = BearerGuard(RecordingApp(), {"triage": TOKENS["user"]})
    _, _, body = call(guard, http_scope(bearer(TOKENS["user"])))
    assert json.loads(body) == {"actor": None}
