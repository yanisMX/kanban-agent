"""Ticket 02 : le tableau en MCP HTTP (seam 2), requêtes JSON-RPC brutes avec lifespan."""

import asyncio
import json
from pathlib import Path
from typing import Any

import pytest
from starlette.testclient import TestClient

from app.kanban.guard import TokenConfigError
from app.kanban.http_app import create_kanban_app
from app.kanban.mcp_server import create_server
from app.kanban.sqlite_store import open_board

PUBLIC_HOST = "2-29-182-174.sslip.io"
LOCAL_HOST = "127.0.0.1:8000"
TOKENS = {
    "KANBAN_TOKEN_USER": "u" * 16 + "-user-token-" + "1" * 16,
    "KANBAN_TOKEN_TRIAGE": "t" * 16 + "-triage-token-" + "2" * 16,
    "KANBAN_TOKEN_WORKER": "w" * 16 + "-worker-token-" + "3" * 16,
    "KANBAN_TOKEN_REVIEWER": "r" * 16 + "-reviewer-token-" + "4" * 16,
}
PARAMS = {
    "task_type": "benchmark",
    "subject": "Hébergeurs VPS européens",
    "goal": "Choisir un hébergeur",
    "audience": "Équipe technique",
    "depth": "summary",
    "output_format": "pdf",
}
SIX_TOOLS = {"list_cards", "get_card", "create_card", "update_card", "move_card", "add_comment"}


def http_env(tmp_path: Path, domain: str | None = PUBLIC_HOST) -> dict[str, str]:
    env = {**TOKENS, "KANBAN_DB": str(tmp_path / "kanban.db")}
    if domain is not None:
        env["DOMAIN"] = domain
    return env


def seed_card(db: Path) -> int:
    board = open_board(db)
    card = board.create_card(
        "user",
        {"role": "report", "title": "Carte", "description": "D", "params": PARAMS},
        owner=board.accounts.admin().id,
    )
    board.close()
    return card.id


def rpc(
    client: TestClient,
    method: str,
    params: dict[str, Any] | None = None,
    *,
    token: str | None = TOKENS["KANBAN_TOKEN_USER"],
    host: str = PUBLIC_HOST,
) -> Any:
    headers = {
        "Host": host,
        "Content-Type": "application/json",
        "Accept": "application/json, text/event-stream",
    }
    if token is not None:
        headers["Authorization"] = f"Bearer {token}"
    body = {"jsonrpc": "2.0", "id": 1, "method": method, "params": params or {}}
    return client.post("/mcp", content=json.dumps(body), headers=headers)


def call_tool(client: TestClient, name: str, arguments: dict[str, Any], token: str) -> Any:
    return rpc(client, "tools/call", {"name": name, "arguments": arguments}, token=token)


def tool_text(response: Any) -> str:
    return str(response.json()["result"]["content"][0]["text"])


def comment_author(response: Any) -> str:
    result = response.json()["result"]
    assert not result.get("isError")
    data = result.get("structuredContent") or json.loads(result["content"][0]["text"])
    return str(data["author"])


def test_tools_list_matches_stdio_names_and_descriptions(tmp_path: Path) -> None:
    stdio = asyncio.run(
        create_server({"KANBAN_ACTOR": "user", "KANBAN_DB": str(tmp_path / "s.db")}).list_tools()
    )
    with TestClient(create_kanban_app(http_env(tmp_path))) as client:
        response = rpc(client, "tools/list")
    assert response.status_code == 200
    tools = {tool["name"]: tool["description"] for tool in response.json()["result"]["tools"]}
    assert set(tools) == SIX_TOOLS
    for tool in stdio:
        if tool.name != "add_comment":
            assert tools[tool.name] == tool.description
    assert "signé de l'identité de l'appelant" in tools["add_comment"]


@pytest.mark.factory_green_ok(
    reason="adapté au jeton user seul : la règle vérifiée existe déjà dans le code actuel"
)
def test_comment_is_signed_by_the_actor_of_the_token(tmp_path: Path) -> None:
    card_id = seed_card(tmp_path / "kanban.db")
    with TestClient(create_kanban_app(http_env(tmp_path))) as client:
        response = call_tool(
            client, "add_comment", {"id": card_id, "body": "Fait"}, TOKENS["KANBAN_TOKEN_USER"]
        )
    assert response.status_code == 200
    assert comment_author(response) == "user"


@pytest.mark.factory_green_ok(
    reason="adapté au jeton user seul : la règle vérifiée existe déjà dans le code actuel"
)
def test_two_successive_requests_are_both_signed_user(tmp_path: Path) -> None:
    card_id = seed_card(tmp_path / "kanban.db")
    with TestClient(create_kanban_app(http_env(tmp_path))) as client:
        first = call_tool(
            client, "add_comment", {"id": card_id, "body": "Un"}, TOKENS["KANBAN_TOKEN_USER"]
        )
        second = call_tool(
            client, "add_comment", {"id": card_id, "body": "Deux"}, TOKENS["KANBAN_TOKEN_USER"]
        )
    assert [comment_author(first), comment_author(second)] == ["user", "user"]
    board = open_board(tmp_path / "kanban.db")
    comments = board.get_card("user", card_id, owner=board.accounts.admin().id).comments
    board.close()
    assert [(c.author, c.body) for c in comments] == [("user", "Un"), ("user", "Deux")]


def test_request_without_token_is_refused_by_the_exposed_app(tmp_path: Path) -> None:
    with TestClient(create_kanban_app(http_env(tmp_path))) as client:
        response = rpc(client, "tools/list", token=None)
    assert response.status_code == 401


def test_forbidden_move_is_a_tool_error_with_the_stdio_message(tmp_path: Path) -> None:
    card_id = seed_card(tmp_path / "kanban.db")
    stdio_message = ""
    stdio = create_server({"KANBAN_ACTOR": "user", "KANBAN_DB": str(tmp_path / "kanban.db")})
    try:
        asyncio.run(stdio.call_tool("move_card", {"id": card_id, "status": "done"}))
    except Exception as exc:
        stdio_message = str(exc)
    assert "in_progress" in stdio_message
    with TestClient(create_kanban_app(http_env(tmp_path))) as client:
        response = call_tool(
            client, "move_card", {"id": card_id, "status": "done"}, TOKENS["KANBAN_TOKEN_USER"]
        )
    assert response.json()["result"]["isError"] is True
    text = tool_text(response)
    assert "in_progress" in text
    assert stdio_message in text or text in stdio_message


def test_public_host_is_accepted(tmp_path: Path) -> None:
    with TestClient(create_kanban_app(http_env(tmp_path))) as client:
        response = rpc(client, "tools/list", host=PUBLIC_HOST)
    assert response.status_code == 200


def test_local_host_is_accepted(tmp_path: Path) -> None:
    with TestClient(create_kanban_app(http_env(tmp_path))) as client:
        response = rpc(client, "tools/list", host=LOCAL_HOST)
    assert response.status_code == 200


def test_any_other_host_is_refused(tmp_path: Path) -> None:
    with TestClient(create_kanban_app(http_env(tmp_path))) as client:
        statuses = [
            rpc(client, "tools/list", host=host).status_code
            for host in ("evil.example", "localhost:8000", "testserver")
        ]
    assert statuses == [421, 421, 421]


def test_without_domain_only_the_local_host_is_accepted(tmp_path: Path) -> None:
    with TestClient(create_kanban_app(http_env(tmp_path, domain=None))) as client:
        local = rpc(client, "tools/list", host=LOCAL_HOST).status_code
        public = rpc(client, "tools/list", host=PUBLIC_HOST).status_code
    assert (local, public) == (200, 421)


@pytest.mark.factory_green_ok(reason="ajout mécanique de owner=, attente inchangée")
def test_interrupted_run_is_failed_after_startup(tmp_path: Path) -> None:
    db = tmp_path / "kanban.db"
    card_id = seed_card(db)
    board = open_board(db)
    board.start_run("worker", card_id, "work")
    board.close()
    with TestClient(create_kanban_app(http_env(tmp_path))):
        pass
    board = open_board(db)
    card = board.get_card("user", card_id, owner=board.accounts.admin().id)
    board.close()
    assert card.failed is True
    assert card.failure_reason == "interrupted"


@pytest.mark.factory_green_ok(
    reason="adapté au jeton user seul : la règle vérifiée existe déjà dans le code actuel"
)
def test_invalid_tokens_refuse_construction_before_opening_the_database(tmp_path: Path) -> None:
    env = http_env(tmp_path)
    env["KANBAN_TOKEN_USER"] = "trop-court"
    try:
        create_kanban_app(env)
    except TokenConfigError as exc:
        assert "KANBAN_TOKEN_USER" in str(exc)
        assert not (tmp_path / "kanban.db").exists()
        return
    raise AssertionError("la configuration invalide aurait dû être refusée")
