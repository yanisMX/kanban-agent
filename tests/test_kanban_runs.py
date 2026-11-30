"""Ticket 06 : exécutions d'une carte et verrou (seam 1 en mémoire, seam 2 sur fichier)."""

import sqlite3
import threading
from pathlib import Path
from typing import Any

import pytest

from app.kanban.board import Board
from app.kanban.errors import (
    CardFailed,
    CardLocked,
    CardNotFound,
    InvalidInput,
    RunNotFound,
    RunNotRunning,
    UnknownActor,
)
from app.kanban.sqlite_store import open_board

PARAMS = {
    "task_type": "benchmark",
    "subject": "Hébergeurs VPS européens",
    "goal": "Choisir un hébergeur",
    "audience": "Équipe technique",
    "depth": "summary",
    "output_format": "pdf",
}


def new_card(board: Board) -> int:
    data: dict[str, Any] = {
        "role": "report",
        "title": "Carte",
        "description": "Description",
        "params": PARAMS,
    }
    return board.create_card("user", data, owner=board.accounts.admin().id).id


@pytest.fixture
def board() -> Board:
    return open_board(":memory:")


def test_start_run_creates_a_running_run(board: Board) -> None:
    card_id = new_card(board)
    run = board.start_run("worker", card_id, "work")
    assert run.card_id == card_id
    assert run.kind == "work"
    assert run.status == "running"
    assert run.ended_at is None


@pytest.mark.factory_green_ok(reason="ajout mécanique de owner=, attente inchangée")
def test_update_is_refused_while_a_run_is_running(board: Board) -> None:
    card_id = new_card(board)
    run = board.start_run("worker", card_id, "work")
    with pytest.raises(CardLocked, match=str(run.id)):
        board.update_card("user", card_id, {"title": "Nouveau"}, owner=board.accounts.admin().id)
    assert board.get_card("user", card_id, owner=board.accounts.admin().id).title == "Carte"


@pytest.mark.factory_green_ok(reason="ajout mécanique de owner=, attente inchangée")
def test_move_is_refused_while_a_run_is_running(board: Board) -> None:
    card_id = new_card(board)
    run = board.start_run("worker", card_id, "work")
    with pytest.raises(CardLocked, match=str(run.id)):
        board.move_card("user", card_id, "in_progress", owner=board.accounts.admin().id)
    assert board.get_card("user", card_id, owner=board.accounts.admin().id).status == "todo"


def test_comment_is_still_allowed_while_a_run_is_running(board: Board) -> None:
    card_id = new_card(board)
    board.start_run("worker", card_id, "work")
    comment = board.add_comment(
        "worker", card_id, "Je travaille dessus", owner=board.accounts.admin().id
    )
    assert comment.author == "worker"


def test_second_start_on_a_running_card_is_refused(board: Board) -> None:
    card_id = new_card(board)
    board.start_run("worker", card_id, "work")
    with pytest.raises(CardLocked):
        board.start_run("worker", card_id, "work")


def test_runs_on_different_cards_are_independent(board: Board) -> None:
    first = board.start_run("worker", new_card(board), "work")
    second = board.start_run("worker", new_card(board), "triage")
    assert first.id != second.id


def test_start_run_is_refused_on_a_failed_card(board: Board) -> None:
    card_id = new_card(board)
    run = board.start_run("worker", card_id, "work")
    board.finish_run("worker", run.id, status="failed", cost_usd=0.1, duration_ms=10)
    with pytest.raises(CardFailed, match="error"):
        board.start_run("worker", card_id, "work")


def test_start_run_rejects_unknown_kind_and_unknown_card(board: Board) -> None:
    card_id = new_card(board)
    with pytest.raises(InvalidInput, match="kind|triage"):
        board.start_run("worker", card_id, "dance")
    with pytest.raises(CardNotFound, match="999"):
        board.start_run("worker", 999, "work")


def test_run_operations_check_the_actor(board: Board) -> None:
    card_id = new_card(board)
    with pytest.raises(UnknownActor):
        board.start_run("admin", card_id, "work")
    run = board.start_run("worker", card_id, "work")
    with pytest.raises(UnknownActor):
        board.finish_run("admin", run.id, status="success", cost_usd=0, duration_ms=0)
    with pytest.raises(UnknownActor):
        board.recover_interrupted_runs("admin")


@pytest.mark.factory_green_ok(reason="ajout mécanique de owner=, attente inchangée")
def test_finish_success_records_cost_and_duration_and_unlocks(board: Board) -> None:
    card_id = new_card(board)
    run = board.start_run("worker", card_id, "work")
    done = board.finish_run(
        "worker", run.id, status="success", cost_usd=0.42, duration_ms=1500, session_id="s-1"
    )
    assert done.status == "success"
    assert done.cost_usd == 0.42
    assert done.duration_ms == 1500
    assert done.session_id == "s-1"
    assert done.ended_at is not None
    card = board.get_card("user", card_id, owner=board.accounts.admin().id)
    assert card.failed is False
    assert card.failure_reason is None
    assert (
        board.move_card("user", card_id, "in_progress", owner=board.accounts.admin().id).status
        == "in_progress"
    )


@pytest.mark.factory_green_ok(reason="ajout mécanique de owner=, attente inchangée")
@pytest.mark.parametrize(
    ("status", "reason"),
    [("failed", "error"), ("budget_exceeded", "budget_exceeded"), ("max_turns", "max_turns")],
)
def test_finish_with_a_failure_status_sets_the_card_badge(
    board: Board, status: str, reason: str
) -> None:
    card_id = new_card(board)
    board.move_card("user", card_id, "in_progress", owner=board.accounts.admin().id)
    run = board.start_run("worker", card_id, "work")
    done = board.finish_run("worker", run.id, status=status, cost_usd=0.0, duration_ms=0)
    assert done.status == status
    assert done.cost_usd == 0.0
    assert done.duration_ms == 0
    card = board.get_card("user", card_id, owner=board.accounts.admin().id)
    assert card.failed is True
    assert card.failure_reason == reason
    assert card.status == "in_progress"
    assert card.revision_count == 0


@pytest.mark.factory_green_ok(reason="ajout mécanique de owner=, attente inchangée")
def test_finish_rejects_running_status_and_negative_values(board: Board) -> None:
    card_id = new_card(board)
    run = board.start_run("worker", card_id, "work")
    with pytest.raises(InvalidInput):
        board.finish_run("worker", run.id, status="running", cost_usd=0, duration_ms=0)
    with pytest.raises(InvalidInput):
        board.finish_run("worker", run.id, status="success", cost_usd=-1, duration_ms=0)
    with pytest.raises(InvalidInput):
        board.finish_run("worker", run.id, status="success", cost_usd=0, duration_ms=-1)
    with pytest.raises(CardLocked):
        board.move_card("user", card_id, "in_progress", owner=board.accounts.admin().id)


def test_finish_unknown_run_and_already_finished_run(board: Board) -> None:
    with pytest.raises(RunNotFound, match="999"):
        board.finish_run("worker", 999, status="success", cost_usd=0, duration_ms=0)
    run = board.start_run("worker", new_card(board), "work")
    board.finish_run("worker", run.id, status="success", cost_usd=0, duration_ms=0)
    with pytest.raises(RunNotRunning, match="success"):
        board.finish_run("worker", run.id, status="failed", cost_usd=0, duration_ms=0)


@pytest.mark.factory_green_ok(reason="ajout mécanique de owner=, attente inchangée")
def test_recover_fails_every_running_run_and_marks_cards_interrupted(board: Board) -> None:
    first = new_card(board)
    second = new_card(board)
    untouched = new_card(board)
    board.move_card("user", second, "in_progress", owner=board.accounts.admin().id)
    run_a = board.start_run("worker", first, "work")
    run_b = board.start_run("reviewer", second, "review")
    recovered = board.recover_interrupted_runs("user")
    assert {r.id for r in recovered} == {run_a.id, run_b.id}
    for run in recovered:
        assert run.status == "failed"
        assert run.cost_usd == 0
        assert run.duration_ms is not None
        assert run.duration_ms >= 0
        assert run.ended_at is not None
    card = board.get_card("user", first, owner=board.accounts.admin().id)
    assert card.failed is True
    assert card.failure_reason == "interrupted"
    # story 29 : une relecture interrompue est close en échec sans badge, la carte passe « En revue »
    reviewed = board.get_card("user", second, owner=board.accounts.admin().id)
    assert reviewed.failed is False
    assert reviewed.status == "in_review"
    assert board.get_card("user", untouched, owner=board.accounts.admin().id).failed is False
    assert (
        board.move_card("user", first, "in_progress", owner=board.accounts.admin().id).status
        == "in_progress"
    )


def test_recover_is_idempotent_and_empty_without_running_runs(board: Board) -> None:
    assert board.recover_interrupted_runs("user") == []
    board.start_run("worker", new_card(board), "work")
    assert len(board.recover_interrupted_runs("user")) == 1
    assert board.recover_interrupted_runs("user") == []


def test_concurrent_starts_on_one_file_open_a_single_run(tmp_path: Path) -> None:
    database = tmp_path / "kanban.db"
    first = open_board(database)
    second = open_board(database)
    try:
        card_id = new_card(first)
        barrier = threading.Barrier(2)
        outcomes: list[object] = []
        lock = threading.Lock()

        def attempt(board: Board) -> None:
            barrier.wait()
            try:
                result: object = board.start_run("worker", card_id, "work")
            except Exception as error:
                result = error
            with lock:
                outcomes.append(result)

        threads = [threading.Thread(target=attempt, args=(b,)) for b in (first, second)]
        for thread in threads:
            thread.start()
        for thread in threads:
            thread.join()

        locked = [o for o in outcomes if isinstance(o, CardLocked)]
        assert len(outcomes) == 2
        assert len(locked) == 1
        connection = sqlite3.connect(database)
        try:
            count = connection.execute(
                "SELECT COUNT(*) FROM runs WHERE card_id = ? AND status = 'running'", (card_id,)
            ).fetchone()[0]
        finally:
            connection.close()
        assert count == 1
    finally:
        first.close()
        second.close()
