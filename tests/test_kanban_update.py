"""Ticket 03 : modifier une carte, revalidée comme à la création (seam 1, base en mémoire)."""

from typing import Any

import pytest

from app.kanban.board import Board
from app.kanban.errors import CardNotFound, EditRefused, InvalidInput, UnknownActor
from app.kanban.sqlite_store import open_board

PARAMS: dict[str, Any] = {
    "task_type": "market_study",
    "subject": "Vélo électrique en France",
    "goal": "Comprendre la taille du marché",
    "audience": "Direction",
    "depth": "summary",
    "output_format": "md",
}

PATHS: dict[str, list[str]] = {
    "todo": [],
    "in_progress": ["in_progress"],
    "needs_info": ["in_progress", "needs_info"],
    "in_review": ["in_progress", "in_review"],
    "done": ["in_progress", "in_review", "done"],
}


def card_in(board: Board, status: str = "todo") -> int:
    data: dict[str, Any] = {
        "role": "report",
        "title": "Carte",
        "description": "Description",
        "params": PARAMS,
        "workflow_override": "Workflow initial",
        "max_budget_usd": 1.5,
    }
    card = board.create_card("user", data)
    for step in PATHS[status]:
        board.move_card("user", card.id, step)
    return card.id


def failed_card(board: Board) -> int:
    """Carte en Échec `too_many_rejections` (trois renvois), préparée par déplacements."""
    card_id = card_in(board, "in_review")
    for _ in range(2):
        board.move_card("user", card_id, "in_progress")
        board.move_card("user", card_id, "in_review")
    board.move_card("user", card_id, "in_progress")
    return card_id


def snapshot(board: Board, card_id: int) -> dict[str, Any]:
    return board.get_card("user", card_id).model_dump()


def test_title_is_updated_and_read_back() -> None:
    board = open_board(":memory:")
    card_id = card_in(board)

    updated = board.update_card("user", card_id, {"title": "Nouveau titre"})

    assert updated.title == "Nouveau titre"
    assert board.get_card("user", card_id).title == "Nouveau titre"


def test_description_is_updated_and_read_back() -> None:
    board = open_board(":memory:")
    card_id = card_in(board)

    board.update_card("user", card_id, {"description": "Nouvelle description"})

    assert board.get_card("user", card_id).description == "Nouvelle description"


def test_workflow_override_is_updated_and_can_be_cleared() -> None:
    board = open_board(":memory:")
    card_id = card_in(board)

    board.update_card("user", card_id, {"workflow_override": "Autre workflow"})
    assert board.get_card("user", card_id).workflow_override == "Autre workflow"

    board.update_card("user", card_id, {"workflow_override": None})
    assert board.get_card("user", card_id).workflow_override is None


def test_budget_is_updated_and_can_be_cleared() -> None:
    board = open_board(":memory:")
    card_id = card_in(board)

    board.update_card("user", card_id, {"max_budget_usd": 3.0})
    assert board.get_card("user", card_id).max_budget_usd == 3.0

    board.update_card("user", card_id, {"max_budget_usd": None})
    assert board.get_card("user", card_id).max_budget_usd is None


def test_update_refreshes_updated_at_and_keeps_created_at() -> None:
    board = open_board(":memory:")
    card_id = card_in(board)
    before = board.get_card("user", card_id)

    updated = board.update_card("user", card_id, {"title": "Autre"})

    assert updated.created_at == before.created_at
    assert updated.updated_at > before.updated_at


def test_a_single_param_is_merged_with_the_others() -> None:
    board = open_board(":memory:")
    card_id = card_in(board)

    updated = board.update_card("user", card_id, {"params": {"subject": "Trottinettes"}})

    assert updated.params.subject == "Trottinettes"
    assert updated.params.task_type == "market_study"
    assert updated.params.goal == "Comprendre la taille du marché"
    assert updated.params.audience == "Direction"
    assert updated.params.depth == "summary"
    assert updated.params.output_format == "md"
    assert board.get_card("user", card_id).params.subject == "Trottinettes"


def test_an_invalid_merged_params_leaves_the_card_unchanged() -> None:
    board = open_board(":memory:")
    card_id = card_in(board)
    before = snapshot(board, card_id)

    with pytest.raises(InvalidInput, match="output_format"):
        board.update_card("user", card_id, {"title": "Titre changé", "params": {"output_format": "odt"}})

    assert snapshot(board, card_id) == before


@pytest.mark.parametrize(
    "changes",
    [
        {"title": ""},
        {"title": "x" * 201},
        {"title": None},
        {"description": ""},
        {"description": "x" * 10_001},
        {"description": None},
        {"params": None},
        {"params": {"subject": "x" * 1_001}},
        {"params": {"subject": ""}},
        {"params": {"task_type": "poem"}},
        {"params": {"depth": "deep"}},
        {"params": {"inconnu": "x"}},
        {"workflow_override": ""},
        {"workflow_override": "x" * 10_001},
    ],
)
def test_an_invalid_change_is_refused_and_the_card_is_unchanged(changes: dict[str, Any]) -> None:
    board = open_board(":memory:")
    card_id = card_in(board)
    before = snapshot(board, card_id)

    with pytest.raises(InvalidInput):
        board.update_card("user", card_id, changes)

    assert snapshot(board, card_id) == before


@pytest.mark.parametrize("budget", [0, 0.0, -1, -0.5, float("inf"), float("-inf"), float("nan")])
def test_a_bad_budget_is_refused_and_the_card_is_unchanged(budget: float) -> None:
    board = open_board(":memory:")
    card_id = card_in(board)
    before = snapshot(board, card_id)

    with pytest.raises(InvalidInput, match="max_budget_usd"):
        board.update_card("user", card_id, {"max_budget_usd": budget})

    assert snapshot(board, card_id) == before


@pytest.mark.parametrize(
    "field",
    ["status", "revision_count", "failed", "failure_reason", "role", "id", "created_at", "inconnu"],
)
def test_a_forbidden_or_unknown_field_is_refused_and_the_card_is_unchanged(field: str) -> None:
    board = open_board(":memory:")
    card_id = card_in(board)
    before = snapshot(board, card_id)

    with pytest.raises(InvalidInput, match=field):
        board.update_card("user", card_id, {"title": "Autre titre", field: "done"})

    assert snapshot(board, card_id) == before


def test_status_cannot_be_changed_through_an_update() -> None:
    board = open_board(":memory:")
    card_id = card_in(board)

    with pytest.raises(InvalidInput):
        board.update_card("user", card_id, {"status": "done"})

    assert board.get_card("user", card_id).status == "todo"


def test_failed_badge_cannot_be_cleared_through_an_update() -> None:
    board = open_board(":memory:")
    card_id = failed_card(board)
    before = snapshot(board, card_id)

    for changes in ({"failed": False}, {"failure_reason": None}, {"revision_count": 0}):
        with pytest.raises(InvalidInput):
            board.update_card("user", card_id, changes)

    assert snapshot(board, card_id) == before


def test_an_empty_change_is_refused() -> None:
    board = open_board(":memory:")
    card_id = card_in(board)

    with pytest.raises(InvalidInput):
        board.update_card("user", card_id, {})


@pytest.mark.parametrize("status", ["todo", "needs_info"])
def test_update_is_permitted_in_todo_and_needs_info(status: str) -> None:
    board = open_board(":memory:")
    card_id = card_in(board, status)

    board.update_card("user", card_id, {"title": "Modifié"})

    card = board.get_card("user", card_id)
    assert card.title == "Modifié"
    assert card.status == status


@pytest.mark.parametrize("status", ["in_progress", "in_review", "done"])
def test_update_is_refused_in_other_columns_and_the_card_is_unchanged(status: str) -> None:
    board = open_board(":memory:")
    card_id = card_in(board, status)
    before = snapshot(board, card_id)

    with pytest.raises(EditRefused, match=status):
        board.update_card("user", card_id, {"title": "Modifié"})

    assert snapshot(board, card_id) == before


def test_a_failed_card_accepts_params_and_budget_changes() -> None:
    board = open_board(":memory:")
    card_id = failed_card(board)

    updated = board.update_card(
        "user", card_id, {"params": {"subject": "Nouveau sujet"}, "max_budget_usd": 5.0}
    )

    assert updated.params.subject == "Nouveau sujet"
    assert updated.max_budget_usd == 5.0
    card = board.get_card("user", card_id)
    assert card.status == "in_progress"
    assert card.failed is True
    assert card.failure_reason == "too_many_rejections"
    assert card.revision_count == 3


def test_an_update_never_touches_status_counter_or_badge() -> None:
    board = open_board(":memory:")
    card_id = failed_card(board)
    before = snapshot(board, card_id)

    board.update_card("user", card_id, {"title": "Titre"})

    after = snapshot(board, card_id)
    for field in ("status", "revision_count", "failed", "failure_reason"):
        assert after[field] == before[field]


def test_unknown_card_is_refused() -> None:
    board = open_board(":memory:")

    with pytest.raises(CardNotFound, match="999"):
        board.update_card("user", 999, {"title": "x"})


def test_unknown_actor_is_refused_and_the_card_is_unchanged() -> None:
    board = open_board(":memory:")
    card_id = card_in(board)
    before = snapshot(board, card_id)

    with pytest.raises(UnknownActor):
        board.update_card("admin", card_id, {"title": "x"})

    assert snapshot(board, card_id) == before


def test_title_with_sql_text_is_stored_verbatim() -> None:
    board = open_board(":memory:")
    card_id = card_in(board)
    title = "x'); DROP TABLE cards;--"

    board.update_card("user", card_id, {"title": title})

    assert board.get_card("user", card_id).title == title
    assert [c.id for c in board.list_cards("user")] == [card_id]
