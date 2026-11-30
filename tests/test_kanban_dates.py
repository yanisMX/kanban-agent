"""Ticket 03 : dates lues d'une seule façon, démarrage robuste (seams 2 et 3)."""

import asyncio
import sqlite3
from datetime import UTC, datetime
from pathlib import Path

import pytest

from app.kanban.mcp_server import create_server
from app.kanban.sqlite_store import open_board

PARAMS = {
    "task_type": "benchmark",
    "subject": "Hébergeurs VPS européens",
    "goal": "Choisir un hébergeur",
    "audience": "Équipe technique",
    "depth": "summary",
    "output_format": "pdf",
}
UNREADABLE = ["pas une date", "", b"\x00\xff\xfe"]
IDS = ["texte", "vide", "blob"]


def seed_card(database: Path) -> int:
    board = open_board(database)
    card = board.create_card(
        "user",
        {"role": "report", "title": "Carte", "description": "D", "params": PARAMS},
        owner=board.accounts.admin().id,
    )
    board.close()
    return card.id


def rewrite(database: Path, sql: str, args: tuple[object, ...]) -> None:
    connection = sqlite3.connect(database)
    connection.execute(sql, args)
    connection.commit()
    connection.close()


def seed_running_run(database: Path, started_at: str | bytes) -> int:
    board = open_board(database)
    card = board.create_card(
        "user",
        {"role": "report", "title": "Carte", "description": "D", "params": PARAMS},
        owner=board.accounts.admin().id,
    )
    run = board.start_run("worker", card.id, "work")
    board.close()
    rewrite(database, "UPDATE runs SET started_at = ? WHERE id = ?", (started_at, run.id))
    return card.id


def stored_started_at(database: Path) -> object:
    connection = sqlite3.connect(database)
    value = connection.execute("SELECT started_at FROM runs").fetchone()[0]
    connection.close()
    return value


@pytest.mark.factory_green_ok(reason="ajout mécanique de owner=, attente inchangée")
def test_card_dates_without_timezone_are_read_as_utc(tmp_path: Path) -> None:
    database = tmp_path / "kanban.db"
    card_id = seed_card(database)
    rewrite(
        database,
        "UPDATE cards SET created_at = ?, updated_at = ? WHERE id = ?",
        ("2026-01-01T10:00:00", "2026-02-03T04:05:06", card_id),
    )
    board = open_board(database)
    card = board.get_card("user", card_id, owner=board.accounts.admin().id)
    listed = board.list_cards("user", owner=board.accounts.admin().id)
    board.close()
    assert card.created_at == datetime(2026, 1, 1, 10, 0, 0, tzinfo=UTC)
    assert card.updated_at == datetime(2026, 2, 3, 4, 5, 6, tzinfo=UTC)
    assert card.created_at.tzinfo is not None
    assert all(item.created_at.tzinfo is not None for item in listed)


@pytest.mark.factory_green_ok(reason="ajout mécanique de owner=, attente inchangée")
def test_comment_date_without_timezone_is_read_as_utc(tmp_path: Path) -> None:
    database = tmp_path / "kanban.db"
    card_id = seed_card(database)
    board = open_board(database)
    board.add_comment("user", card_id, "Bonjour", owner=board.accounts.admin().id)
    board.close()
    rewrite(database, "UPDATE comments SET created_at = ?", ("2026-01-01T10:00:00",))
    board = open_board(database)
    comment = board.get_card("user", card_id, owner=board.accounts.admin().id).comments[0]
    board.close()
    assert comment.created_at == datetime(2026, 1, 1, 10, 0, 0, tzinfo=UTC)


@pytest.mark.factory_green_ok(reason="ajout mécanique de owner=, attente inchangée")
@pytest.mark.parametrize("started_at", UNREADABLE, ids=IDS)
def test_recover_fails_run_with_unreadable_started_at(tmp_path: Path, started_at: str | bytes) -> None:
    database = tmp_path / "kanban.db"
    card_id = seed_running_run(database, started_at)
    board = open_board(database)
    try:
        recovered = board.recover_interrupted_runs("user")
    except Exception as error:
        raise AssertionError(f"le nettoyage plante sur une date illisible : {error!r}") from error
    card = board.get_card("user", card_id, owner=board.accounts.admin().id)
    second = board.recover_interrupted_runs("user")
    board.close()
    assert len(recovered) == 1
    assert recovered[0].status == "failed"
    assert recovered[0].duration_ms == 0
    assert card.failed is True
    assert card.failure_reason == "interrupted"
    assert second == []
    assert stored_started_at(database) == started_at


@pytest.mark.factory_green_ok(reason="ajout mécanique de owner=, attente inchangée")
@pytest.mark.parametrize("started_at", UNREADABLE, ids=IDS)
def test_server_starts_on_unreadable_started_at(tmp_path: Path, started_at: str | bytes) -> None:
    database = tmp_path / "kanban.db"
    card_id = seed_running_run(database, started_at)
    env = {"KANBAN_ACTOR": "user", "KANBAN_DB": str(database)}
    try:
        server = create_server(env)
    except Exception as error:
        raise AssertionError(f"le serveur ne démarre pas : {error!r}") from error
    asyncio.run(server.call_tool("get_card", {"id": card_id}))
    board = open_board(database)
    card = board.get_card("user", card_id, owner=board.accounts.admin().id)
    board.close()
    assert card.failed is True
    assert card.failure_reason == "interrupted"
    assert stored_started_at(database) == started_at
