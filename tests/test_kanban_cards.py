"""Ticket 02 : créer, lister et consulter une carte, persistées en base (seams 1 et 2)."""

import sqlite3
from pathlib import Path
from typing import Any

import pytest

from app.kanban.errors import CardNotFound, InvalidInput, UnknownActor
from app.kanban.sqlite_store import open_board


def valid_data(**overrides: Any) -> dict[str, Any]:
    data: dict[str, Any] = {
        "role": "report",
        "title": "Étude du marché des vélos",
        "description": "Rapport sur le marché français du vélo électrique.",
        "params": {
            "task_type": "market_study",
            "subject": "Vélo électrique en France",
            "goal": "Comprendre la taille du marché",
            "audience": "Direction",
            "depth": "summary",
            "output_format": "md",
        },
    }
    data.update(overrides)
    return data


@pytest.mark.factory_green_ok(reason="ajout mécanique de owner=, attente inchangée")
def test_create_card_starts_in_todo_without_failure() -> None:
    board = open_board(":memory:")
    card = board.create_card("user", valid_data(), owner=board.accounts.admin().id)

    assert card.id >= 1
    assert card.role == "report"
    assert card.title == "Étude du marché des vélos"
    assert card.status == "todo"
    assert card.revision_count == 0
    assert card.failed is False
    assert card.failure_reason is None
    assert card.workflow_override is None
    assert card.max_budget_usd is None
    assert card.params.task_type == "market_study"
    assert card.created_at.tzinfo is not None
    assert card.created_at == card.updated_at


@pytest.mark.factory_green_ok(reason="ajout mécanique de owner=, attente inchangée")
@pytest.mark.parametrize(
    "overrides",
    [
        {"role": "poet"},
        {"params": {**valid_data()["params"], "task_type": "poem"}},
        {"params": {**valid_data()["params"], "output_format": "odt"}},
        {"params": {**valid_data()["params"], "depth": "deep"}},
        {"title": "x" * 201},
        {"title": ""},
        {"description": "x" * 10_001},
        {"params": {**valid_data()["params"], "subject": "x" * 1_001}},
        {"workflow_override": "x" * 10_001},
        {"status": "done"},
    ],
    ids=[
        "role",
        "task_type",
        "output_format",
        "depth",
        "title_too_long",
        "title_empty",
        "description_too_long",
        "subject_too_long",
        "workflow_too_long",
        "unknown_field",
    ],
)
def test_create_card_refuses_invalid_input_and_writes_nothing(overrides: dict[str, Any]) -> None:
    board = open_board(":memory:")
    with pytest.raises(InvalidInput):
        board.create_card("user", valid_data(**overrides), owner=board.accounts.admin().id)

    assert board.list_cards("user", owner=board.accounts.admin().id) == []


@pytest.mark.factory_green_ok(reason="ajout mécanique de owner=, attente inchangée")
def test_create_card_refuses_missing_required_field_with_explicit_message() -> None:
    board = open_board(":memory:")
    data = valid_data()
    del data["title"]

    with pytest.raises(InvalidInput, match="title"):
        board.create_card("user", data, owner=board.accounts.admin().id)

    assert board.list_cards("user", owner=board.accounts.admin().id) == []


@pytest.mark.factory_green_ok(reason="le champ obligatoire est déjà refusé ; seul le champ testé change")
def test_create_card_refuses_missing_param_field() -> None:
    board = open_board(":memory:")
    params = valid_data()["params"]
    del params["task_type"]

    with pytest.raises(InvalidInput, match="task_type"):
        board.create_card("user", valid_data(params=params), owner=board.accounts.admin().id)


@pytest.mark.factory_green_ok(reason="ajout mécanique de owner=, attente inchangée")
def test_create_card_message_names_the_length_limit() -> None:
    board = open_board(":memory:")
    with pytest.raises(InvalidInput, match="title"):
        board.create_card("user", valid_data(title="x" * 201), owner=board.accounts.admin().id)


@pytest.mark.factory_green_ok(reason="ajout mécanique de owner=, attente inchangée")
@pytest.mark.parametrize("budget", [0, -1, -0.5, float("inf"), float("-inf"), float("nan")])
def test_create_card_refuses_non_positive_or_non_finite_budget(budget: float) -> None:
    board = open_board(":memory:")
    with pytest.raises(InvalidInput):
        board.create_card("user", valid_data(max_budget_usd=budget), owner=board.accounts.admin().id)

    assert board.list_cards("user", owner=board.accounts.admin().id) == []


@pytest.mark.factory_green_ok(reason="ajout mécanique de owner=, attente inchangée")
def test_create_card_keeps_valid_budget_and_absent_budget_stays_absent() -> None:
    board = open_board(":memory:")
    with_budget = board.create_card(
        "user", valid_data(max_budget_usd=2.5), owner=board.accounts.admin().id
    )
    without_budget = board.create_card("user", valid_data(), owner=board.accounts.admin().id)

    assert with_budget.max_budget_usd == 2.5
    assert without_budget.max_budget_usd is None


@pytest.mark.factory_green_ok(reason="ajout mécanique de owner=, attente inchangée")
def test_list_cards_returns_all_cards_by_increasing_id() -> None:
    board = open_board(":memory:")
    first = board.create_card("user", valid_data(title="Première"), owner=board.accounts.admin().id)
    second = board.create_card("user", valid_data(title="Deuxième"), owner=board.accounts.admin().id)

    cards = board.list_cards("user", owner=board.accounts.admin().id)

    assert [c.id for c in cards] == [first.id, second.id]
    assert [c.title for c in cards] == ["Première", "Deuxième"]


@pytest.mark.factory_green_ok(reason="ajout mécanique de owner=, attente inchangée")
def test_list_cards_on_empty_board_is_empty() -> None:
    board = open_board(":memory:")
    assert board.list_cards("user", owner=board.accounts.admin().id) == []


@pytest.mark.factory_green_ok(reason="ajout mécanique de owner=, attente inchangée")
def test_list_cards_filters_by_status() -> None:
    board = open_board(":memory:")
    card = board.create_card("user", valid_data(), owner=board.accounts.admin().id)

    assert [c.id for c in board.list_cards("user", status="todo", owner=board.accounts.admin().id)] == [
        card.id
    ]
    assert board.list_cards("user", status="done", owner=board.accounts.admin().id) == []


@pytest.mark.factory_green_ok(reason="ajout mécanique de owner=, attente inchangée")
def test_list_cards_filters_by_role() -> None:
    board = open_board(":memory:")
    card = board.create_card("user", valid_data(), owner=board.accounts.admin().id)

    assert [c.id for c in board.list_cards("user", role="report", owner=board.accounts.admin().id)] == [
        card.id
    ]


@pytest.mark.factory_green_ok(reason="ajout mécanique de owner=, attente inchangée")
def test_list_cards_combines_status_and_role_filters() -> None:
    board = open_board(":memory:")
    card = board.create_card("user", valid_data(), owner=board.accounts.admin().id)

    assert [
        c.id
        for c in board.list_cards("user", status="todo", role="report", owner=board.accounts.admin().id)
    ] == [card.id]
    assert (
        board.list_cards("user", status="in_review", role="report", owner=board.accounts.admin().id)
        == []
    )


@pytest.mark.factory_green_ok(reason="ajout mécanique de owner=, attente inchangée")
@pytest.mark.parametrize(
    ("status", "role"),
    [("archived", None), (None, "poet"), ("todo'; DROP TABLE cards;--", None), ("", None)],
)
def test_list_cards_refuses_filter_outside_the_list(status: str | None, role: str | None) -> None:
    board = open_board(":memory:")
    board.create_card("user", valid_data(), owner=board.accounts.admin().id)

    with pytest.raises(InvalidInput):
        board.list_cards("user", status=status, role=role, owner=board.accounts.admin().id)


@pytest.mark.factory_green_ok(reason="ajout mécanique de owner=, attente inchangée")
def test_get_card_returns_card_with_empty_comment_thread() -> None:
    board = open_board(":memory:")
    created = board.create_card("user", valid_data(), owner=board.accounts.admin().id)

    detail = board.get_card("user", created.id, owner=board.accounts.admin().id)

    assert detail.id == created.id
    assert detail.title == created.title
    assert detail.params == created.params
    assert detail.comments == []


@pytest.mark.factory_green_ok(reason="ajout mécanique de owner=, attente inchangée")
def test_get_card_unknown_id_gives_clear_error_naming_the_id() -> None:
    board = open_board(":memory:")
    with pytest.raises(CardNotFound, match="999"):
        board.get_card("user", 999, owner=board.accounts.admin().id)


@pytest.mark.factory_green_ok(reason="ajout mécanique de owner=, attente inchangée")
def test_sql_injection_in_title_is_stored_verbatim_and_tables_survive(tmp_path: Path) -> None:
    path = tmp_path / "kanban.db"
    title = "x'); DROP TABLE cards;--"
    board = open_board(path)
    try:
        created = board.create_card("user", valid_data(title=title), owner=board.accounts.admin().id)
        board.create_card(
            "user", valid_data(description="'); DROP TABLE comments;--"), owner=board.accounts.admin().id
        )

        assert board.get_card("user", created.id, owner=board.accounts.admin().id).title == title
        assert len(board.list_cards("user", owner=board.accounts.admin().id)) == 2
    finally:
        board.close()

    conn = sqlite3.connect(path)
    try:
        tables = {r[0] for r in conn.execute("SELECT name FROM sqlite_master WHERE type = 'table'")}
    finally:
        conn.close()
    assert {"cards", "comments", "runs"} <= tables


@pytest.mark.factory_green_ok(reason="ajout mécanique de owner=, attente inchangée")
@pytest.mark.parametrize("actor", ["admin", "", "USER", "root"])
def test_unknown_actor_is_refused_on_every_operation(actor: str) -> None:
    board = open_board(":memory:")
    card = board.create_card("user", valid_data(), owner=board.accounts.admin().id)

    with pytest.raises(UnknownActor):
        board.create_card(actor, valid_data(), owner=board.accounts.admin().id)
    with pytest.raises(UnknownActor):
        board.list_cards(actor, owner=board.accounts.admin().id)
    with pytest.raises(UnknownActor):
        board.get_card(actor, card.id, owner=board.accounts.admin().id)

    assert len(board.list_cards("user", owner=board.accounts.admin().id)) == 1


@pytest.mark.factory_green_ok(reason="ajout mécanique de owner=, attente inchangée")
def test_each_known_actor_can_create_a_card() -> None:
    board = open_board(":memory:")
    for actor in ("user", "triage", "worker", "reviewer"):
        board.create_card(actor, valid_data(), owner=board.accounts.admin().id)

    assert len(board.list_cards("user", owner=board.accounts.admin().id)) == 4


@pytest.mark.factory_green_ok(reason="ajout mécanique de owner=, attente inchangée")
def test_cards_survive_close_and_reopen_of_a_file_database(tmp_path: Path) -> None:
    path = tmp_path / "kanban.db"
    first = open_board(path)
    created = first.create_card("user", valid_data(max_budget_usd=1.5), owner=first.accounts.admin().id)
    first.close()

    second = open_board(path)
    try:
        cards = second.list_cards("user", owner=second.accounts.admin().id)
        assert [c.id for c in cards] == [created.id]
        assert cards[0] == created
        assert (
            second.get_card("user", created.id, owner=second.accounts.admin().id).title == created.title
        )
    finally:
        second.close()


@pytest.mark.factory_green_ok(reason="ajout mécanique de owner=, attente inchangée")
def test_file_database_is_in_wal_mode_with_the_three_tables(tmp_path: Path) -> None:
    path = tmp_path / "nested" / "kanban.db"
    board = open_board(path)
    try:
        board.create_card("user", valid_data(), owner=board.accounts.admin().id)

        conn = sqlite3.connect(path)
        try:
            mode = conn.execute("PRAGMA journal_mode").fetchone()[0]
            tables = {r[0] for r in conn.execute("SELECT name FROM sqlite_master WHERE type = 'table'")}
        finally:
            conn.close()
    finally:
        board.close()

    assert mode == "wal"
    assert {"cards", "comments", "runs"} <= tables
