"""Durcissement 2, ticket 02 : liste des champs inconnus plafonnée ; budget MCP accepté."""

import asyncio
from pathlib import Path
from typing import Any

import pytest
from mcp.server.mcpserver.exceptions import ToolError

from app.kanban.board import Board
from app.kanban.errors import InvalidInput
from app.kanban.mcp_server import create_server
from app.kanban.sqlite_store import open_board

PARAMS = {
    "task_type": "benchmark",
    "subject": "Hébergeurs VPS européens",
    "goal": "Choisir un hébergeur",
    "audience": "Équipe technique",
    "depth": "summary",
    "output_format": "pdf",
}
EDITABLE_TAIL = "Champs modifiables : title, description, params, workflow_override, max_budget_usd."


def card_data() -> dict[str, Any]:
    return {"role": "report", "title": "Carte", "description": "D", "params": dict(PARAMS)}


def unknown(count: int) -> dict[str, Any]:
    return {f"inconnu_{i:04d}": i for i in range(count)}


def refusal_message(board: Board, card_id: int, changes: dict[str, Any]) -> str:
    try:
        board.update_card("user", card_id, changes, owner=board.accounts.admin().id)
    except InvalidInput as exc:
        return str(exc)
    raise AssertionError("InvalidInput attendu : la modification a été acceptée")


def board_with_card() -> tuple[Board, int]:
    board = open_board(":memory:")
    return board, board.create_card("user", card_data(), owner=board.accounts.admin().id).id


def test_eleven_unknown_fields_cite_ten_then_one_omitted() -> None:
    board, card_id = board_with_card()
    message = refusal_message(board, card_id, unknown(11))
    names = [f"inconnu_{i:04d}" for i in range(11)]
    expected = f"Champ non modifiable ou inconnu : {', '.join(names[:10])}, … 1 autres omis. "
    assert message == expected + EDITABLE_TAIL


@pytest.mark.factory_green_ok(
    reason="caractérisation : la liste complète est déjà citée sans suffixe ; "
    "garde la borne exacte de 10 contre un plafond trop bas"
)
def test_ten_unknown_fields_are_all_cited_without_suffix() -> None:
    board, card_id = board_with_card()
    message = refusal_message(board, card_id, unknown(10))
    names = ", ".join(f"inconnu_{i:04d}" for i in range(10))
    assert message == f"Champ non modifiable ou inconnu : {names}. {EDITABLE_TAIL}"
    assert "omis" not in message


def test_one_thousand_unknown_fields_give_a_short_message() -> None:
    board, card_id = board_with_card()
    message = refusal_message(board, card_id, unknown(1000))
    assert "… 990 autres omis" in message
    assert "inconnu_0999" not in message
    assert message.endswith(EDITABLE_TAIL)
    assert len(message) < 1000


@pytest.mark.factory_green_ok(reason="ajout mécanique de owner=, attente inchangée")
def test_mcp_update_card_with_one_thousand_unknown_fields_gives_a_short_message(
    tmp_path: Path,
) -> None:
    db = tmp_path / "kanban.db"
    board = open_board(db)
    card_id = board.create_card("user", card_data(), owner=board.accounts.admin().id).id
    board.close()
    server = create_server({"KANBAN_ACTOR": "user", "KANBAN_DB": str(db)})
    try:
        asyncio.run(server.call_tool("update_card", {"id": card_id, "changes": unknown(1000)}))
    except ToolError as exc:
        message = str(exc)
    else:
        raise AssertionError("ToolError attendu : la modification a été acceptée")
    assert "… 990 autres omis" in message
    assert "inconnu_0999" not in message
    assert len(message) < 1000


@pytest.mark.factory_green_ok(
    reason="caractérisation : le type strict du ticket 02 de durcissement-etape-1 accepte déjà 2 et 0.5"
)
@pytest.mark.parametrize("budget", [2, 0.5])
def test_mcp_create_card_accepts_an_int_or_float_budget(tmp_path: Path, budget: float) -> None:
    db = tmp_path / "kanban.db"
    server = create_server({"KANBAN_ACTOR": "user", "KANBAN_DB": str(db)})
    asyncio.run(server.call_tool("create_card", {**card_data(), "max_budget_usd": budget}))
    board = open_board(db)
    cards = board.list_cards("user", owner=board.accounts.admin().id)
    board.close()
    assert len(cards) == 1
    assert cards[0].max_budget_usd == budget
