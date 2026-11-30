"""Ticket 08 des comptes : `subject`, `goal`, `audience` et `depth` facultatifs.

Seams : `create_app` (route `/api/cards` et `/mcp`), `create_server`, `Board.create_card`,
`Prompts.user_message` et les prompts versionnés. Les refus passent par l'entrée exposée (F-014).
"""

from __future__ import annotations

import asyncio
import json
import re
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import pytest
from api_fakes import ADMIN_EMAIL, ADMIN_TOKEN, ADMIN_UID, MCP_TOKEN, FakeVerifier, running
from mcp.server.mcpserver.exceptions import ToolError

from app.kanban.errors import InvalidInput
from app.kanban.mcp_server import create_server
from app.kanban.model import Card, CardDetail, ReportParams
from app.kanban.sqlite_store import open_board
from app.orchestrator.prompts import load_prompts

MINIMAL: dict[str, str] = {"task_type": "benchmark", "output_format": "md"}
MCP_HEADERS = {
    "Authorization": f"Bearer {MCP_TOKEN}",
    "Content-Type": "application/json",
    "Accept": "application/json, text/event-stream",
}
NOW = datetime(2031, 3, 4, 10, 0, tzinfo=UTC)


def card_body(params: dict[str, Any]) -> dict[str, Any]:
    return {"role": "report", "title": "Carte", "description": "Description", "params": params}


@pytest.fixture
def verifier() -> FakeVerifier:
    fake = FakeVerifier()
    fake.accept(ADMIN_TOKEN, uid=ADMIN_UID, email=ADMIN_EMAIL)
    return fake


def post_card(api: Any, secret: str, params: dict[str, Any]) -> Any:
    return api.call("POST", "/api/cards", secret=secret, json=card_body(params))


def mcp_create(api: Any, params: dict[str, Any]) -> dict[str, Any]:
    body = {
        "jsonrpc": "2.0",
        "id": 1,
        "method": "tools/call",
        "params": {"name": "create_card", "arguments": card_body(params)},
    }
    result: dict[str, Any] = api.client.post(
        "/mcp", content=json.dumps(body), headers=MCP_HEADERS
    ).json()["result"]
    return result


# --- API web ---


def test_api_creates_a_card_with_only_task_type_and_output_format(
    tmp_path: Path, verifier: FakeVerifier
) -> None:
    with running(tmp_path, verifier) as api:
        secret = api.login()
        response = post_card(api, secret, MINIMAL)
        assert response.status_code == 201, response.text
        params = response.json()["params"]
        assert params["depth"] == "summary"
        assert params["subject"] is None
        assert params["goal"] is None
        assert params["audience"] is None


def test_api_keeps_the_depth_given_by_the_caller(tmp_path: Path, verifier: FakeVerifier) -> None:
    with running(tmp_path, verifier) as api:
        secret = api.login()
        response = post_card(api, secret, {**MINIMAL, "depth": "in_depth", "subject": "Vélos"})
        assert response.status_code == 201, response.text
        assert response.json()["params"]["depth"] == "in_depth"
        assert response.json()["params"]["subject"] == "Vélos"


@pytest.mark.factory_green_ok(reason="contrôle : task_type et output_format sont déjà refusés par /api")
@pytest.mark.parametrize("missing", ["task_type", "output_format"])
def test_api_still_requires_task_type_and_output_format(
    tmp_path: Path, verifier: FakeVerifier, missing: str
) -> None:
    with running(tmp_path, verifier) as api:
        secret = api.login()
        params = {key: value for key, value in MINIMAL.items() if key != missing}
        response = post_card(api, secret, params)
        assert response.status_code == 422, response.text
        assert api.rows("SELECT COUNT(*) FROM cards") == [(0,)]


@pytest.mark.factory_green_ok(reason="contrôle : un texte vide est déjà refusé par /api")
@pytest.mark.parametrize("field", ["subject", "goal", "audience"])
def test_api_refuses_an_empty_optional_text(tmp_path: Path, verifier: FakeVerifier, field: str) -> None:
    with running(tmp_path, verifier) as api:
        secret = api.login()
        response = post_card(api, secret, {**MINIMAL, field: "   "})
        assert response.status_code == 422, response.text


# --- MCP ---


def test_mcp_route_creates_a_card_without_the_optional_params(
    tmp_path: Path, verifier: FakeVerifier
) -> None:
    with running(tmp_path, verifier) as api:
        result = mcp_create(api, MINIMAL)
        assert not result.get("isError"), result
        card = json.loads(result["content"][0]["text"])
        assert card["params"]["depth"] == "summary"
        assert card["params"]["subject"] is None


@pytest.mark.factory_green_ok(reason="contrôle : task_type et output_format sont déjà refusés par /mcp")
@pytest.mark.parametrize("missing", ["task_type", "output_format"])
def test_mcp_route_still_requires_task_type_and_output_format(
    tmp_path: Path, verifier: FakeVerifier, missing: str
) -> None:
    with running(tmp_path, verifier) as api:
        params = {key: value for key, value in MINIMAL.items() if key != missing}
        result = mcp_create(api, params)
        assert result.get("isError") is True, result
        assert api.rows("SELECT COUNT(*) FROM cards") == [(0,)]


@pytest.mark.factory_green_ok(reason="ajout mécanique de owner=, attente inchangée")
def test_stdio_server_creates_a_card_without_the_optional_params(tmp_path: Path) -> None:
    server = create_server({"KANBAN_ACTOR": "user", "KANBAN_DB": str(tmp_path / "kanban.db")})
    try:
        asyncio.run(server.call_tool("create_card", card_body(MINIMAL)))
    except ToolError as error:
        raise AssertionError(f"carte minimale refusée : {error}") from error
    board = open_board(tmp_path / "kanban.db")
    cards = board.list_cards("user", owner=board.accounts.admin().id)
    board.close()
    assert [card.params.depth for card in cards] == ["summary"]


@pytest.mark.factory_green_ok(reason="contrôle : task_type absent est déjà refusé par stdio")
def test_stdio_server_still_refuses_a_card_without_task_type(tmp_path: Path) -> None:
    server = create_server({"KANBAN_ACTOR": "user", "KANBAN_DB": str(tmp_path / "kanban.db")})
    try:
        asyncio.run(server.call_tool("create_card", card_body({"output_format": "md"})))
    except ToolError:
        return
    raise AssertionError("create_card a accepté une carte sans task_type")


def test_create_card_description_says_the_params_are_optional(tmp_path: Path) -> None:
    server = create_server({"KANBAN_ACTOR": "user", "KANBAN_DB": str(tmp_path / "kanban.db")})
    tools = {tool.name: tool for tool in asyncio.run(server.list_tools())}
    description = tools["create_card"].description or ""
    assert "facultatif" in description.lower()


# --- cœur ---


@pytest.mark.factory_green_ok(reason="ajout mécanique de owner=, attente inchangée")
def test_board_stores_the_default_depth_and_no_text_for_absent_params() -> None:
    board = open_board(":memory:")
    try:
        card = board.create_card("user", card_body(MINIMAL), owner=board.accounts.admin().id)
    except InvalidInput as error:
        raise AssertionError(f"carte minimale refusée : {error}") from error
    assert card.params.depth == "summary"
    texts: list[object] = [card.params.subject, card.params.goal, card.params.audience]
    assert texts == [None, None, None]
    assert board.get_card("user", card.id, owner=board.accounts.admin().id).params == card.params


# --- message de l'agent ---


def detail(params: dict[str, Any]) -> CardDetail:
    try:
        parsed = ReportParams.model_validate(params)
    except ValueError as error:
        raise AssertionError(f"paramètres minimaux refusés : {error}") from error
    card = Card(
        id=7,
        role="report",
        title="Titre",
        description="Description",
        status="in_progress",
        failed=False,
        failure_reason=None,
        revision_count=0,
        workflow_override=None,
        max_budget_usd=None,
        params=parsed,
        created_at=NOW,
        updated_at=NOW,
        stage="work",
    )
    return CardDetail(**card.model_dump(), comments=[])


def parameters_block(message: str) -> list[str]:
    inner = message.split("<parametres>\n", 1)[1].split("\n</parametres>", 1)[0]
    return inner.split("\n")


def test_user_message_writes_no_line_for_an_absent_field() -> None:
    message = load_prompts().user_message(detail(MINIMAL))
    assert parameters_block(message) == ["task_type: benchmark", "depth: summary", "output_format: md"]


def test_user_message_writes_the_fields_that_are_present() -> None:
    params = {**MINIMAL, "subject": "Vélos", "audience": "Direction"}
    lines = parameters_block(load_prompts().user_message(detail(params)))
    assert "subject: Vélos" in lines
    assert "audience: Direction" in lines
    assert not any(line.startswith("goal") for line in lines)
    assert "" not in lines
    assert not any(line.endswith(("None", ": ")) for line in lines)


# --- prompts ---

DEDUCE = re.compile(r"d[ée]du\w+[^.]{0,160}titre[^.]{0,80}description", re.IGNORECASE)


def test_triage_prompt_deduces_the_subject_and_asks_for_missing_essentials() -> None:
    text = load_prompts().system_prompt("triage", "report", "benchmark")
    assert DEDUCE.search(text), "le tri doit déduire le sujet du titre et de la description"
    assert re.search(r"pr[ée]cisions", text, re.IGNORECASE)
    assert re.search(r"essentiel", text, re.IGNORECASE)


def test_report_prompt_deduces_the_subject_from_title_and_description() -> None:
    text = load_prompts().system_prompt("work", "report", "benchmark")
    assert DEDUCE.search(text), "le Rapport doit déduire le sujet du titre et de la description"
    assert re.search(r"essentiel", text, re.IGNORECASE)
