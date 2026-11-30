"""Ticket 04 : une erreur imprévue d'un outil MCP est générique, son détail part dans les logs."""

import asyncio
import json
import logging
import sqlite3
from pathlib import Path
from typing import Any

import pytest
from mcp.server.mcpserver import Context
from starlette.testclient import TestClient

from app.kanban.http_app import create_kanban_app
from app.kanban.mcp_server import build_server, create_server
from app.kanban.sqlite_store import open_board

LOGGER = "app.kanban.mcp_server"
SECRET = "/srv/secret.db SELECT * FROM cards"
PUBLIC_HOST = "2-29-182-174.sslip.io"
USER_TOKEN = "u" * 16 + "-user-token-" + "1" * 16
TOKENS = {
    "KANBAN_TOKEN_USER": USER_TOKEN,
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
TOOL_CALLS: dict[str, dict[str, Any]] = {
    "list_cards": {},
    "get_card": {"id": 1},
    "create_card": {"role": "report", "title": "T", "description": "D", "params": PARAMS},
    "update_card": {"id": 1, "changes": {"title": "N"}},
    "move_card": {"id": 1, "status": "in_progress"},
    "add_comment": {"id": 1, "body": "Bonjour"},
}


def explode(_ctx: Context) -> str:
    raise RuntimeError(SECRET)


def seed_unreadable_card(database: Path) -> int:
    board = open_board(database)
    card = board.create_card(
        "user",
        {"role": "report", "title": "Carte", "description": "D", "params": PARAMS},
        owner=board.accounts.admin().id,
    )
    board.close()
    connection = sqlite3.connect(database)
    connection.execute("UPDATE cards SET created_at = ? WHERE id = ?", ("pas une date", card.id))
    connection.commit()
    connection.close()
    return card.id


def tool_error_message(server: Any, name: str, arguments: dict[str, Any]) -> str:
    try:
        asyncio.run(server.call_tool(name, arguments))
    except Exception as exc:
        return str(exc)
    raise AssertionError(f"{name} aurait dû renvoyer une erreur d'outil")


def generic(name: str) -> str:
    return f"Error executing tool {name}: Erreur interne du serveur."


@pytest.mark.parametrize("name", sorted(TOOL_CALLS))
def test_unexpected_error_gives_the_generic_message(name: str) -> None:
    server = build_server(open_board(":memory:"), explode)
    assert tool_error_message(server, name, TOOL_CALLS[name]) == generic(name)


def test_unexpected_error_logs_type_and_stack_at_error_level(caplog: pytest.LogCaptureFixture) -> None:
    server = build_server(open_board(":memory:"), explode)
    with caplog.at_level(logging.DEBUG):
        tool_error_message(server, "get_card", {"id": 1})
    records = [r for r in caplog.records if r.name == LOGGER and r.levelno == logging.ERROR]
    assert len(records) >= 1
    exc_info = records[0].exc_info
    assert exc_info is not None
    assert exc_info[0] is RuntimeError
    assert exc_info[2] is not None
    assert exc_info[2].tb_frame is not None


def test_stdio_real_failure_is_generic(tmp_path: Path) -> None:
    database = tmp_path / "kanban.db"
    card_id = seed_unreadable_card(database)
    server = create_server({"KANBAN_ACTOR": "user", "KANBAN_DB": str(database)})
    message = tool_error_message(server, "get_card", {"id": card_id})
    assert message == generic("get_card")
    assert "pas une date" not in message
    assert "ValueError" not in message
    assert "isoformat" not in message


def test_http_real_failure_is_generic(tmp_path: Path) -> None:
    database = tmp_path / "kanban.db"
    card_id = seed_unreadable_card(database)
    env = {**TOKENS, "KANBAN_DB": str(database), "DOMAIN": PUBLIC_HOST}
    body = {
        "jsonrpc": "2.0",
        "id": 1,
        "method": "tools/call",
        "params": {"name": "get_card", "arguments": {"id": card_id}},
    }
    headers = {
        "Host": PUBLIC_HOST,
        "Content-Type": "application/json",
        "Accept": "application/json, text/event-stream",
        "Authorization": f"Bearer {USER_TOKEN}",
    }
    with TestClient(create_kanban_app(env)) as client:
        response = client.post("/mcp", content=json.dumps(body), headers=headers)
    result = response.json()["result"]
    assert result["isError"] is True
    text = str(result["content"][0]["text"])
    assert text == generic("get_card")
    assert "pas une date" not in text
    assert "ValueError" not in text


@pytest.mark.factory_green_ok(
    reason="caractérisation : le SDK 2.3 masque déjà texte et type de l'exception"
)
def test_unexpected_error_text_has_neither_message_nor_type() -> None:
    server = build_server(open_board(":memory:"), explode)
    message = tool_error_message(server, "list_cards", {})
    assert "secret" not in message
    assert "SELECT" not in message
    assert "RuntimeError" not in message


@pytest.mark.factory_green_ok(
    reason="caractérisation : un refus métier garde son texte et ne journalise rien"
)
def test_business_refusal_keeps_its_text_and_logs_no_error(caplog: pytest.LogCaptureFixture) -> None:
    server = build_server(open_board(":memory:"), lambda _ctx: "user")
    with caplog.at_level(logging.DEBUG):
        message = tool_error_message(server, "get_card", {"id": 999})
    assert message == "Error executing tool get_card: Carte inconnue : 999."
    assert [r for r in caplog.records if r.name == LOGGER and r.levelno >= logging.ERROR] == []
