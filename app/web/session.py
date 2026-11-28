"""Gardien de session de l'API web : `Origin` et cookie `__Host-session` (ticket 03)."""

from __future__ import annotations

import json
from typing import Any, Final

from starlette.types import ASGIApp, Receive, Scope, Send

from app.kanban.accounts import Accounts
from app.kanban.model import Account

COOKIE_NAME: Final = "__Host-session"
COOKIE_MAX_AGE: Final = 30 * 24 * 3600
_WRITE_METHODS: Final = frozenset({"POST", "PATCH", "DELETE"})
_ACCOUNT_KEY: Final = "kanban.account"
_SECRET_KEY: Final = "kanban.session_secret"
_SESSION_PATH: Final = "/api/session"
_SECURITY_HEADERS: Final = ((b"cache-control", b"no-store"), (b"x-content-type-options", b"nosniff"))


def json_headers(extra: list[tuple[bytes, bytes]] | None = None) -> list[tuple[bytes, bytes]]:
    return [(b"content-type", b"application/json"), *_SECURITY_HEADERS, *(extra or [])]


async def send_error(send: Send, status: int, error: str, detail: str) -> None:
    """Réponse d'erreur du contrat : `{"error", "detail"}`, ni cache ni détection de type."""
    body = json.dumps({"error": error, "detail": detail}).encode()
    headers = json_headers([(b"content-length", str(len(body)).encode())])
    await send({"type": "http.response.start", "status": status, "headers": headers})
    await send({"type": "http.response.body", "body": body})


def session_cookie(secret: str) -> str:
    """Valeur de `Set-Cookie` : ni `Domain`, `Path=/`, `Secure`, `HttpOnly`, `SameSite=Strict`."""
    return f"{COOKIE_NAME}={secret}; HttpOnly; Max-Age={COOKIE_MAX_AGE}; Path=/; SameSite=Strict; Secure"


def cleared_cookie() -> str:
    return f"{COOKIE_NAME}=; HttpOnly; Max-Age=0; Path=/; SameSite=Strict; Secure"


def account_of(scope: Scope) -> Account | None:
    """Compte de la session, déposé par le gardien ; `None` hors d'une session valide."""
    account: Any = scope.get(_ACCOUNT_KEY)
    return account if isinstance(account, Account) else None


def secret_of(scope: Scope) -> str | None:
    secret: Any = scope.get(_SECRET_KEY)
    return secret if isinstance(secret, str) else None


def _headers(scope: Scope, name: bytes) -> list[str]:
    return [v.decode("latin-1") for k, v in scope["headers"] if k == name]


def _session_cookie_secret(scope: Scope) -> str | None:
    """Valeur du seul cookie `__Host-session` ; plusieurs ou aucun : `None`."""
    found: list[str] = []
    for header in _headers(scope, b"cookie"):
        for part in header.split(";"):
            name, _, value = part.strip().partition("=")
            if name == COOKIE_NAME:
                found.append(value)
    return found[0] if len(found) == 1 else None


class SessionGuard:
    def __init__(self, app: ASGIApp, accounts: Accounts, *, domain: str) -> None:
        self._app = app
        self._accounts = accounts
        self._allowed_origin = f"https://{domain}" if domain else None

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] == "lifespan":
            await self._app(scope, receive, send)
            return
        if scope["type"] == "websocket":
            await send({"type": "websocket.close", "code": 1008})
            return
        if scope["type"] != "http":
            return
        method = scope["method"]
        if method in _WRITE_METHODS and not self._origin_ok(scope):
            await send_error(send, 403, "forbidden", "Origine refusée.")
            return
        if method == "POST" and scope["path"] == _SESSION_PATH:
            await self._app(scope, receive, send)
            return
        secret = _session_cookie_secret(scope)
        account = self._accounts.session_account(secret) if secret is not None else None
        if secret is None or account is None:
            await send_error(send, 401, "unauthenticated", "Session absente ou expirée.")
            return
        scope[_ACCOUNT_KEY] = account
        scope[_SECRET_KEY] = secret
        await self._app(scope, receive, send)

    def _origin_ok(self, scope: Scope) -> bool:
        origins = _headers(scope, b"origin")
        return self._allowed_origin is not None and origins == [self._allowed_origin]
