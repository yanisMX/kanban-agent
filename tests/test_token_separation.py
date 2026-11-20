"""Le gardien refuse un jeton vide pour un acteur."""

import pytest
from starlette.types import ASGIApp, Receive, Scope, Send

from app.kanban.guard import BearerGuard, TokenConfigError
from app.kanban.model import Actor

ACTOR_TOKENS: dict[Actor, str] = {
    "user": "u" * 16 + "-user-token-" + "1" * 16,
    "triage": "t" * 16 + "-triage-token-" + "2" * 16,
    "worker": "w" * 16 + "-worker-token-" + "3" * 16,
    "reviewer": "r" * 16 + "-reviewer-token-" + "4" * 16,
}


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
