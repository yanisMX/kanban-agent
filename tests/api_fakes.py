"""Aides de test de l'API web : faux vérificateur d'identité, application composée, client `/api`.

Seam principal des comptes : `create_app(env, runner=, clock=, verifier=)` appelé par un client ASGI en
HTTPS. Le faux vérificateur remplace Firebase ; l'horloge est injectée.
"""

from __future__ import annotations

import inspect
import sqlite3
from collections.abc import Iterator, Mapping
from contextlib import contextmanager
from pathlib import Path
from typing import Any

from orchestrator_fakes import FakeClock, FakeRunner
from starlette.applications import Starlette
from starlette.testclient import TestClient

from app.identity.ports import IdentityError
from app.kanban.model import VerifiedIdentity
from app.server import create_app

DOMAIN = "2-29-182-174.sslip.io"
ORIGIN = f"https://{DOMAIN}"
MCP_TOKEN = "u" * 16 + "-user-token-" + "1" * 16
ADMIN_EMAIL = "admin@example.org"
ADMIN_UID = "uid-admin"
ADMIN_TOKEN = "firebase-token-admin"
COOKIE_NAME = "__Host-session"
UNSET: Any = object()


class FakeVerifier:
    """Associe un jeton de test à une identité vérifiée, ou à l'exception à lever."""

    def __init__(self) -> None:
        self.outcomes: dict[str, VerifiedIdentity | Exception] = {}
        self.calls: list[str] = []

    def accept(self, token: str, *, uid: str, email: str, verified: bool = True) -> None:
        self.outcomes[token] = VerifiedIdentity(uid=uid, email=email, email_verified=verified)

    def fail(self, token: str, error: Exception) -> None:
        self.outcomes[token] = error

    async def verify(self, id_token: str) -> VerifiedIdentity:
        self.calls.append(id_token)
        outcome = self.outcomes.get(id_token)
        if outcome is None:
            raise IdentityError("Jeton d'identité invalide.")
        if isinstance(outcome, Exception):
            raise outcome
        return outcome


def server_env(tmp_path: Path, **changes: str) -> dict[str, str]:
    env = {
        "KANBAN_TOKEN_USER": MCP_TOKEN,
        "KANBAN_DB": str(tmp_path / "kanban.db"),
        "WORK_ROOT": str(tmp_path / "work"),
        "DOMAIN": DOMAIN,
        "ADMIN_EMAIL": ADMIN_EMAIL,
        "FIREBASE_PROJECT_ID": "kanban-test",
        "FIREBASE_API_KEY": "cle-firebase-de-test",
    }
    env.update(changes)
    return env


def build_app(
    env: Mapping[str, str], verifier: FakeVerifier, clock: FakeClock | None = None
) -> Starlette:
    kwargs: dict[str, Any] = {"runner": FakeRunner(), "clock": clock, "verifier": verifier}
    if "verifier" not in inspect.signature(create_app).parameters:
        # Avant le ticket 03, `create_app` ignore le vérificateur : la connexion échoue ensuite
        # sur une assertion de statut, pas sur une erreur d'argument.
        del kwargs["verifier"]
    return create_app(env, **kwargs)


def parse_set_cookie(header: str) -> tuple[str, str, dict[str, str]]:
    """Nom, valeur et attributs (clés en minuscules, drapeaux à valeur vide) d'un `Set-Cookie`."""
    parts = [part.strip() for part in header.split(";")]
    name, _, value = parts[0].partition("=")
    attributes: dict[str, str] = {}
    for part in parts[1:]:
        key, _, attribute = part.partition("=")
        attributes[key.strip().lower()] = attribute.strip()
    return name, value, attributes


def session_secret(response: Any) -> str:
    """Valeur du cookie de session posé par la réponse ; échoue sur une assertion s'il manque."""
    cookies = [parse_set_cookie(h) for h in response.headers.get_list("set-cookie")]
    values = [value for name, value, _ in cookies if name == COOKIE_NAME]
    assert len(values) == 1, f"cookie {COOKIE_NAME} attendu une fois : {cookies}"
    return values[0]


class Api:
    """Client de `/api` : cookie et `Origin` explicites, jamais le pot à cookies du client."""

    def __init__(self, client: TestClient, database: Path) -> None:
        self.client = client
        self.database = database

    def call(
        self,
        method: str,
        path: str,
        *,
        secret: str | None = None,
        origin: Any = ORIGIN,
        bearer: str | None = None,
        json: Any = UNSET,
        content: bytes | None = None,
        cookie_header: str | None = None,
    ) -> Any:
        headers: list[tuple[str, str]] = []
        if origin is not None:
            origins = origin if isinstance(origin, list) else [origin]
            headers.extend(("Origin", value) for value in origins)
        if cookie_header is not None:
            headers.append(("Cookie", cookie_header))
        elif secret is not None:
            headers.append(("Cookie", f"{COOKIE_NAME}={secret}"))
        if bearer is not None:
            headers.append(("Authorization", f"Bearer {bearer}"))
        kwargs: dict[str, Any] = {"headers": headers}
        if json is not UNSET:
            kwargs["json"] = json
        if content is not None:
            kwargs["content"] = content
        response = self.client.request(method, path, **kwargs)
        self.client.cookies.clear()
        return response

    def login(self, token: str = ADMIN_TOKEN, *, cookie: str | None = None) -> str:
        response = self.call("POST", "/api/session", json={"id_token": token}, secret=cookie)
        assert response.status_code == 200, f"connexion refusée : {response.status_code} {response.text}"
        return session_secret(response)

    def rows(self, sql: str, params: tuple[Any, ...] = ()) -> list[tuple[Any, ...]]:
        connection = sqlite3.connect(self.database)
        try:
            return connection.execute(sql, params).fetchall()
        finally:
            connection.close()

    def database_bytes(self) -> bytes:
        """Tout ce que la base a écrit sur le disque : fichier, journal WAL et mémoire partagée."""
        chunks = []
        for suffix in ("", "-wal", "-shm"):
            path = Path(f"{self.database}{suffix}")
            if path.exists():
                chunks.append(path.read_bytes())
        return b"".join(chunks)


@contextmanager
def running(
    tmp_path: Path, verifier: FakeVerifier, *, clock: FakeClock | None = None, **env_changes: str
) -> Iterator[Api]:
    app = build_app(server_env(tmp_path, **env_changes), verifier, clock)
    with TestClient(app, base_url=ORIGIN, raise_server_exceptions=False) as client:
        yield Api(client, tmp_path / "kanban.db")
