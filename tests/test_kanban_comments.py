"""Ticket 05 : commenter une carte sous l'identité de l'acteur (seam 1, base en mémoire)."""

import inspect
from typing import Any

import pytest

from app.kanban.board import Board
from app.kanban.errors import CardNotFound, InvalidInput, UnknownActor
from app.kanban.sqlite_store import open_board

PARAMS = {
    "task_type": "market_study",
    "subject": "Vélo électrique en France",
    "goal": "Comprendre la taille du marché",
    "audience": "Direction",
    "depth": "summary",
    "output_format": "md",
}


def new_card(board: Board) -> int:
    data: dict[str, Any] = {
        "role": "report",
        "title": "Carte",
        "description": "Description",
        "params": PARAMS,
    }
    return board.create_card("user", data, owner=board.accounts.admin().id).id


def test_comment_author_is_the_acting_actor() -> None:
    board = open_board(":memory:")
    card_id = new_card(board)

    comment = board.add_comment(
        "reviewer", card_id, "Il manque une source.", owner=board.accounts.admin().id
    )

    assert comment.author == "reviewer"
    assert comment.card_id == card_id
    assert comment.body == "Il manque une source."
    assert (
        board.get_card("user", card_id, owner=board.accounts.admin().id).comments[0].author == "reviewer"
    )


@pytest.mark.factory_green_ok(reason="la signature du squelette est déjà sans argument d'auteur")
def test_add_comment_takes_no_author_argument() -> None:
    parameters = list(inspect.signature(Board.add_comment).parameters)

    assert parameters == ["self", "actor", "card_id", "body", "owner"]


def test_comments_are_returned_in_chronological_order() -> None:
    board = open_board(":memory:")
    card_id = new_card(board)

    for actor, body in [("user", "un"), ("triage", "deux"), ("worker", "trois")]:
        board.add_comment(actor, card_id, body, owner=board.accounts.admin().id)

    thread = board.get_card("user", card_id, owner=board.accounts.admin().id).comments
    assert [(c.author, c.body) for c in thread] == [
        ("user", "un"),
        ("triage", "deux"),
        ("worker", "trois"),
    ]
    assert [c.id for c in thread] == sorted(c.id for c in thread)


def test_comments_stay_on_their_own_card() -> None:
    board = open_board(":memory:")
    first, second = new_card(board), new_card(board)

    board.add_comment("user", first, "pour la première", owner=board.accounts.admin().id)

    assert board.get_card("user", second, owner=board.accounts.admin().id).comments == []


def test_comment_body_is_stripped() -> None:
    board = open_board(":memory:")
    card_id = new_card(board)

    comment = board.add_comment("user", card_id, "  bonjour \n", owner=board.accounts.admin().id)

    assert comment.body == "bonjour"


def test_comment_of_maximum_length_is_accepted() -> None:
    board = open_board(":memory:")
    card_id = new_card(board)

    comment = board.add_comment("user", card_id, "x" * 10_000, owner=board.accounts.admin().id)

    assert len(comment.body) == 10_000


@pytest.mark.parametrize("body", ["", "   ", "\n\t "])
def test_empty_comment_is_refused_and_nothing_is_written(body: str) -> None:
    board = open_board(":memory:")
    card_id = new_card(board)

    with pytest.raises(InvalidInput):
        board.add_comment("user", card_id, body, owner=board.accounts.admin().id)

    assert board.get_card("user", card_id, owner=board.accounts.admin().id).comments == []


def test_too_long_comment_is_refused_and_nothing_is_written() -> None:
    board = open_board(":memory:")
    card_id = new_card(board)

    with pytest.raises(InvalidInput, match="10"):
        board.add_comment("user", card_id, "x" * 10_001, owner=board.accounts.admin().id)

    assert board.get_card("user", card_id, owner=board.accounts.admin().id).comments == []


def test_commenting_an_unknown_card_names_the_identifier() -> None:
    board = open_board(":memory:")

    with pytest.raises(CardNotFound, match="999"):
        board.add_comment("user", 999, "bonjour", owner=board.accounts.admin().id)


@pytest.mark.parametrize("actor", ["admin", "", "USER"])
def test_unknown_actor_cannot_comment_and_nothing_is_written(actor: str) -> None:
    board = open_board(":memory:")
    card_id = new_card(board)

    with pytest.raises(UnknownActor):
        board.add_comment(actor, card_id, "bonjour", owner=board.accounts.admin().id)

    assert board.get_card("user", card_id, owner=board.accounts.admin().id).comments == []
