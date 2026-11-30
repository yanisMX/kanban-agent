"""Ticket 04 : déplacer une carte selon la machine à états (seam 1, base en mémoire)."""

from typing import Any

import pytest

from app.kanban.board import Board
from app.kanban.errors import CardNotFound, InvalidInput, TransitionRefused, UnknownActor
from app.kanban.sqlite_store import open_board

PARAMS = {
    "task_type": "market_study",
    "subject": "Vélo électrique en France",
    "goal": "Comprendre la taille du marché",
    "audience": "Direction",
    "depth": "summary",
    "output_format": "md",
}

# Chemins depuis « todo » vers chaque statut, sans Échec.
PATHS: dict[str, list[str]] = {
    "todo": [],
    "in_progress": ["in_progress"],
    "needs_info": ["in_progress", "needs_info"],
    "in_review": ["in_progress", "in_review"],
    "done": ["in_progress", "in_review", "done"],
}

STATUSES = list(PATHS)


def card_in(board: Board, status: str) -> int:
    data: dict[str, Any] = {
        "role": "report",
        "title": "Carte",
        "description": "Description",
        "params": PARAMS,
    }
    card = board.create_card("user", data, owner=board.accounts.admin().id)
    for step in PATHS[status]:
        board.move_card("user", card.id, step, owner=board.accounts.admin().id)
    return card.id


def failed_card(board: Board) -> int:
    """Carte en Échec `too_many_rejections` (trois renvois), en `in_progress`."""
    card_id = card_in(board, "in_review")
    board.move_card("user", card_id, "in_progress", owner=board.accounts.admin().id)
    board.move_card("user", card_id, "in_review", owner=board.accounts.admin().id)
    board.move_card("user", card_id, "in_progress", owner=board.accounts.admin().id)
    board.move_card("user", card_id, "in_review", owner=board.accounts.admin().id)
    board.move_card("user", card_id, "in_progress", owner=board.accounts.admin().id)
    return card_id


ALLOWED = [
    ("todo", "in_progress"),
    ("in_progress", "needs_info"),
    ("in_progress", "in_review"),
    ("needs_info", "todo"),
    ("needs_info", "in_progress"),
    ("in_review", "done"),
    ("in_review", "in_progress"),
]


@pytest.mark.factory_green_ok(reason="ajout mécanique de owner=, attente inchangée")
@pytest.mark.parametrize(("source", "target"), ALLOWED)
def test_permitted_transition_is_accepted(source: str, target: str) -> None:
    board = open_board(":memory:")
    card_id = card_in(board, source)

    moved = board.move_card("user", card_id, target, owner=board.accounts.admin().id)

    assert moved.status == target
    assert board.get_card("user", card_id, owner=board.accounts.admin().id).status == target


@pytest.mark.factory_green_ok(reason="ajout mécanique de owner=, attente inchangée")
def test_needs_info_goes_back_to_in_progress_without_counting_a_rejection() -> None:
    board = open_board(":memory:")
    card_id = card_in(board, "needs_info")

    moved = board.move_card("user", card_id, "in_progress", owner=board.accounts.admin().id)

    assert moved.status == "in_progress"
    assert moved.revision_count == 0
    assert moved.failed is False


@pytest.mark.factory_green_ok(reason="ajout mécanique de owner=, attente inchangée")
def test_move_updates_updated_at() -> None:
    board = open_board(":memory:")
    card_id = card_in(board, "todo")
    before = board.get_card("user", card_id, owner=board.accounts.admin().id).updated_at

    moved = board.move_card("user", card_id, "in_progress", owner=board.accounts.admin().id)

    assert moved.updated_at > before


FORBIDDEN = [
    ("todo", "done"),
    ("todo", "in_review"),
    ("todo", "needs_info"),
    ("todo", "todo"),
    ("in_progress", "todo"),
    ("in_progress", "done"),
    ("in_progress", "in_progress"),
    ("needs_info", "done"),
    ("needs_info", "in_review"),
    ("in_review", "todo"),
    ("in_review", "needs_info"),
    ("done", "todo"),
    ("done", "in_progress"),
    ("done", "needs_info"),
    ("done", "in_review"),
    ("done", "done"),
]


@pytest.mark.factory_green_ok(reason="ajout mécanique de owner=, attente inchangée")
@pytest.mark.parametrize(("source", "target"), FORBIDDEN)
def test_forbidden_transition_is_refused_and_card_is_unchanged(source: str, target: str) -> None:
    board = open_board(":memory:")
    card_id = card_in(board, source)
    before = board.get_card("user", card_id, owner=board.accounts.admin().id)

    with pytest.raises(TransitionRefused):
        board.move_card("user", card_id, target, owner=board.accounts.admin().id)

    assert board.get_card("user", card_id, owner=board.accounts.admin().id) == before


@pytest.mark.factory_green_ok(reason="ajout mécanique de owner=, attente inchangée")
def test_refusal_message_lists_current_requested_and_possible_statuses() -> None:
    board = open_board(":memory:")
    card_id = card_in(board, "in_progress")

    with pytest.raises(TransitionRefused) as raised:
        board.move_card("user", card_id, "done", owner=board.accounts.admin().id)

    message = str(raised.value)
    assert "in_progress" in message
    assert "done" in message
    assert "needs_info" in message
    assert "in_review" in message


@pytest.mark.factory_green_ok(reason="ajout mécanique de owner=, attente inchangée")
def test_leaving_done_refusal_says_no_transition_is_possible() -> None:
    board = open_board(":memory:")
    card_id = card_in(board, "done")

    with pytest.raises(TransitionRefused) as raised:
        board.move_card("user", card_id, "todo", owner=board.accounts.admin().id)

    assert "done" in str(raised.value)
    assert "todo" in str(raised.value)


@pytest.mark.factory_green_ok(reason="ajout mécanique de owner=, attente inchangée")
def test_two_rejections_are_accepted_and_counted() -> None:
    board = open_board(":memory:")
    card_id = card_in(board, "in_review")

    first = board.move_card("user", card_id, "in_progress", owner=board.accounts.admin().id)
    assert (first.status, first.revision_count, first.failed) == ("in_progress", 1, False)

    board.move_card("user", card_id, "in_review", owner=board.accounts.admin().id)
    second = board.move_card("user", card_id, "in_progress", owner=board.accounts.admin().id)
    assert (second.status, second.revision_count, second.failed) == ("in_progress", 2, False)
    assert second.failure_reason is None


@pytest.mark.factory_green_ok(reason="ajout mécanique de owner=, attente inchangée")
def test_third_rejection_is_accepted_and_sets_the_failure_badge() -> None:
    board = open_board(":memory:")
    card_id = failed_card(board)

    card = board.get_card("user", card_id, owner=board.accounts.admin().id)

    assert card.status == "in_progress"
    assert card.revision_count == 3
    assert card.failed is True
    assert card.failure_reason == "too_many_rejections"


@pytest.mark.factory_green_ok(reason="ajout mécanique de owner=, attente inchangée")
def test_acceptance_in_review_to_done_does_not_count_a_rejection() -> None:
    board = open_board(":memory:")
    card_id = card_in(board, "in_review")
    board.move_card("user", card_id, "in_progress", owner=board.accounts.admin().id)
    board.move_card("user", card_id, "in_review", owner=board.accounts.admin().id)

    done = board.move_card("user", card_id, "done", owner=board.accounts.admin().id)

    assert done.revision_count == 1
    assert done.failed is False


@pytest.mark.factory_green_ok(reason="ajout mécanique de owner=, attente inchangée")
@pytest.mark.parametrize("target", ["needs_info", "in_review", "done"])
def test_failed_card_refuses_other_transitions(target: str) -> None:
    board = open_board(":memory:")
    card_id = failed_card(board)
    before = board.get_card("user", card_id, owner=board.accounts.admin().id)

    with pytest.raises(TransitionRefused) as raised:
        board.move_card("user", card_id, target, owner=board.accounts.admin().id)

    assert "todo" in str(raised.value)
    assert "in_progress" in str(raised.value)
    assert board.get_card("user", card_id, owner=board.accounts.admin().id) == before


@pytest.mark.factory_green_ok(reason="ajout mécanique de owner=, attente inchangée")
@pytest.mark.parametrize("target", ["todo", "in_progress"])
def test_acknowledging_a_failure_clears_badge_and_counter(target: str) -> None:
    board = open_board(":memory:")
    card_id = failed_card(board)

    card = board.move_card("user", card_id, target, owner=board.accounts.admin().id)

    assert card.status == target
    assert card.failed is False
    assert card.failure_reason is None
    assert card.revision_count == 0
    assert board.get_card("user", card_id, owner=board.accounts.admin().id).failed is False


@pytest.mark.factory_green_ok(reason="ajout mécanique de owner=, attente inchangée")
def test_counter_restarts_from_zero_after_acknowledgement() -> None:
    board = open_board(":memory:")
    card_id = failed_card(board)
    board.move_card("user", card_id, "in_progress", owner=board.accounts.admin().id)
    board.move_card("user", card_id, "in_review", owner=board.accounts.admin().id)

    card = board.move_card("user", card_id, "in_progress", owner=board.accounts.admin().id)

    assert card.revision_count == 1
    assert card.failed is False


@pytest.mark.factory_green_ok(reason="ajout mécanique de owner=, attente inchangée")
def test_move_unknown_card_raises_card_not_found() -> None:
    board = open_board(":memory:")

    with pytest.raises(CardNotFound):
        board.move_card("user", 999, "in_progress", owner=board.accounts.admin().id)


@pytest.mark.factory_green_ok(reason="ajout mécanique de owner=, attente inchangée")
def test_move_to_unknown_status_raises_invalid_input() -> None:
    board = open_board(":memory:")
    card_id = card_in(board, "todo")

    with pytest.raises(InvalidInput):
        board.move_card("user", card_id, "archived", owner=board.accounts.admin().id)


@pytest.mark.factory_green_ok(reason="ajout mécanique de owner=, attente inchangée")
def test_move_with_unknown_actor_raises_unknown_actor() -> None:
    board = open_board(":memory:")
    card_id = card_in(board, "todo")

    with pytest.raises(UnknownActor):
        board.move_card("admin", card_id, "in_progress", owner=board.accounts.admin().id)
