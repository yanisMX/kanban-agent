"""Ticket 07 : adaptateur MCP (seam 3, en mémoire, sans stdio) : protections et erreurs."""

import asyncio
import json
from pathlib import Path
from typing import Any

import pytest
from mcp.server.mcpserver.exceptions import ToolError

from app.kanban.errors import UnknownActor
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
SIX_TOOLS = {"list_cards", "get_card", "create_card", "update_card", "move_card", "add_comment"}


def env_for(tmp_path: Path, actor: str = "user") -> dict[str, str]:
    return {"KANBAN_ACTOR": actor, "KANBAN_DB": str(tmp_path / "kanban.db")}


def seed_card(db: Path) -> int:
    board = open_board(db)
    card = board.create_card(
        "user",
        {"role": "report", "title": "Carte", "description": "D", "params": PARAMS},
        owner=board.accounts.admin().id,
    )
    board.close()
    return card.id


def test_server_refuses_to_start_without_actor(tmp_path: Path) -> None:
    with pytest.raises(UnknownActor):
        create_server({"KANBAN_DB": str(tmp_path / "kanban.db")})


def test_server_refuses_to_start_with_unknown_actor(tmp_path: Path) -> None:
    with pytest.raises(UnknownActor):
        create_server(env_for(tmp_path, "admin"))


def test_tools_are_exactly_the_six_with_descriptions(tmp_path: Path) -> None:
    server = create_server(env_for(tmp_path))
    tools = asyncio.run(server.list_tools())
    assert {tool.name for tool in tools} == SIX_TOOLS
    assert len(tools) == 6
    assert all(tool.description and tool.description.strip() for tool in tools)


def test_no_tool_schema_has_an_author_or_actor(tmp_path: Path) -> None:
    server = create_server(env_for(tmp_path))
    tools = asyncio.run(server.list_tools())
    for tool in tools:
        text = json.dumps(tool.input_schema).lower()
        assert "author" not in text
        assert "actor" not in text


@pytest.mark.factory_green_ok(reason="ajout mécanique de owner=, attente inchangée")
def test_comment_carries_the_configured_identity(tmp_path: Path) -> None:
    card_id = seed_card(tmp_path / "kanban.db")
    server = create_server(env_for(tmp_path, "reviewer"))
    asyncio.run(server.call_tool("add_comment", {"id": card_id, "body": "Relu"}))
    board = open_board(tmp_path / "kanban.db")
    comments = board.get_card("user", card_id, owner=board.accounts.admin().id).comments
    board.close()
    assert [(c.author, c.body) for c in comments] == [("reviewer", "Relu")]


def test_forbidden_move_is_an_mcp_error_listing_possible_transitions(tmp_path: Path) -> None:
    card_id = seed_card(tmp_path / "kanban.db")
    server = create_server(env_for(tmp_path))
    with pytest.raises(ToolError) as caught:
        asyncio.run(server.call_tool("move_card", {"id": card_id, "status": "done"}))
    assert "in_progress" in str(caught.value)


def test_unknown_card_error_message_is_explicit(tmp_path: Path) -> None:
    server = create_server(env_for(tmp_path))
    with pytest.raises(ToolError) as caught:
        asyncio.run(server.call_tool("get_card", {"id": 999}))
    assert "999" in str(caught.value)


@pytest.mark.factory_green_ok(reason="ajout mécanique de owner=, attente inchangée")
def test_interrupted_run_is_failed_after_server_start(tmp_path: Path) -> None:
    db = tmp_path / "kanban.db"
    card_id = seed_card(db)
    board = open_board(db)
    run = board.start_run("worker", card_id, "work")
    board.close()

    create_server(env_for(tmp_path))

    board = open_board(db)
    card = board.get_card("user", card_id, owner=board.accounts.admin().id)
    board.close()
    assert card.failed is True
    assert card.failure_reason == "interrupted"
    check = open_board(db)
    assert check.recover_interrupted_runs("user") == []
    check.close()
    assert run.id >= 1


def test_nothing_is_written_to_stdout(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    card_id = seed_card(tmp_path / "kanban.db")
    server = create_server(env_for(tmp_path))
    calls: list[tuple[str, dict[str, Any]]] = [
        ("list_cards", {}),
        ("get_card", {"id": card_id}),
        ("add_comment", {"id": card_id, "body": "Salut"}),
    ]
    for name, args in calls:
        asyncio.run(server.call_tool(name, args))
    assert capsys.readouterr().out == ""


@pytest.mark.factory_green_ok(
    reason="ajout mécanique de owner= ; les refus de 2 et True sont déjà vrais"
)
@pytest.mark.parametrize(
    "budget",
    [
        True,
        pytest.param(
            False,
            marks=pytest.mark.factory_green_ok(
                reason="the SDK converts False to 0.0, already refused as not positive"
            ),
        ),
        "2",
    ],
)
def test_create_card_tool_refuses_a_non_numeric_budget(tmp_path: Path, budget: object) -> None:
    server = create_server(env_for(tmp_path))
    args = {"role": "report", "title": "Carte", "description": "D", "params": PARAMS}
    try:
        asyncio.run(server.call_tool("create_card", {**args, "max_budget_usd": budget}))
    except ToolError:
        pass
    else:
        raise AssertionError(f"create_card accepted max_budget_usd={budget!r}")
    board = open_board(tmp_path / "kanban.db")
    assert board.list_cards("user", owner=board.accounts.admin().id) == []
    board.close()
