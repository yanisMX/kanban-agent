"""Durcissement ticket 02 : budget et clôture d'exécution typés strictement (seam 1)."""

from collections.abc import Iterator
from contextlib import contextmanager
from typing import Any

import pytest

from app.kanban.board import Board
from app.kanban.errors import InvalidInput
from app.kanban.sqlite_store import open_board

PARAMS: dict[str, Any] = {
    "task_type": "market_study",
    "subject": "Vélo électrique en France",
    "goal": "Comprendre la taille du marché",
    "audience": "Direction",
    "depth": "summary",
    "output_format": "md",
}


@contextmanager
def refused() -> Iterator[None]:
    """Attend `InvalidInput` ; l'absence de refus échoue sur `AssertionError`."""
    try:
        yield
    except InvalidInput:
        return
    raise AssertionError("InvalidInput attendu : l'appel a été accepté")


def valid_data(**extra: Any) -> dict[str, Any]:
    return {
        "role": "report",
        "title": "Carte",
        "description": "Description",
        "params": dict(PARAMS),
        **extra,
    }


def running_run(board: Board) -> tuple[int, int]:
    card_id = board.create_card("user", valid_data()).id
    return card_id, board.start_run("worker", card_id, "work").id


def assert_run_still_open(board: Board, card_id: int, run_id: int) -> None:
    """Un refus n'écrit rien : la clôture valide passe ensuite et la carte n'a pas le badge Échec."""
    run = board.finish_run("worker", run_id, status="success", cost_usd=0.1, duration_ms=10)
    assert run.status == "success"
    assert board.get_card("user", card_id).failed is False


@pytest.mark.parametrize("budget", [True, "2"])
def test_create_card_refuses_a_non_numeric_budget(budget: Any) -> None:
    board = open_board(":memory:")

    with refused():
        board.create_card("user", valid_data(max_budget_usd=budget))

    assert board.list_cards("user") == []


@pytest.mark.parametrize("budget", [True, "2"])
def test_update_card_refuses_a_non_numeric_budget(budget: Any) -> None:
    board = open_board(":memory:")
    card = board.create_card("user", valid_data(max_budget_usd=1.5))

    with refused():
        board.update_card("user", card.id, {"max_budget_usd": budget})

    assert board.get_card("user", card.id).max_budget_usd == 1.5


@pytest.mark.factory_green_ok(reason="un budget numérique est déjà accepté : comportement à préserver")
@pytest.mark.parametrize("budget", [2, 0.5])
def test_create_card_accepts_an_int_or_float_budget(budget: Any) -> None:
    board = open_board(":memory:")

    card = board.create_card("user", valid_data(max_budget_usd=budget))

    assert card.max_budget_usd == budget


@pytest.mark.factory_green_ok(reason="un budget numérique est déjà accepté : comportement à préserver")
@pytest.mark.parametrize("budget", [2, 0.5])
def test_update_card_accepts_an_int_or_float_budget(budget: Any) -> None:
    board = open_board(":memory:")
    card = board.create_card("user", valid_data())

    updated = board.update_card("user", card.id, {"max_budget_usd": budget})

    assert updated.max_budget_usd == budget


@pytest.mark.parametrize("cost", [True, False])
def test_finish_run_refuses_a_boolean_cost(cost: Any) -> None:
    board = open_board(":memory:")
    card_id, run_id = running_run(board)

    with refused():
        board.finish_run("worker", run_id, status="success", cost_usd=cost, duration_ms=10)

    assert_run_still_open(board, card_id, run_id)


@pytest.mark.parametrize("duration", [True, False, 1.5])
def test_finish_run_refuses_a_boolean_or_non_integer_duration(duration: Any) -> None:
    board = open_board(":memory:")
    card_id, run_id = running_run(board)

    with refused():
        board.finish_run("worker", run_id, status="success", cost_usd=0.1, duration_ms=duration)

    assert_run_still_open(board, card_id, run_id)


def test_finish_run_refuses_a_session_id_over_200_characters() -> None:
    board = open_board(":memory:")
    card_id, run_id = running_run(board)

    with refused():
        board.finish_run(
            "worker", run_id, status="success", cost_usd=0.1, duration_ms=10, session_id="s" * 201
        )

    assert_run_still_open(board, card_id, run_id)


@pytest.mark.factory_green_ok(reason="200 caractères sont déjà acceptés : limite à préserver")
def test_finish_run_accepts_a_session_id_of_200_characters() -> None:
    board = open_board(":memory:")
    _, run_id = running_run(board)

    run = board.finish_run(
        "worker", run_id, status="success", cost_usd=0.1, duration_ms=10, session_id="s" * 200
    )

    assert run.session_id == "s" * 200


@pytest.mark.factory_green_ok(reason="nan et inf sont déjà refusés : le test garde ce comportement")
@pytest.mark.parametrize("cost", [float("nan"), float("inf")])
def test_finish_run_refuses_a_non_finite_cost(cost: float) -> None:
    board = open_board(":memory:")
    card_id, run_id = running_run(board)

    with refused():
        board.finish_run("worker", run_id, status="success", cost_usd=cost, duration_ms=10)

    assert_run_still_open(board, card_id, run_id)


@pytest.mark.factory_green_ok(reason="False est déjà refusé par la borne gt=0 : le test garde ce refus")
def test_create_card_refuses_a_false_budget() -> None:
    board = open_board(":memory:")

    with refused():
        board.create_card("user", valid_data(max_budget_usd=False))

    assert board.list_cards("user") == []


@pytest.mark.factory_green_ok(reason="False est déjà refusé par la borne gt=0 : le test garde ce refus")
def test_update_card_refuses_a_false_budget() -> None:
    board = open_board(":memory:")
    card = board.create_card("user", valid_data(max_budget_usd=1.5))

    with refused():
        board.update_card("user", card.id, {"max_budget_usd": False})

    assert board.get_card("user", card.id).max_budget_usd == 1.5
