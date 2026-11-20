"""Ticket 01 : jetons du tableau distincts de AGENT_TOKEN, gardien qui refuse un jeton vide."""

import pytest
from starlette.types import ASGIApp, Receive, Scope, Send

from app.kanban.guard import BearerGuard, TokenConfigError, load_tokens
from app.kanban.model import Actor
from app.server import create_app

PUBLIC_HOST = "2-29-182-174.sslip.io"
AGENT_TOKEN = "a" * 16 + "-api-token-" + "9" * 16
TOKENS = {
    "KANBAN_TOKEN_USER": "u" * 16 + "-user-token-" + "1" * 16,
    "KANBAN_TOKEN_TRIAGE": "t" * 16 + "-triage-token-" + "2" * 16,
    "KANBAN_TOKEN_WORKER": "w" * 16 + "-worker-token-" + "3" * 16,
    "KANBAN_TOKEN_REVIEWER": "r" * 16 + "-reviewer-token-" + "4" * 16,
}
ACTOR_TOKENS: dict[Actor, str] = {
    "user": TOKENS["KANBAN_TOKEN_USER"],
    "triage": TOKENS["KANBAN_TOKEN_TRIAGE"],
    "worker": TOKENS["KANBAN_TOKEN_WORKER"],
    "reviewer": TOKENS["KANBAN_TOKEN_REVIEWER"],
}
VARIABLES = sorted(TOKENS)


@pytest.fixture(autouse=True)
def agent_token(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("AGENT_TOKEN", AGENT_TOKEN)


def same_as_agent(variable: str) -> dict[str, str]:
    return {**TOKENS, variable: AGENT_TOKEN, "AGENT_TOKEN": AGENT_TOKEN}


def refusal_of_load(env: dict[str, str]) -> str:
    try:
        load_tokens(env)
    except TokenConfigError as error:
        return str(error)
    raise AssertionError("load_tokens aurait dû refuser un jeton égal à AGENT_TOKEN")


def refusal_of_app(env: dict[str, str]) -> str:
    try:
        create_app(env)
    except TokenConfigError as error:
        return str(error)
    raise AssertionError("create_app aurait dû refuser un jeton égal à AGENT_TOKEN")


def assert_no_value(message: str, values: list[str]) -> None:
    for value in values:
        assert value not in message


async def _noop(scope: Scope, receive: Receive, send: Send) -> None:
    return None


@pytest.mark.parametrize("empty_actor", ["user", "triage", "worker", "reviewer"])
def test_guard_refuses_empty_token_for_an_actor(empty_actor: Actor) -> None:
    tokens = {**ACTOR_TOKENS, empty_actor: ""}
    app: ASGIApp = _noop
    try:
        BearerGuard(app, tokens)
    except TokenConfigError as error:
        message = str(error)
    else:
        raise AssertionError("BearerGuard aurait dû refuser un jeton vide")
    assert empty_actor in message
    assert_no_value(message, [v for a, v in ACTOR_TOKENS.items() if a != empty_actor])
