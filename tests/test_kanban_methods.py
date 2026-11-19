"""Ticket 03 : /mcp n'accepte que POST, après le gardien (seam 1 : create_app(env))."""

import asyncio
import json
from collections.abc import MutableMapping
from pathlib import Path
from typing import Any

import pytest
from starlette.testclient import TestClient

from app.server import create_app

PUBLIC_HOST = "2-29-182-174.sslip.io"
AGENT_TOKEN = "a" * 16 + "-api-token-" + "9" * 16
USER_TOKEN = "u" * 16 + "-user-token-" + "1" * 16
TOKENS = {
    "KANBAN_TOKEN_USER": USER_TOKEN,
    "KANBAN_TOKEN_TRIAGE": "t" * 16 + "-triage-token-" + "2" * 16,
    "KANBAN_TOKEN_WORKER": "w" * 16 + "-worker-token-" + "3" * 16,
    "KANBAN_TOKEN_REVIEWER": "r" * 16 + "-reviewer-token-" + "4" * 16,
}
UNKNOWN_TOKEN = "x" * 16 + "-unknown-token-" + "0" * 16
WAIT_SECONDS = 3.0


@pytest.fixture(autouse=True)
def agent_token(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("AGENT_TOKEN", AGENT_TOKEN)


def make_app(tmp_path: Path) -> Any:
    env = {**TOKENS, "KANBAN_DB": str(tmp_path / "kanban.db"), "DOMAIN": PUBLIC_HOST}
    return create_app(env)


async def first_response(app: Any, method: str, token: str | None) -> tuple[int | None, dict[str, str]]:
    """Statut et en-têtes de la réponse, sans lire le corps : un flux sans fin ne bloque pas."""
    headers = [(b"host", PUBLIC_HOST.encode()), (b"accept", b"application/json, text/event-stream")]
    if token is not None:
        headers.append((b"authorization", f"Bearer {token}".encode()))
    scope = {
        "type": "http",
        "asgi": {"version": "3.0"},
        "http_version": "1.1",
        "method": method,
        "scheme": "https",
        "path": "/mcp",
        "raw_path": b"/mcp",
        "query_string": b"",
        "root_path": "",
        "headers": headers,
        "client": ("127.0.0.1", 50000),
        "server": (PUBLIC_HOST, 443),
    }
    started = asyncio.Event()
    result: dict[str, Any] = {}
    gone = asyncio.Event()

    sent_body = False

    async def receive() -> MutableMapping[str, Any]:
        nonlocal sent_body
        if not sent_body:
            sent_body = True
            return {"type": "http.request", "body": b"", "more_body": False}
        await gone.wait()
        return {"type": "http.disconnect"}

    async def send(message: MutableMapping[str, Any]) -> None:
        if message["type"] == "http.response.start" and not started.is_set():
            result["status"] = message["status"]
            result["headers"] = {k.decode().lower(): v.decode() for k, v in message["headers"]}
            started.set()

    async with app.router.lifespan_context(app):
        task = asyncio.ensure_future(app(scope, receive, send))
        try:
            await asyncio.wait_for(started.wait(), WAIT_SECONDS)
        except TimeoutError:
            return None, {}
        finally:
            gone.set()
            task.cancel()
            await asyncio.gather(task, return_exceptions=True)
    return result["status"], result["headers"]


def respond(tmp_path: Path, method: str, token: str | None) -> tuple[int | None, dict[str, str]]:
    return asyncio.run(first_response(make_app(tmp_path), method, token))


def post(
    tmp_path: Path,
    token: str | None,
    method: str = "tools/list",
    origin: str | None = None,
) -> Any:
    headers = {
        "Host": PUBLIC_HOST,
        "Content-Type": "application/json",
        "Accept": "application/json, text/event-stream",
    }
    if token is not None:
        headers["Authorization"] = f"Bearer {token}"
    if origin is not None:
        headers["Origin"] = origin
    body = {"jsonrpc": "2.0", "id": 1, "method": method, "params": {}}
    with TestClient(make_app(tmp_path)) as client:
        return client.post("/mcp", content=json.dumps(body), headers=headers)


@pytest.mark.parametrize("method", ["GET", "DELETE", "PUT", "PATCH"])
def test_other_methods_get_405_with_allow_post(tmp_path: Path, method: str) -> None:
    status, headers = respond(tmp_path, method, USER_TOKEN)
    if status is None:
        raise AssertionError(f"{method} /mcp n'a pas répondu en {WAIT_SECONDS} s (flux sans fin)")
    assert status == 405, f"{method} /mcp : statut {status}"
    assert headers.get("allow") == "POST"


@pytest.mark.factory_green_ok(
    reason="caractérisation : POST tools/list avec jeton valide répond déjà 200"
)
def test_post_tools_list_with_valid_token_is_200(tmp_path: Path) -> None:
    response = post(tmp_path, USER_TOKEN)
    assert response.status_code == 200
    assert "tools" in response.json()["result"]


@pytest.mark.parametrize("token", [None, UNKNOWN_TOKEN], ids=["no-token", "unknown-token"])
@pytest.mark.parametrize("method", ["GET", "DELETE"])
@pytest.mark.factory_green_ok(reason="caractérisation : le gardien répond déjà 401 à toute méthode")
def test_guard_answers_401_before_method_filter(tmp_path: Path, method: str, token: str | None) -> None:
    status, _ = respond(tmp_path, method, token)
    assert status == 401


@pytest.mark.parametrize("token", [None, UNKNOWN_TOKEN], ids=["no-token", "unknown-token"])
@pytest.mark.factory_green_ok(reason="caractérisation : le gardien répond déjà 401 à POST")
def test_post_without_valid_token_is_401(tmp_path: Path, token: str | None) -> None:
    assert post(tmp_path, token).status_code == 401


@pytest.mark.factory_green_ok(reason="caractérisation : le SDK répond déjà 403 à un Origin inconnu")
def test_post_with_foreign_origin_is_403(tmp_path: Path) -> None:
    assert post(tmp_path, USER_TOKEN, origin="https://evil.example").status_code == 403


@pytest.mark.factory_green_ok(reason="caractérisation : l'Origin du domaine est déjà accepté")
def test_post_with_domain_origin_is_200(tmp_path: Path) -> None:
    assert post(tmp_path, USER_TOKEN, origin=f"https://{PUBLIC_HOST}").status_code == 200
