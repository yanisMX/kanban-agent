"""Ticket 03 : le nettoyage tolère les dates sans fuseau (seam 2, fichier dans tmp_path)."""

import sqlite3
from pathlib import Path

import pytest

from app.kanban.sqlite_store import open_board

PARAMS = {
    "task_type": "benchmark",
    "subject": "Hébergeurs VPS européens",
    "goal": "Choisir un hébergeur",
    "audience": "Équipe technique",
    "depth": "summary",
    "output_format": "pdf",
}


def seed_running_run(database: Path, started_at: str) -> int:
    """Crée une carte et une exécution `running`, puis réécrit `started_at` en SQL brut."""
    board = open_board(database)
    card = board.create_card(
        "user",
        {"role": "report", "title": "Carte", "description": "Description", "params": PARAMS},
        owner=board.accounts.admin().id,
    )
    run = board.start_run("worker", card.id, "work")
    board.close()
    connection = sqlite3.connect(database)
    connection.execute("UPDATE runs SET started_at = ? WHERE id = ?", (started_at, run.id))
    connection.commit()
    connection.close()
    return card.id


@pytest.mark.factory_green_ok(reason="ajout mécanique de owner=, attente inchangée")
@pytest.mark.parametrize("started_at", ["2026-01-01", "2026-01-01T10:00:00"])
def test_recover_fails_run_with_naive_started_at(tmp_path: Path, started_at: str) -> None:
    database = tmp_path / "kanban.db"
    card_id = seed_running_run(database, started_at)
    board = open_board(database)
    try:
        recovered = board.recover_interrupted_runs("user")
    except TypeError as error:
        raise AssertionError(f"le nettoyage plante sur une date sans fuseau : {error}") from error
    card = board.get_card("user", card_id, owner=board.accounts.admin().id)
    board.close()
    assert len(recovered) == 1
    assert recovered[0].status == "failed"
    assert recovered[0].duration_ms is not None
    assert recovered[0].duration_ms >= 0
    assert card.failed is True
    assert card.failure_reason == "interrupted"


@pytest.mark.factory_green_ok(reason="date avec fuseau, comportement existant du cœur")
@pytest.mark.parametrize("started_at", ["2026-01-01T10:00:00+00:00", "2026-01-01T10:00:00+02:00"])
def test_recover_still_handles_aware_started_at(tmp_path: Path, started_at: str) -> None:
    database = tmp_path / "kanban.db"
    card_id = seed_running_run(database, started_at)
    board = open_board(database)
    recovered = board.recover_interrupted_runs("user")
    card = board.get_card("user", card_id, owner=board.accounts.admin().id)
    board.close()
    assert len(recovered) == 1
    assert recovered[0].status == "failed"
    assert recovered[0].duration_ms is not None
    assert recovered[0].duration_ms > 0
    assert card.failure_reason == "interrupted"
