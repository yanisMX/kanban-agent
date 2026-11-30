"""Ticket 01 : la phase d'une carte « En cours », l'horloge injectée et les restes mineurs.

Seams 1 et 8 : `Board` sur `open_board(..., clock=...)` et `create_server(env)` avec `call_tool`.
"""

import asyncio
import json
import sqlite3
from collections.abc import Callable
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any

import pytest
from mcp.server.mcpserver.exceptions import ToolError

from app.kanban.board import Board
from app.kanban.errors import InvalidInput
from app.kanban.mcp_server import create_server
from app.kanban.sqlite_store import open_board

PARAMS = {
    "task_type": "market_study",
    "subject": "Vélo électrique en France",
    "goal": "Comprendre la taille du marché",
    "audience": "Direction",
    "depth": "summary",
    "output_format": "md",
}
CARD = {"role": "report", "title": "Carte", "description": "Description", "params": PARAMS}
T0 = datetime(2031, 3, 4, 10, 0, 0, tzinfo=UTC)


class FakeClock:
    """Horloge réglable : `now` est lu à chaque appel."""

    def __init__(self, now: datetime) -> None:
        self.now = now

    def __call__(self) -> datetime:
        return self.now

    def advance(self, seconds: float) -> None:
        self.now = self.now + timedelta(seconds=seconds)


def board_with_clock(clock: Callable[[], datetime], database: str | Path = ":memory:") -> Board:
    try:
        return open_board(database, clock=clock)
    except TypeError as error:
        raise AssertionError(f"open_board n'accepte pas d'horloge : {error}") from error


def new_card(board: Board) -> int:
    return board.create_card("user", CARD, owner=board.accounts.admin().id).id


def failed_card(board: Board) -> int:
    """Carte en Échec `too_many_rejections` (trois renvois), en `in_progress`."""
    card_id = new_card(board)
    board.move_card("user", card_id, "in_progress", owner=board.accounts.admin().id)
    for _ in range(3):
        board.move_card("user", card_id, "in_review", owner=board.accounts.admin().id)
        board.move_card("user", card_id, "in_progress", owner=board.accounts.admin().id)
    assert board.get_card("user", card_id, owner=board.accounts.admin().id).failed is True
    return card_id


def stage_of(board: Board, card_id: int) -> str | None:
    return board.get_card("user", card_id, owner=board.accounts.admin().id).stage


# --- Phase posée par les déplacements -------------------------------------------------------


@pytest.mark.factory_green_ok(reason="ajout mécanique de owner=, attente inchangée")
def test_entering_in_progress_from_todo_sets_the_triage_stage() -> None:
    board = open_board(":memory:")
    card_id = new_card(board)

    moved = board.move_card("user", card_id, "in_progress", owner=board.accounts.admin().id)

    assert moved.stage == "triage"
    assert stage_of(board, card_id) == "triage"


@pytest.mark.factory_green_ok(reason="ajout mécanique de owner=, attente inchangée")
def test_entering_in_progress_from_needs_info_sets_the_triage_stage() -> None:
    board = open_board(":memory:")
    card_id = new_card(board)
    board.move_card("user", card_id, "in_progress", owner=board.accounts.admin().id)
    board.move_card("user", card_id, "needs_info", owner=board.accounts.admin().id)

    moved = board.move_card("user", card_id, "in_progress", owner=board.accounts.admin().id)

    assert moved.stage == "triage"
    assert stage_of(board, card_id) == "triage"


@pytest.mark.factory_green_ok(reason="ajout mécanique de owner=, attente inchangée")
@pytest.mark.parametrize("actor", ["user", "reviewer"])
def test_rejecting_a_review_sets_the_work_stage_whoever_moves_the_card(actor: str) -> None:
    board = open_board(":memory:")
    card_id = new_card(board)
    board.move_card("user", card_id, "in_progress", owner=board.accounts.admin().id)
    board.move_card("user", card_id, "in_review", owner=board.accounts.admin().id)

    moved = board.move_card(actor, card_id, "in_progress", owner=board.accounts.admin().id)

    assert moved.stage == "work"
    assert stage_of(board, card_id) == "work"


@pytest.mark.factory_green_ok(reason="ajout mécanique de owner=, attente inchangée")
def test_acknowledging_a_failure_towards_in_progress_sets_the_triage_stage() -> None:
    board = open_board(":memory:")
    card_id = failed_card(board)

    moved = board.move_card("user", card_id, "in_progress", owner=board.accounts.admin().id)

    assert moved.failed is False
    assert moved.stage == "triage"
    assert stage_of(board, card_id) == "triage"


@pytest.mark.factory_green_ok(reason="la phase est déjà absente de toute carte (champ par défaut)")
def test_acknowledging_a_failure_towards_todo_clears_the_stage() -> None:
    board = open_board(":memory:")
    card_id = failed_card(board)

    moved = board.move_card("user", card_id, "todo", owner=board.accounts.admin().id)

    assert moved.stage is None
    assert stage_of(board, card_id) is None


@pytest.mark.factory_green_ok(reason="la phase est déjà absente de toute carte (champ par défaut)")
def test_a_new_card_and_every_move_out_of_in_progress_have_no_stage() -> None:
    board = open_board(":memory:")
    card_id = new_card(board)
    assert stage_of(board, card_id) is None
    board.move_card("user", card_id, "in_progress", owner=board.accounts.admin().id)
    assert board.move_card("user", card_id, "needs_info", owner=board.accounts.admin().id).stage is None
    board.move_card("user", card_id, "todo", owner=board.accounts.admin().id)
    assert stage_of(board, card_id) is None
    board.move_card("user", card_id, "in_progress", owner=board.accounts.admin().id)
    assert board.move_card("user", card_id, "in_review", owner=board.accounts.admin().id).stage is None
    assert board.move_card("user", card_id, "done", owner=board.accounts.admin().id).stage is None
    assert stage_of(board, card_id) is None


@pytest.mark.factory_green_ok(reason="ajout mécanique de owner=, attente inchangée")
def test_list_cards_shows_the_stage_of_each_card() -> None:
    board = open_board(":memory:")
    todo_id = new_card(board)
    working_id = new_card(board)
    board.move_card("user", working_id, "in_progress", owner=board.accounts.admin().id)

    stages = {card.id: card.stage for card in board.list_cards("user", owner=board.accounts.admin().id)}

    assert stages == {todo_id: None, working_id: "triage"}


# --- update_card refuse la phase ------------------------------------------------------------


@pytest.mark.factory_green_ok(reason="la liste fermée des champs modifiables refuse déjà `stage`")
@pytest.mark.parametrize("value", ["work", "triage", None])
def test_update_card_refuses_the_stage_and_leaves_the_card_unchanged(value: str | None) -> None:
    board = open_board(":memory:")
    card_id = failed_card(board)  # en Échec : modifiable, phase `work`
    before = board.get_card("user", card_id, owner=board.accounts.admin().id)

    try:
        board.update_card("user", card_id, {"stage": value}, owner=board.accounts.admin().id)
    except InvalidInput as error:
        assert "stage" in str(error)
    else:
        raise AssertionError("update_card a accepté stage")

    assert board.get_card("user", card_id, owner=board.accounts.admin().id) == before


def run_tool(server: Any, name: str, arguments: dict[str, Any]) -> Any:
    result = asyncio.run(server.call_tool(name, arguments))
    return json.loads(result.content[0].text)


def mcp_server(tmp_path: Path) -> Any:
    return create_server({"KANBAN_ACTOR": "user", "KANBAN_DB": str(tmp_path / "kanban.db")})


def test_mcp_tools_show_the_stage_of_a_card(tmp_path: Path) -> None:
    server = mcp_server(tmp_path)
    created = run_tool(server, "create_card", CARD)
    assert created["stage"] is None

    run_tool(server, "move_card", {"id": created["id"], "status": "in_progress"})

    assert run_tool(server, "get_card", {"id": created["id"]})["stage"] == "triage"
    listed = run_tool(server, "list_cards", {})["cards"]
    assert [card["stage"] for card in listed] == ["triage"]


@pytest.mark.factory_green_ok(reason="le schéma de l'outil refuse déjà `stage` (liste fermée)")
def test_mcp_update_card_refuses_the_stage(tmp_path: Path) -> None:
    server = mcp_server(tmp_path)
    card_id = run_tool(server, "create_card", CARD)["id"]
    run_tool(server, "move_card", {"id": card_id, "status": "in_progress"})
    run_tool(server, "move_card", {"id": card_id, "status": "needs_info"})

    try:
        asyncio.run(server.call_tool("update_card", {"id": card_id, "changes": {"stage": "work"}}))
    except ToolError as error:
        assert "stage" in str(error)
    else:
        raise AssertionError("l'outil update_card a accepté stage")

    assert run_tool(server, "get_card", {"id": card_id})["stage"] is None


# --- Horloge injectée -----------------------------------------------------------------------


@pytest.mark.factory_green_ok(reason="ajout mécanique de owner=, attente inchangée")
def test_card_and_comment_dates_come_from_the_injected_clock() -> None:
    clock = FakeClock(T0)
    board = board_with_clock(clock)

    card = board.create_card("user", CARD, owner=board.accounts.admin().id)
    assert card.created_at == T0
    assert card.updated_at == T0

    clock.advance(60)
    comment = board.add_comment("user", card.id, "Bonjour", owner=board.accounts.admin().id)
    assert comment.created_at == T0 + timedelta(seconds=60)

    clock.advance(60)
    updated = board.update_card(
        "user", card.id, {"title": "Nouveau titre"}, owner=board.accounts.admin().id
    )
    assert updated.updated_at == T0 + timedelta(seconds=120)
    assert updated.created_at == T0

    clock.advance(60)
    moved = board.move_card("user", card.id, "in_progress", owner=board.accounts.admin().id)
    assert moved.updated_at == T0 + timedelta(seconds=180)
    stored = board.get_card("user", card.id, owner=board.accounts.admin().id)
    assert stored.updated_at == T0 + timedelta(seconds=180)
    assert stored.comments[0].created_at == T0 + timedelta(seconds=60)


def test_run_dates_come_from_the_injected_clock() -> None:
    clock = FakeClock(T0)
    board = board_with_clock(clock)
    card_id = new_card(board)

    run = board.start_run("worker", card_id, "work")
    assert run.started_at == T0

    clock.advance(30)
    done = board.finish_run("worker", run.id, status="success", cost_usd=0.1, duration_ms=30_000)
    assert done.ended_at == T0 + timedelta(seconds=30)


@pytest.mark.factory_green_ok(reason="ajout mécanique de owner=, attente inchangée")
def test_failure_badge_date_comes_from_the_injected_clock() -> None:
    clock = FakeClock(T0)
    board = board_with_clock(clock)
    card_id = new_card(board)
    run = board.start_run("worker", card_id, "work")

    clock.advance(10)
    board.finish_run("worker", run.id, status="failed", cost_usd=0.1, duration_ms=10_000)

    assert board.get_card("user", card_id, owner=board.accounts.admin().id).updated_at == T0 + timedelta(
        seconds=10
    )


@pytest.mark.factory_green_ok(reason="ajout mécanique de owner=, attente inchangée")
def test_recovery_measures_the_duration_with_the_injected_clock(tmp_path: Path) -> None:
    database = tmp_path / "kanban.db"
    clock = FakeClock(T0)
    board = board_with_clock(clock, database)
    card_id = new_card(board)
    board.start_run("worker", card_id, "work")

    clock.advance(5)
    recovered = board.recover_interrupted_runs("user")

    assert len(recovered) == 1
    assert recovered[0].duration_ms == 5_000
    assert recovered[0].ended_at == T0 + timedelta(seconds=5)
    assert board.get_card("user", card_id, owner=board.accounts.admin().id).updated_at == T0 + timedelta(
        seconds=5
    )


# --- Restes mineurs -------------------------------------------------------------------------


class Explosive:
    """Valeur dont `str()` lève une exception qui n'est pas une `ValueError`."""

    def __str__(self) -> str:
        raise RuntimeError("str impossible")


@pytest.mark.factory_green_ok(reason="ajout mécanique de owner=, attente inchangée")
def test_a_value_whose_str_raises_is_refused_as_invalid_input() -> None:
    board = open_board(":memory:")
    card_id = new_card(board)
    bad: Any = Explosive()

    try:
        board.move_card("user", card_id, bad, owner=board.accounts.admin().id)
    except InvalidInput:
        pass
    except Exception as error:
        raise AssertionError(f"exception inattendue : {error!r}") from error
    else:
        raise AssertionError("le déplacement n'a pas été refusé")


@pytest.mark.factory_green_ok(reason="ajout mécanique de owner=, attente inchangée")
def test_recovery_tolerates_an_unreadable_ended_at(tmp_path: Path) -> None:
    database = tmp_path / "kanban.db"
    board = open_board(database)
    card_id = new_card(board)
    run = board.start_run("worker", card_id, "work")
    board.close()
    connection = sqlite3.connect(database)
    connection.execute("UPDATE runs SET ended_at = ? WHERE id = ?", ("pas une date", run.id))
    connection.commit()
    connection.close()

    board = open_board(database)
    try:
        recovered = board.recover_interrupted_runs("user")
    except ValueError as error:
        raise AssertionError(f"le nettoyage plante sur un ended_at illisible : {error!r}") from error
    card = board.get_card("user", card_id, owner=board.accounts.admin().id)
    board.close()

    assert [(r.id, r.status) for r in recovered] == [(run.id, "failed")]
    assert card.failure_reason == "interrupted"


@pytest.mark.factory_green_ok(reason="started_at illisible est déjà lu avec tolérance (`None`)")
def test_finish_run_works_on_a_run_with_an_unreadable_started_at(tmp_path: Path) -> None:
    database = tmp_path / "kanban.db"
    board = open_board(database)
    card_id = new_card(board)
    run = board.start_run("worker", card_id, "work")
    board.close()
    connection = sqlite3.connect(database)
    connection.execute("UPDATE runs SET started_at = ? WHERE id = ?", ("pas une date", run.id))
    connection.commit()
    connection.close()

    board = open_board(database)
    done = board.finish_run("worker", run.id, status="success", cost_usd=0.2, duration_ms=1_000)
    card = board.get_card("user", card_id, owner=board.accounts.admin().id)
    board.close()

    assert done.status == "success"
    assert done.started_at is None
    assert card.failed is False
