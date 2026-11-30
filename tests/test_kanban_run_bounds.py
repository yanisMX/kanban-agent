"""Durcissement 2, ticket 01 : coût et durée bornés, messages tronqués (seam 1)."""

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

MAX_DURATION = 604_800_000


def refusal_message(call: Any) -> str:
    """Message de l'`InvalidInput` levé par `call` ; l'absence de refus échoue sur `AssertionError`."""
    try:
        call()
    except InvalidInput as error:
        return str(error)
    except Exception as error:
        raise AssertionError(f"InvalidInput attendu, reçu {type(error).__name__}") from error
    raise AssertionError("InvalidInput attendu : l'appel a été accepté")


def running_run(board: Board) -> tuple[int, int]:
    card_id = board.create_card(
        "user",
        {"role": "report", "title": "Carte", "description": "D", "params": dict(PARAMS)},
        owner=board.accounts.admin().id,
    ).id
    return card_id, board.start_run("worker", card_id, "work").id


def assert_run_still_open(board: Board, card_id: int, run_id: int) -> None:
    """Un refus n'écrit rien : la clôture valide passe ensuite, la carte n'a pas le badge Échec."""
    run = board.finish_run("worker", run_id, status="success", cost_usd=0.1, duration_ms=10)
    assert run.status == "success"
    assert board.get_card("user", card_id, owner=board.accounts.admin().id).failed is False


def finish(board: Board, run_id: int, **kwargs: Any) -> Any:
    args: dict[str, Any] = {"status": "success", "cost_usd": 0.1, "duration_ms": 10}
    args.update(kwargs)
    return board.finish_run("worker", run_id, **args)


@pytest.mark.factory_green_ok(
    reason="les bornes elles-mêmes sont déjà acceptées : comportement à préserver"
)
@pytest.mark.parametrize("cost", [1000, 1000.0])
def test_finish_run_accepts_a_cost_at_the_bound(cost: Any) -> None:
    board = open_board(":memory:")
    _, run_id = running_run(board)

    run = finish(board, run_id, cost_usd=cost)

    assert run.status == "success"
    assert run.cost_usd == cost


@pytest.mark.parametrize("cost", [1000.01, 1001, 1e308, 10**400, 2**63])
def test_finish_run_refuses_a_cost_above_the_bound(cost: Any) -> None:
    board = open_board(":memory:")
    card_id, run_id = running_run(board)

    refusal_message(lambda: finish(board, run_id, cost_usd=cost))

    assert_run_still_open(board, card_id, run_id)


def test_finish_run_cost_refusal_names_the_bound() -> None:
    board = open_board(":memory:")
    _, run_id = running_run(board)

    message = refusal_message(lambda: finish(board, run_id, cost_usd=1000.5))

    assert "1000" in message
    assert "'1000.5'" in message


@pytest.mark.factory_green_ok(reason="la borne elle-même est déjà acceptée : comportement à préserver")
def test_finish_run_accepts_a_duration_at_the_bound() -> None:
    board = open_board(":memory:")
    _, run_id = running_run(board)

    run = finish(board, run_id, duration_ms=MAX_DURATION)

    assert run.duration_ms == MAX_DURATION


@pytest.mark.parametrize("duration", [MAX_DURATION + 1, 2**63, 10**400])
def test_finish_run_refuses_a_duration_above_the_bound(duration: int) -> None:
    board = open_board(":memory:")
    card_id, run_id = running_run(board)

    refusal_message(lambda: finish(board, run_id, duration_ms=duration))

    assert_run_still_open(board, card_id, run_id)


def test_finish_run_duration_refusal_names_the_bound() -> None:
    board = open_board(":memory:")
    _, run_id = running_run(board)

    message = refusal_message(lambda: finish(board, run_id, duration_ms=MAX_DURATION + 1))

    assert "604800000" in message
    assert "'604800001'" in message


def test_finish_run_refuses_a_huge_integer_cost_with_a_short_message() -> None:
    board = open_board(":memory:")
    card_id, run_id = running_run(board)

    message = refusal_message(lambda: finish(board, run_id, cost_usd=10**5000))

    assert len(message) < 300
    assert_run_still_open(board, card_id, run_id)


@pytest.mark.factory_green_ok(reason="ajout mécanique de owner=, attente inchangée")
def test_start_run_clips_a_long_kind_in_its_message() -> None:
    board = open_board(":memory:")
    card_id = board.create_card(
        "user",
        {"role": "report", "title": "C", "description": "D", "params": dict(PARAMS)},
        owner=board.accounts.admin().id,
    ).id

    message = refusal_message(lambda: board.start_run("worker", card_id, "k" * 60))

    assert "'" + "k" * 50 + "…'" in message
    assert "k" * 51 not in message


@pytest.mark.factory_green_ok(
    reason="une valeur courte est déjà citée intacte : comportement à préserver"
)
def test_start_run_keeps_a_short_kind_intact() -> None:
    board = open_board(":memory:")
    card_id = board.create_card(
        "user",
        {"role": "report", "title": "C", "description": "D", "params": dict(PARAMS)},
        owner=board.accounts.admin().id,
    ).id

    message = refusal_message(lambda: board.start_run("worker", card_id, "nope"))

    assert "'nope'" in message


def test_finish_run_clips_a_long_status_in_its_message() -> None:
    board = open_board(":memory:")
    _, run_id = running_run(board)

    message = refusal_message(lambda: finish(board, run_id, status="s" * 60))

    assert "'" + "s" * 50 + "…'" in message
    assert "s" * 51 not in message


@pytest.mark.factory_green_ok(
    reason="une valeur courte est déjà citée intacte : comportement à préserver"
)
def test_finish_run_keeps_a_short_status_intact() -> None:
    board = open_board(":memory:")
    _, run_id = running_run(board)

    message = refusal_message(lambda: finish(board, run_id, status="nope"))

    assert "'nope'" in message


def test_finish_run_clips_a_long_cost_in_its_message() -> None:
    board = open_board(":memory:")
    _, run_id = running_run(board)
    digits = str(10**60)

    message = refusal_message(lambda: finish(board, run_id, cost_usd=10**60))

    assert "'" + digits[:50] + "…'" in message
    assert digits[:51] not in message


def test_finish_run_clips_a_long_duration_in_its_message() -> None:
    board = open_board(":memory:")
    _, run_id = running_run(board)
    digits = str(10**60)

    message = refusal_message(lambda: finish(board, run_id, duration_ms=10**60))

    assert "'" + digits[:50] + "…'" in message
    assert digits[:51] not in message
