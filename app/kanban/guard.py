"""Gardien ASGI : 401 sans jeton d'acteur valide, sinon dépose l'acteur dans le scope."""

import hmac
import json
from collections.abc import Mapping
from typing import cast

from starlette.types import ASGIApp, Receive, Scope, Send

from app.kanban.model import Actor

_ACTOR_KEY = "kanban.actor"
_MIN_LENGTH = 32
_VARIABLES: tuple[tuple[Actor, str], ...] = (
    ("user", "KANBAN_TOKEN_USER"),
    ("triage", "KANBAN_TOKEN_TRIAGE"),
    ("worker", "KANBAN_TOKEN_WORKER"),
    ("reviewer", "KANBAN_TOKEN_REVIEWER"),
)
_REFUSAL_BODY = json.dumps({"detail": "Jeton manquant ou invalide."}).encode()


class TokenConfigError(Exception):
    """Configuration des jetons refusée ; le message nomme les variables, jamais une valeur."""


def load_tokens(env: Mapping[str, str]) -> dict[Actor, str]:
    """Lit et valide les quatre jetons KANBAN_TOKEN_* ; renvoie {acteur: jeton}."""
    violations: list[str] = []
    tokens: dict[Actor, str] = {}
    for actor, name in _VARIABLES:
        value = env.get(name, "")
        if not value:
            violations.append(f"{name} manque ou est vide")
        else:
            tokens[actor] = value
            if len(value) < _MIN_LENGTH:
                violations.append(f"{name} fait moins de {_MIN_LENGTH} caractères")
    agent_token = env.get("AGENT_TOKEN", "")
    if agent_token:
        for actor, name in _VARIABLES:
            if tokens.get(actor) == agent_token:
                violations.append(f"{name} a la même valeur que AGENT_TOKEN")
    seen: dict[str, list[str]] = {}
    for actor, name in _VARIABLES:
        if actor in tokens:
            seen.setdefault(tokens[actor], []).append(name)
    for names in seen.values():
        if len(names) > 1:
            violations.append(" et ".join(names) + " ont la même valeur")
    if violations:
        raise TokenConfigError(
            "Configuration des jetons refusée : " + " ; ".join(violations) + "."
        ) from None
    return tokens


class BearerGuard:
    def __init__(self, app: ASGIApp, tokens: Mapping[Actor, str]) -> None:
        empty = [actor for actor, token in tokens.items() if not token]
        if empty:
            raise TokenConfigError(
                "Configuration des jetons refusée : jeton vide pour l'acteur " + ", ".join(empty) + "."
            ) from None
        self._app = app
        self._tokens = [(actor, token.encode()) for actor, token in tokens.items()]

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        kind = scope["type"]
        if kind == "lifespan":
            await self._app(scope, receive, send)
            return
        if kind != "http":
            if kind == "websocket":
                await send({"type": "websocket.close", "code": 1008})
            return
        actor = self._actor(scope)
        if actor is None:
            await send(
                {
                    "type": "http.response.start",
                    "status": 401,
                    "headers": [
                        (b"content-type", b"application/json"),
                        (b"www-authenticate", b"Bearer"),
                        (b"content-length", str(len(_REFUSAL_BODY)).encode()),
                    ],
                }
            )
            await send({"type": "http.response.body", "body": _REFUSAL_BODY})
            return
        await self._app({**scope, _ACTOR_KEY: actor}, receive, send)

    def _actor(self, scope: Scope) -> Actor | None:
        values = [v for name, v in scope.get("headers", []) if name.lower() == b"authorization"]
        if len(values) != 1:
            return None
        scheme, separator, received = values[0].partition(b" ")
        if not separator or scheme.lower() != b"bearer":
            return None
        found: Actor | None = None
        for actor, expected in self._tokens:
            if hmac.compare_digest(received, expected):
                found = actor
        return found


def actor_of(scope: Scope) -> Actor | None:
    """L'acteur déposé par le gardien dans ce scope, ou None."""
    value = scope.get(_ACTOR_KEY)
    return cast(Actor, value) if value in {a for a, _ in _VARIABLES} else None
