"""Ticket 02 : annulation par `user` (exception au verrou), course avec la clôture, nettoyage.

Seams 1 et 8 : `Board` sur `open_board(...)` avec exécutions ouvertes à la main, et
`create_server(env)` avec `call_tool`.
"""

import asyncio
import json
from collections.abc import Callable
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any, TypeVar

import pytest
from mcp.server.mcpserver.exceptions import ToolError

from app.kanban.board import Board
from app.kanban.errors import CardLocked, KanbanError, TransitionRefused
from app.kanban.mcp_server import create_server
from app.kanban.model import Run
from app.kanban.sqlite_store import open_board

PARAMS = {
    "task_type": "benchmark",
    "subject": "Hébergeurs VPS européens",
    "goal": "Choisir un hébergeur",
    "audience": "Équipe technique",
    "depth": "summary",
    "output_format": "md",
}
CARD = {"role": "report", "title": "Carte", "description": "Description", "params": PARAMS}
T0 = datetime(2031, 3, 4, 10, 0, 0, tzinfo=UTC)


class FakeClock:
    def __init__(self, now: datetime) -> None:
        self.now = now

    def __call__(self) -> datetime:
        return self.now

    def advance(self, seconds: float) -> None:
        self.now = self.now + timedelta(seconds=seconds)


T = TypeVar("T")


def loose(board: Board) -> Any:
    """Le tableau sans types : l'interface du ticket 02 n'existe pas encore (mypy strict)."""
    return board


def ok(action: Callable[[], T]) -> T:
    """Exécute `action` ; tout refus ou toute erreur d'interface devient une `AssertionError`."""
    try:
        return action()
    except Exception as error:
        raise AssertionError(f"l'opération devait réussir : {error!r}") from error


def refused(expected: type[KanbanError], action: Callable[[], object]) -> None:
    try:
        action()
    except expected:
        return
    except Exception as error:
        raise AssertionError(f"refus attendu {expected.__name__}, reçu {error!r}") from error
    raise AssertionError(f"{expected.__name__} attendu : l'opération a réussi")


def in_progress_card(board: Board) -> int:
    card_id = board.create_card("user", CARD, owner=board.accounts.admin().id).id
    board.move_card("user", card_id, "in_progress", owner=board.accounts.admin().id)
    return card_id


def running(board: Board, kind: str = "triage", **options: Any) -> tuple[int, Run]:
    """Une carte « En cours » portant une exécution ouverte du type donné."""
    card_id = in_progress_card(board)
    actor = "triage" if kind == "triage" else "worker"
    return card_id, ok(lambda: loose(board).start_run(actor, card_id, kind, **options))


def ask_cancel(board: Board, card_id: int) -> object:
    return ok(lambda: board.move_card("user", card_id, "todo", owner=board.accounts.admin().id))


# --- Annulation par user --------------------------------------------------------------------


@pytest.mark.factory_green_ok(reason="ajout mécanique de owner=, attente inchangée")
@pytest.mark.parametrize("kind", ["triage", "work"])
def test_user_cancels_a_running_card_and_keeps_its_thread(kind: str) -> None:
    board = open_board(":memory:")
    card_id, _run = running(board, kind)
    board.add_comment("user", card_id, "Ma précision", owner=board.accounts.admin().id)

    ok(lambda: ask_cancel(board, card_id))

    card = board.get_card("user", card_id, owner=board.accounts.admin().id)
    assert card.status == "todo"
    assert card.stage is None
    assert card.failed is False
    assert card.failure_reason is None
    assert [c.body for c in card.comments] == ["Ma précision"]


def test_cancel_marks_the_running_run_for_cancellation() -> None:
    board = open_board(":memory:")
    card_id, run = running(board, "work")

    ok(lambda: ask_cancel(board, card_id))

    view = ok(lambda: loose(board).schedule("worker", since=T0))
    assert [r.id for r in view.cancelling] == [run.id]
    assert view.cancelling[0].cancel_requested is True
    assert [r.id for r in view.running] == [run.id]


@pytest.mark.factory_green_ok(reason="le verrou refuse déjà tout déplacement d'un autre acteur")
@pytest.mark.parametrize("actor", ["triage", "worker", "reviewer"])
def test_other_actors_cannot_cancel_a_running_card(actor: str) -> None:
    board = open_board(":memory:")
    card_id, _run = running(board)

    refused(CardLocked, lambda: board.move_card(actor, card_id, "todo", owner=board.accounts.admin().id))

    card = board.get_card("user", card_id, owner=board.accounts.admin().id)
    assert (card.status, card.stage) == ("in_progress", "triage")


@pytest.mark.factory_green_ok(reason="le verrou refuse déjà tout autre déplacement pendant l'exécution")
@pytest.mark.parametrize("target", ["needs_info", "in_review", "in_progress", "done"])
def test_user_cannot_make_any_other_move_while_running(target: str) -> None:
    board = open_board(":memory:")
    card_id, _run = running(board)
    before = board.get_card("user", card_id, owner=board.accounts.admin().id)

    refused(
        CardLocked, lambda: board.move_card("user", card_id, target, owner=board.accounts.admin().id)
    )

    assert board.get_card("user", card_id, owner=board.accounts.admin().id) == before


@pytest.mark.factory_green_ok(reason="le verrou refuse déjà toute modification pendant l'exécution")
def test_updates_stay_refused_while_running() -> None:
    board = open_board(":memory:")
    card_id, _run = running(board)

    refused(
        CardLocked,
        lambda: board.update_card("user", card_id, {"title": "Autre"}, owner=board.accounts.admin().id),
    )

    assert board.get_card("user", card_id, owner=board.accounts.admin().id).title == "Carte"


@pytest.mark.factory_green_ok(reason="la table de transitions refuse déjà ce retour sans exécution")
def test_in_progress_to_todo_is_refused_without_a_running_run() -> None:
    board = open_board(":memory:")
    card_id = in_progress_card(board)

    refused(
        TransitionRefused,
        lambda: board.move_card("user", card_id, "todo", owner=board.accounts.admin().id),
    )

    assert board.get_card("user", card_id, owner=board.accounts.admin().id).status == "in_progress"


@pytest.mark.factory_green_ok(
    reason="le verrou existant refuse le retour tant que l'exécution est ouverte"
)
def test_reentering_in_progress_is_refused_while_the_cancelled_run_is_open() -> None:
    board = open_board(":memory:")
    card_id, run = running(board)
    ask_cancel(board, card_id)

    refused(
        CardLocked,
        lambda: board.move_card("user", card_id, "in_progress", owner=board.accounts.admin().id),
    )

    assert board.get_card("user", card_id, owner=board.accounts.admin().id).status == "todo"
    assert run.status == "running"


@pytest.mark.factory_green_ok(reason="ajout mécanique de owner=, attente inchangée")
def test_reentering_in_progress_works_once_the_cancelled_run_is_closed() -> None:
    board = open_board(":memory:")
    card_id, run = running(board)
    ask_cancel(board, card_id)
    ok(
        lambda: loose(board).finish_run(
            "triage", run.id, status="cancelled", cost_usd=0.05, duration_ms=10
        )
    )

    moved = board.move_card("user", card_id, "in_progress", owner=board.accounts.admin().id)

    assert (moved.status, moved.stage) == ("in_progress", "triage")


# --- Course entre l'annulation et la clôture -------------------------------------------------


@pytest.mark.factory_green_ok(reason="ajout mécanique de owner=, attente inchangée")
def test_a_delivery_after_a_cancellation_is_recorded_as_cancelled() -> None:
    board = open_board(":memory:")
    card_id, run = running(board, "work")
    ask_cancel(board, card_id)

    done = ok(
        lambda: loose(board).finish_run(
            "worker",
            run.id,
            status="success",
            cost_usd=0.4,
            duration_ms=900,
            outcome="delivered",
            comment="Rapport terminé",
        )
    )

    assert done.status == "cancelled"
    assert done.cost_usd == 0.4
    assert done.duration_ms == 900
    card = board.get_card("user", card_id, owner=board.accounts.admin().id)
    assert (card.status, card.stage, card.failed) == ("todo", None, False)
    assert card.comments == []


@pytest.mark.factory_green_ok(reason="ajout mécanique de owner=, attente inchangée")
def test_a_triage_verdict_after_a_cancellation_is_recorded_as_cancelled() -> None:
    board = open_board(":memory:")
    card_id, run = running(board, "triage")
    ask_cancel(board, card_id)

    done = ok(
        lambda: loose(board).finish_run(
            "triage",
            run.id,
            status="success",
            cost_usd=0.01,
            duration_ms=50,
            outcome="needs_info",
            comment="1. Quelle cible ?",
        )
    )

    assert done.status == "cancelled"
    card = board.get_card("user", card_id, owner=board.accounts.admin().id)
    assert (card.status, card.stage) == ("todo", None)
    assert card.comments == []


@pytest.mark.factory_green_ok(reason="ajout mécanique de owner=, attente inchangée")
@pytest.mark.parametrize("status", ["failed", "timeout", "budget_exceeded", "max_turns"])
def test_a_failure_after_a_cancellation_sets_no_badge(status: str) -> None:
    board = open_board(":memory:")
    card_id, run = running(board, "work")
    ask_cancel(board, card_id)

    done = ok(
        lambda: loose(board).finish_run("worker", run.id, status=status, cost_usd=0.2, duration_ms=5)
    )

    assert done.status == "cancelled"
    card = board.get_card("user", card_id, owner=board.accounts.admin().id)
    assert (card.status, card.failed, card.failure_reason) == ("todo", False, None)


@pytest.mark.factory_green_ok(reason="ajout mécanique de owner=, attente inchangée")
def test_an_explicit_cancelled_closure_sets_no_badge_and_unlocks_the_card() -> None:
    board = open_board(":memory:")
    card_id, run = running(board, "work")
    ask_cancel(board, card_id)

    done = ok(
        lambda: loose(board).finish_run(
            "worker", run.id, status="cancelled", cost_usd=0.5, duration_ms=7
        )
    )

    assert done.status == "cancelled"
    assert board.get_card("user", card_id, owner=board.accounts.admin().id).failed is False
    assert ok(lambda: loose(board).schedule("worker", since=T0)).running == []


# --- Nettoyage au démarrage -----------------------------------------------------------------


@pytest.mark.factory_green_ok(reason="ajout mécanique de owner=, attente inchangée")
def test_recovery_closes_a_cancelled_run_without_a_badge_and_counts_its_budget() -> None:
    board = open_board(":memory:")
    card_id, run = running(board, "work", budget_usd=0.5)
    ask_cancel(board, card_id)

    recovered = board.recover_interrupted_runs("user")

    assert [(r.id, r.status) for r in recovered] == [(run.id, "cancelled")]
    assert recovered[0].cost_usd == 0.5
    assert recovered[0].cost_estimated is True
    card = board.get_card("user", card_id, owner=board.accounts.admin().id)
    assert (card.status, card.failed, card.failure_reason) == ("todo", False, None)


@pytest.mark.factory_green_ok(reason="ajout mécanique de owner=, attente inchangée")
def test_recovery_of_an_interrupted_run_counts_the_budget_as_an_estimate() -> None:
    clock = FakeClock(T0)
    board = open_board(":memory:", clock=clock)
    card_id, _run = running(board, "work", budget_usd=0.5)
    clock.advance(3)

    recovered = board.recover_interrupted_runs("user")

    assert [r.status for r in recovered] == ["failed"]
    assert recovered[0].cost_usd == 0.5
    assert recovered[0].cost_estimated is True
    assert recovered[0].duration_ms == 3_000
    card = board.get_card("user", card_id, owner=board.accounts.admin().id)
    assert (card.failed, card.failure_reason) == (True, "interrupted")


@pytest.mark.factory_green_ok(reason="une exécution sans budget (étape 2) garde un coût nul")
def test_recovery_of_a_run_without_a_budget_costs_zero_and_is_not_estimated() -> None:
    board = open_board(":memory:")
    _card_id, _run = running(board, "work")

    recovered = board.recover_interrupted_runs("user")

    assert recovered[0].cost_usd == 0
    assert recovered[0].cost_estimated is False


# --- Entrée exposée (F-014) : le serveur MCP ------------------------------------------------


def start_server(tmp_path: Path, actor: str) -> tuple[Any, Path]:
    """Le serveur nettoie au démarrage : on le crée avant d'ouvrir notre exécution."""
    database = tmp_path / "kanban.db"
    server = create_server({"KANBAN_ACTOR": actor, "KANBAN_DB": str(database)})
    return server, database


def open_run_on_file(database: Path) -> int:
    board = open_board(database)
    card_id, _run = running(board, "work")
    board.close()
    return card_id


def tool_json(server: Any, name: str, arguments: dict[str, Any]) -> Any:
    result = asyncio.run(server.call_tool(name, arguments))
    return json.loads(result.content[0].text)


def test_mcp_user_cancels_a_running_card(tmp_path: Path) -> None:
    server, database = start_server(tmp_path, "user")
    card_id = open_run_on_file(database)

    try:
        moved = tool_json(server, "move_card", {"id": card_id, "status": "todo"})
    except ToolError as error:
        raise AssertionError(f"l'annulation par user a été refusée : {error}") from error

    assert moved["status"] == "todo"
    assert moved["stage"] is None
    assert moved["failed"] is False


@pytest.mark.factory_green_ok(reason="le verrou refuse déjà l'annulation par un autre acteur")
def test_mcp_triage_cannot_cancel_a_running_card(tmp_path: Path) -> None:
    server, database = start_server(tmp_path, "triage")
    card_id = open_run_on_file(database)

    try:
        asyncio.run(server.call_tool("move_card", {"id": card_id, "status": "todo"}))
    except ToolError as error:
        assert "verrouill" in str(error)
    else:
        raise AssertionError("triage a pu annuler l'exécution")

    board = open_board(database)
    assert board.get_card("user", card_id, owner=board.accounts.admin().id).status == "in_progress"
    board.close()
