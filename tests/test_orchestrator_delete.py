"""Ticket 07 des comptes : une carte supprimée sort de la file de l'orchestrateur (seam 2, critère 31).

Passage par `Board` et `Orchestrator.reconcile_once()` avec un faux runner. Les règles de la suppression
elle-même (propriétaire, verrou, acteur) se testent par le cœur ; la route `/api` a ses tests dans
`test_api_delete.py`.
"""

from __future__ import annotations

import asyncio
import sqlite3
from pathlib import Path
from typing import Any

import pytest
from orchestrator_fakes import FakeRunner, make_env, settle, step

from app.kanban.errors import ActorNotAllowed, CardLocked, CardNotFound


def run_count(tmp_path: Path, card_id: int) -> int:
    connection = sqlite3.connect(tmp_path / "kanban.db")
    try:
        return int(
            connection.execute("SELECT COUNT(*) FROM runs WHERE card_id = ?", (card_id,)).fetchone()[0]
        )
    finally:
        connection.close()


def expect_refusal(error: type[Exception], call: Any) -> Exception:
    """Appelle `call` et rend l'erreur attendue ; sans `pytest.raises` (F-015)."""
    try:
        call()
    except error as caught:
        return caught
    raise AssertionError(f"{error.__name__} attendue")


@pytest.mark.factory_green_ok(reason="ajout mécanique de owner=, attente inchangée")
def test_a_deleted_card_in_progress_is_never_launched(tmp_path: Path) -> None:
    env = make_env(tmp_path, FakeRunner())
    card = env.submit()
    env.board.delete_card("user", card, owner=env.board.accounts.admin().id)
    asyncio.run(settle(env))
    assert env.runner.requests == []
    assert run_count(tmp_path, card) == 0


@pytest.mark.factory_green_ok(reason="ajout mécanique de owner=, attente inchangée")
def test_a_deleted_card_does_not_hold_back_the_next_card_of_the_queue(tmp_path: Path) -> None:
    env = make_env(tmp_path, FakeRunner())
    deleted = env.submit()
    kept = env.submit()
    env.board.delete_card("user", deleted, owner=env.board.accounts.admin().id)
    asyncio.run(step(env))
    assert [request.workdir.name for request in env.runner.requests] == [str(kept)]
    assert run_count(tmp_path, deleted) == 0


@pytest.mark.factory_green_ok(reason="ajout mécanique de owner=, attente inchangée")
def test_a_card_deleted_between_the_schedule_and_the_start_is_skipped_without_a_run(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, caplog: pytest.LogCaptureFixture
) -> None:
    env = make_env(tmp_path, FakeRunner())
    card = env.submit()
    original = env.board.schedule

    def racing(actor: str, *, since: Any) -> Any:
        view = original(actor, since=since)
        env.board.delete_card("user", card, owner=env.board.accounts.admin().id)
        return view

    monkeypatch.setattr(env.board, "schedule", racing)
    asyncio.run(step(env))
    assert env.runner.requests == []
    assert run_count(tmp_path, card) == 0


@pytest.mark.factory_green_ok(reason="ajout mécanique de owner=, attente inchangée")
def test_start_run_refuses_a_deleted_card_as_an_unknown_card(tmp_path: Path) -> None:
    env = make_env(tmp_path, FakeRunner())
    card = env.submit()
    env.board.delete_card("user", card, owner=env.board.accounts.admin().id)
    error = expect_refusal(CardNotFound, lambda: env.board.start_run("triage", card, "triage"))
    assert str(error) == f"Carte inconnue : {card}."
    assert run_count(tmp_path, card) == 0


@pytest.mark.factory_green_ok(reason="ajout mécanique de owner=, attente inchangée")
def test_a_card_cannot_be_deleted_while_a_run_is_open_and_nothing_changes(tmp_path: Path) -> None:
    env = make_env(tmp_path, FakeRunner())
    card = env.submit()
    env.board.start_run("triage", card, "triage")
    expect_refusal(
        CardLocked, lambda: env.board.delete_card("user", card, owner=env.board.accounts.admin().id)
    )
    assert env.board.get_card("user", card, owner=env.board.accounts.admin().id).id == card
    assert [c.id for c in env.board.list_cards("user", owner=env.board.accounts.admin().id)] == [card]


@pytest.mark.factory_green_ok(reason="ajout mécanique de owner=, attente inchangée")
@pytest.mark.parametrize("actor", ["triage", "worker", "reviewer"])
def test_only_the_user_actor_deletes_a_card(tmp_path: Path, actor: str) -> None:
    env = make_env(tmp_path, FakeRunner())
    card = env.make_card()
    expect_refusal(
        ActorNotAllowed, lambda: env.board.delete_card(actor, card, owner=env.board.accounts.admin().id)
    )
    assert [c.id for c in env.board.list_cards("user", owner=env.board.accounts.admin().id)] == [card]


@pytest.mark.factory_green_ok(reason="ajout mécanique de owner=, attente inchangée")
def test_the_deletion_stamps_the_card_with_the_clock_of_the_board(tmp_path: Path) -> None:
    env = make_env(tmp_path, FakeRunner())
    card = env.make_card()
    deleted = env.board.delete_card("user", card, owner=env.board.accounts.admin().id)
    assert deleted.id == card
    assert deleted.deleted_at == env.clock.now
    assert env.board.list_cards("user", owner=env.board.accounts.admin().id) == []
