"""Gardien ASGI : 401 sans jeton d'acteur valide, sinon dépose l'acteur dans le scope."""

from collections.abc import Mapping

from starlette.types import ASGIApp, Receive, Scope, Send

from app.kanban.model import Actor


class TokenConfigError(Exception):
    """Configuration des jetons refusée ; le message nomme les variables, jamais une valeur."""


def load_tokens(env: Mapping[str, str]) -> dict[Actor, str]:
    """Lit et valide les quatre jetons KANBAN_TOKEN_* ; renvoie {acteur: jeton}."""
    raise NotImplementedError


class BearerGuard:
    def __init__(self, app: ASGIApp, tokens: Mapping[Actor, str]) -> None:
        raise NotImplementedError

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        raise NotImplementedError


def actor_of(scope: Scope) -> Actor | None:
    """L'acteur déposé par le gardien dans ce scope, ou None."""
    raise NotImplementedError
