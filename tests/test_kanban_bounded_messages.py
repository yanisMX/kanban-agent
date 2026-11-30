"""Durcissement ticket 01 : les messages InvalidInput bornent les valeurs reçues (seam 1)."""

import re
from typing import Any

import pytest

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


def valid_data(**extra: Any) -> dict[str, Any]:
    return {
        "role": "report",
        "title": "Carte",
        "description": "Description",
        "params": dict(PARAMS),
        **extra,
    }


def board_with_card() -> tuple[Any, int]:
    board = open_board(":memory:")
    return board, board.create_card("user", valid_data(), owner=board.accounts.admin().id).id


@pytest.mark.factory_green_ok(reason="ajout mécanique de owner=, attente inchangée")
def test_update_card_truncates_a_long_unknown_field_name() -> None:
    board, card_id = board_with_card()

    with pytest.raises(InvalidInput) as raised:
        board.update_card("user", card_id, {"n" * 300: 1}, owner=board.accounts.admin().id)

    message = str(raised.value)
    assert "n" * 50 + "…" in message
    assert "n" * 51 not in message


@pytest.mark.factory_green_ok(
    reason="un nom court revient déjà intact : comportement existant à préserver"
)
def test_update_card_keeps_a_short_unknown_field_name_intact() -> None:
    board, card_id = board_with_card()
    name = "n" * 50

    with pytest.raises(InvalidInput) as raised:
        board.update_card("user", card_id, {name: 1}, owner=board.accounts.admin().id)

    message = str(raised.value)
    assert name in message
    assert "…" not in message


@pytest.mark.factory_green_ok(
    reason="le message nomme déjà les champs modifiables : comportement existant à préserver"
)
def test_update_card_message_still_names_the_editable_fields() -> None:
    board, card_id = board_with_card()

    with pytest.raises(InvalidInput) as raised:
        board.update_card("user", card_id, {"n" * 300: 1}, owner=board.accounts.admin().id)

    message = str(raised.value)
    for field in ("title", "description", "params", "workflow_override", "max_budget_usd"):
        assert field in message


@pytest.mark.factory_green_ok(reason="ajout mécanique de owner=, attente inchangée")
@pytest.mark.parametrize("name", ["status", "role"])
def test_list_cards_truncates_a_long_filter_value(name: str) -> None:
    board = open_board(":memory:")

    with pytest.raises(InvalidInput) as raised:
        board.list_cards("user", **{name: "v" * 300}, owner=board.accounts.admin().id)

    message = str(raised.value)
    assert "v" * 50 + "…" in message
    assert "v" * 51 not in message


@pytest.mark.factory_green_ok(
    reason="le message nomme déjà le filtre et les valeurs permises : comportement existant à préserver"
)
def test_list_cards_filter_message_still_names_the_filter_and_allowed_values() -> None:
    board = open_board(":memory:")

    with pytest.raises(InvalidInput) as raised:
        board.list_cards("user", status="v" * 300, owner=board.accounts.admin().id)

    message = str(raised.value)
    assert "status" in message
    for allowed in ("todo", "in_progress", "needs_info", "in_review", "done"):
        assert allowed in message


@pytest.mark.factory_green_ok(
    reason="une valeur courte revient déjà intacte : comportement existant à préserver"
)
def test_list_cards_keeps_a_short_filter_value_intact() -> None:
    board = open_board(":memory:")
    value = "v" * 50

    with pytest.raises(InvalidInput) as raised:
        board.list_cards("user", status=value, owner=board.accounts.admin().id)

    message = str(raised.value)
    assert value in message
    assert "…" not in message


@pytest.mark.factory_green_ok(reason="ajout mécanique de owner=, attente inchangée")
def test_move_card_truncates_a_long_requested_status() -> None:
    board, card_id = board_with_card()

    with pytest.raises(InvalidInput) as raised:
        board.move_card("user", card_id, "s" * 300, owner=board.accounts.admin().id)

    message = str(raised.value)
    assert "s" * 50 + "…" in message
    assert "s" * 51 not in message


@pytest.mark.factory_green_ok(
    reason="un statut court revient déjà intact : comportement existant à préserver"
)
def test_move_card_keeps_a_short_requested_status_intact() -> None:
    board, card_id = board_with_card()

    with pytest.raises(InvalidInput) as raised:
        board.move_card("user", card_id, "archived", owner=board.accounts.admin().id)

    message = str(raised.value)
    assert "archived" in message
    assert "…" not in message


@pytest.mark.factory_green_ok(reason="ajout mécanique de owner=, attente inchangée")
def test_create_card_truncates_a_long_unknown_field_path() -> None:
    board = open_board(":memory:")

    with pytest.raises(InvalidInput) as raised:
        board.create_card("user", valid_data(**{"f" * 300: 1}), owner=board.accounts.admin().id)

    message = str(raised.value)
    assert "f" * 50 + "…" in message
    assert "f" * 51 not in message


@pytest.mark.factory_green_ok(reason="ajout mécanique de owner=, attente inchangée")
def test_create_card_lists_at_most_ten_errors_then_counts_the_omitted() -> None:
    board = open_board(":memory:")
    extras = {f"extra_{i:02d}": 1 for i in range(15)}

    with pytest.raises(InvalidInput) as raised:
        board.create_card("user", valid_data(**extras), owner=board.accounts.admin().id)

    message = str(raised.value)
    assert len(re.findall(r"extra_\d\d", message)) == 10
    assert re.search(r"\b5\b", message)
    assert board.list_cards("user", owner=board.accounts.admin().id) == []


@pytest.mark.factory_green_ok(
    reason="dix erreurs tiennent déjà dans la limite : comportement existant à préserver"
)
def test_create_card_with_ten_errors_omits_nothing() -> None:
    board = open_board(":memory:")
    extras = {f"extra_{i:02d}": 1 for i in range(10)}

    with pytest.raises(InvalidInput) as raised:
        board.create_card("user", valid_data(**extras), owner=board.accounts.admin().id)

    assert len(re.findall(r"extra_\d\d", str(raised.value))) == 10
