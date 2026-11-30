"""Ticket 03 : les règles du juge dans le cœur (issues, plafond de retouches, échec du juge sans
badge, relecture interrompue, « Terminé » réservé à `user`, remise à 0 de `retouch_count`).

Seam 1 : `Board` sur `open_board(":memory:")`, exécutions `review` ouvertes à la main sur une carte
« En cours ». Seam 3 : `create_server(env)` (stdio) avec `call_tool`, et `create_kanban_app` (HTTP)
pour le refus de « Terminé » par l'entrée exposée (F-014).
"""

import asyncio
import json
from collections.abc import Callable
from pathlib import Path
from typing import Any, TypeVar

import pytest
from mcp.server.mcpserver.exceptions import ToolError
from starlette.testclient import TestClient

from app.kanban.board import Board
from app.kanban.errors import ActorNotAllowed, InvalidInput, KanbanError
from app.kanban.http_app import create_kanban_app
from app.kanban.mcp_server import create_server
from app.kanban.model import Run
from app.kanban.sqlite_store import open_board

PARAMS = {
    "task_type": "benchmark",
    "subject": "Hébergeurs VPS européens",
    "goal": "Choisir un hébergeur",
    "audience": "Équipe technique",
    "depth": "summary",
    "output_format": "pdf",
}
CARD = {"role": "report", "title": "Carte", "description": "Description", "params": PARAMS}
INTERRUPTED = (
    "Relecture interrompue : le serveur a redémarré pendant la relecture ; le livrable n'a pas été relu."
)
CRITIQUES = (
    "Relecture : retouche demandée.\n1. [page 2] Tableau illisible — Correction attendue : élargir"
)

T = TypeVar("T")


def ok(action: Callable[[], T]) -> T:
    """Exécute `action` ; tout refus ou toute erreur d'interface devient une `AssertionError`."""
    try:
        return action()
    except Exception as error:
        raise AssertionError(f"l'opération devait réussir : {error!r}") from error


def refused(expected: type[KanbanError], action: Callable[[], object]) -> None:
    """F-015 : un refus attendu échoue sur une assertion, jamais sur `pytest.raises`."""
    try:
        action()
    except expected:
        return
    except Exception as error:
        raise AssertionError(f"refus attendu {expected.__name__}, reçu {error!r}") from error
    raise AssertionError(f"{expected.__name__} attendu : l'opération a réussi")


def in_progress_card(board: Board) -> int:
    card_id = board.create_card("user", CARD, owner=board.accounts.admin().id).id
    board.move_card("user", card_id, "in_progress", owner=board.accounts.admin().id)
    return card_id


def open_review(board: Board, card_id: int, **options: Any) -> Run:
    return ok(lambda: board.start_run("reviewer", card_id, "review", **options))


def close(board: Board, actor: str, run: Run, **fields: Any) -> Run:
    arguments: dict[str, Any] = {"status": "success", "cost_usd": 0.1, "duration_ms": 100}
    arguments.update(fields)
    return ok(lambda: board.finish_run(actor, run.id, **arguments))


def judge(board: Board, card_id: int, verdict: str, comment: str | None = CRITIQUES) -> Run:
    """Une relecture complète : ouverture puis clôture avec le verdict du juge."""
    run = open_review(board, card_id)
    fields: dict[str, Any] = {"outcome": verdict}
    if comment is not None:
        fields["comment"] = comment
    return close(board, "reviewer", run, **fields)


def at_cap_in_review(board: Board) -> int:
    """Carte « En revue » après deux retouches puis un troisième `needs_fixes` (plafond atteint)."""
    card_id = in_progress_card(board)
    for _ in range(3):
        judge(board, card_id, "needs_fixes")
    return card_id


def retouched_card(board: Board) -> int:
    """Carte « En cours », phase de réalisation, avec une retouche déjà comptée."""
    card_id = in_progress_card(board)
    judge(board, card_id, "needs_fixes")
    card = board.get_card("user", card_id, owner=board.accounts.admin().id)
    assert (card.status, card.stage, card.retouch_count) == ("in_progress", "work", 1)
    return card_id


def untouched_after(board: Board, card_id: int, actor: str, run: Run, **fields: Any) -> None:
    """La clôture est refusée sans rien écrire : carte, fil et exécution intacts."""
    arguments: dict[str, Any] = {"status": "success", "cost_usd": 0.1, "duration_ms": 100}
    arguments.update(fields)
    before = board.get_card("user", card_id, owner=board.accounts.admin().id)
    try:
        board.finish_run(actor, run.id, **arguments)
    except KanbanError:
        pass
    except Exception as error:
        raise AssertionError(f"refus métier attendu, reçu {error!r}") from error
    else:
        raise AssertionError("la clôture aurait dû être refusée")
    assert board.get_card("user", card_id, owner=board.accounts.admin().id) == before
    # l'exécution est toujours ouverte : une clôture valide réussit encore
    ok(lambda: board.finish_run(actor, run.id, status="failed", cost_usd=0.1, duration_ms=1))


# --- Issues du juge ----------------------------------------------------------------------------


@pytest.mark.factory_green_ok(reason="ajout mécanique de owner=, attente inchangée")
def test_satisfied_moves_the_card_to_review_and_posts_the_comment_as_reviewer() -> None:
    board = open_board(":memory:")
    card_id = in_progress_card(board)

    done = judge(board, card_id, "satisfied", "Relecture satisfaisante : aucune retouche demandée.")

    assert done.status == "success"
    card = board.get_card("user", card_id, owner=board.accounts.admin().id)
    assert (card.status, card.stage, card.failed, card.retouch_count) == ("in_review", None, False, 0)
    assert [(c.author, c.body) for c in card.comments] == [
        ("reviewer", "Relecture satisfaisante : aucune retouche demandée.")
    ]


@pytest.mark.factory_green_ok(reason="ajout mécanique de owner=, attente inchangée")
def test_satisfied_does_not_require_a_comment() -> None:
    board = open_board(":memory:")
    card_id = in_progress_card(board)

    judge(board, card_id, "satisfied", comment=None)

    card = board.get_card("user", card_id, owner=board.accounts.admin().id)
    assert (card.status, card.stage) == ("in_review", None)
    assert card.comments == []


@pytest.mark.factory_green_ok(reason="ajout mécanique de owner=, attente inchangée")
def test_needs_fixes_under_the_cap_goes_back_to_the_work_stage_with_one_more_retouch() -> None:
    board = open_board(":memory:")
    card_id = in_progress_card(board)

    judge(board, card_id, "needs_fixes")

    card = board.get_card("user", card_id, owner=board.accounts.admin().id)
    assert (card.status, card.stage, card.failed) == ("in_progress", "work", False)
    assert (card.retouch_count, card.revision_count) == (1, 0)
    assert [(c.author, c.body) for c in card.comments] == [("reviewer", CRITIQUES)]


@pytest.mark.factory_green_ok(reason="ajout mécanique de owner=, attente inchangée")
def test_the_third_needs_fixes_in_a_row_reaches_review_without_failure() -> None:
    board = open_board(":memory:")
    card_id = in_progress_card(board)

    seen = []
    for _ in range(3):
        judge(board, card_id, "needs_fixes")
        card = board.get_card("user", card_id, owner=board.accounts.admin().id)
        seen.append((card.status, card.stage, card.retouch_count, card.failed))

    assert seen == [
        ("in_progress", "work", 1, False),
        ("in_progress", "work", 2, False),
        ("in_review", None, 2, False),
    ]
    final = board.get_card("user", card_id, owner=board.accounts.admin().id)
    assert final.failure_reason is None
    assert [c.author for c in final.comments] == ["reviewer"] * 3


# --- Échec du juge : « En revue », sans badge ---------------------------------------------------


@pytest.mark.factory_green_ok(reason="ajout mécanique de owner=, attente inchangée")
@pytest.mark.parametrize("status", ["failed", "budget_exceeded", "max_turns", "timeout"])
def test_a_judge_failure_moves_the_card_to_review_without_a_badge(status: str) -> None:
    board = open_board(":memory:")
    card_id = in_progress_card(board)
    run = open_review(board, card_id)

    done = close(
        board,
        "reviewer",
        run,
        status=status,
        cost_usd=0.15,
        cost_estimated=True,
        comment="Relecture impossible : le juge a échoué. Le livrable n'a pas été relu.",
    )

    assert (done.status, done.cost_usd, done.cost_estimated) == (status, 0.15, True)
    card = board.get_card("user", card_id, owner=board.accounts.admin().id)
    assert (card.status, card.stage, card.failed, card.failure_reason) == (
        "in_review",
        None,
        False,
        None,
    )
    assert [(c.author, c.body) for c in card.comments] == [
        ("reviewer", "Relecture impossible : le juge a échoué. Le livrable n'a pas été relu.")
    ]


@pytest.mark.factory_green_ok(
    reason="rate_limited ne pose déjà aucun badge ni déplacement (règle de l'étape 3, caractérisation)"
)
def test_a_rate_limited_review_leaves_the_card_in_progress_without_a_badge() -> None:
    board = open_board(":memory:")
    card_id = in_progress_card(board)
    run = open_review(board, card_id)

    done = close(board, "reviewer", run, status="rate_limited")

    assert done.status == "rate_limited"
    card = board.get_card("user", card_id, owner=board.accounts.admin().id)
    assert (card.status, card.failed, card.retouch_count) == ("in_progress", False, 0)
    assert card.comments == []


@pytest.mark.factory_green_ok(
    reason="une exécution work en échec pose déjà son badge (étape 3) ; contrôle que la règle du juge "
    "ne touche pas les autres types"
)
def test_a_work_failure_still_sets_the_badge() -> None:
    board = open_board(":memory:")
    card_id = in_progress_card(board)
    run = ok(lambda: board.start_run("worker", card_id, "work"))

    close(board, "worker", run, status="failed")

    card = board.get_card("user", card_id, owner=board.accounts.admin().id)
    assert (card.status, card.failed, card.failure_reason) == ("in_progress", True, "error")


# --- Annulation et course ----------------------------------------------------------------------


@pytest.mark.factory_green_ok(reason="ajout mécanique de owner=, attente inchangée")
def test_satisfied_closing_during_a_cancellation_is_downgraded_without_comment() -> None:
    board = open_board(":memory:")
    card_id = in_progress_card(board)
    run = open_review(board, card_id)
    board.move_card("user", card_id, "todo", owner=board.accounts.admin().id)

    done = close(board, "reviewer", run, outcome="satisfied", comment="Relecture satisfaisante.")

    assert done.status == "cancelled"
    card = board.get_card("user", card_id, owner=board.accounts.admin().id)
    assert (card.status, card.stage, card.failed) == ("todo", None, False)
    assert card.comments == []


@pytest.mark.factory_green_ok(reason="ajout mécanique de owner=, attente inchangée")
def test_needs_fixes_closing_during_a_cancellation_counts_no_retouch() -> None:
    board = open_board(":memory:")
    card_id = in_progress_card(board)
    run = open_review(board, card_id)
    board.move_card("user", card_id, "todo", owner=board.accounts.admin().id)

    done = close(board, "reviewer", run, outcome="needs_fixes", comment=CRITIQUES)

    assert done.status == "cancelled"
    card = board.get_card("user", card_id, owner=board.accounts.admin().id)
    assert (card.status, card.retouch_count, card.failed) == ("todo", 0, False)
    assert card.comments == []


@pytest.mark.factory_green_ok(
    reason="une clôture en échec pendant l'annulation est déjà rabaissée en cancelled (étape 3)"
)
def test_a_judge_failure_on_a_card_already_out_of_progress_neither_badges_nor_moves() -> None:
    board = open_board(":memory:")
    card_id = in_progress_card(board)
    run = open_review(board, card_id)
    board.move_card("user", card_id, "todo", owner=board.accounts.admin().id)

    done = close(board, "reviewer", run, status="failed")

    assert done.status == "cancelled"
    card = board.get_card("user", card_id, owner=board.accounts.admin().id)
    assert (card.status, card.failed) == ("todo", False)


# --- Refus de clôture, sans rien écrire ---------------------------------------------------------


@pytest.mark.factory_green_ok(reason="ajout mécanique de owner=, attente inchangée")
@pytest.mark.parametrize("outcome", ["satisfied", "needs_fixes"])
@pytest.mark.parametrize("actor", ["user", "triage", "worker"])
def test_a_judge_outcome_is_reserved_to_the_reviewer(outcome: str, actor: str) -> None:
    board = open_board(":memory:")
    card_id = in_progress_card(board)
    run = open_review(board, card_id)
    before = board.get_card("user", card_id, owner=board.accounts.admin().id)

    refused(
        ActorNotAllowed,
        lambda: board.finish_run(
            actor, run.id, status="success", cost_usd=0.1, duration_ms=1, outcome=outcome, comment="X"
        ),
    )

    assert board.get_card("user", card_id, owner=board.accounts.admin().id) == before
    close(board, "reviewer", run, status="failed")


@pytest.mark.factory_green_ok(
    reason="toute issue autre que ready exige déjà un commentaire (étape 3) ; needs_fixes la suit"
)
def test_needs_fixes_without_a_comment_is_refused() -> None:
    board = open_board(":memory:")
    card_id = in_progress_card(board)
    run = open_review(board, card_id)

    untouched_after(board, card_id, "reviewer", run, outcome="needs_fixes")


def test_satisfied_on_a_work_run_is_refused() -> None:
    board = open_board(":memory:")
    card_id = in_progress_card(board)
    run = ok(lambda: board.start_run("worker", card_id, "work"))

    untouched_after(board, card_id, "reviewer", run, outcome="satisfied", comment="Bien")


def test_needs_fixes_on_a_triage_run_is_refused() -> None:
    board = open_board(":memory:")
    card_id = in_progress_card(board)
    run = ok(lambda: board.start_run("triage", card_id, "triage"))

    untouched_after(board, card_id, "reviewer", run, outcome="needs_fixes", comment=CRITIQUES)


@pytest.mark.factory_green_ok(
    reason="delivered exige déjà une exécution work (étape 3) ; contrôle que le type review le reste"
)
def test_delivered_on_a_review_run_is_refused() -> None:
    board = open_board(":memory:")
    card_id = in_progress_card(board)
    run = open_review(board, card_id)

    untouched_after(board, card_id, "worker", run, outcome="delivered", comment="Livré")


@pytest.mark.factory_green_ok(
    reason="une issue exige déjà le statut success (étape 3) ; les nouvelles issues le suivent"
)
@pytest.mark.parametrize("outcome", ["satisfied", "needs_fixes"])
def test_a_judge_outcome_with_a_failure_status_is_refused(outcome: str) -> None:
    board = open_board(":memory:")
    card_id = in_progress_card(board)
    run = open_review(board, card_id)

    untouched_after(board, card_id, "reviewer", run, status="failed", outcome=outcome, comment="X")


# --- Relecture interrompue -----------------------------------------------------------------------


@pytest.mark.factory_green_ok(reason="ajout mécanique de owner=, attente inchangée")
@pytest.mark.parametrize("actor", ["user", "worker", "reviewer"])
def test_recovery_closes_a_running_review_without_a_badge_and_moves_the_card_to_review(
    actor: str,
) -> None:
    board = open_board(":memory:")
    card_id = in_progress_card(board)
    run = open_review(board, card_id, budget_usd=0.15)

    recovered = ok(lambda: board.recover_interrupted_runs(actor))

    assert [r.id for r in recovered] == [run.id]
    assert (recovered[0].status, recovered[0].cost_usd, recovered[0].cost_estimated) == (
        "failed",
        0.15,
        True,
    )
    card = board.get_card("user", card_id, owner=board.accounts.admin().id)
    assert (card.status, card.stage, card.failed, card.failure_reason) == (
        "in_review",
        None,
        False,
        None,
    )
    assert [(c.author, c.body) for c in card.comments] == [("reviewer", INTERRUPTED)]


@pytest.mark.factory_green_ok(reason="ajout mécanique de owner=, attente inchangée")
def test_recovery_of_a_review_is_idempotent() -> None:
    board = open_board(":memory:")
    card_id = in_progress_card(board)
    open_review(board, card_id)
    ok(lambda: board.recover_interrupted_runs("user"))

    assert board.recover_interrupted_runs("user") == []

    assert len(board.get_card("user", card_id, owner=board.accounts.admin().id).comments) == 1


@pytest.mark.factory_green_ok(
    reason="une exécution dont l'annulation est demandée est déjà close cancelled, sans badge (étape 3)"
)
def test_recovery_of_a_cancelled_review_does_not_move_the_card_nor_comment() -> None:
    board = open_board(":memory:")
    card_id = in_progress_card(board)
    open_review(board, card_id)
    board.move_card("user", card_id, "todo", owner=board.accounts.admin().id)

    recovered = ok(lambda: board.recover_interrupted_runs("user"))

    assert [r.status for r in recovered] == ["cancelled"]
    card = board.get_card("user", card_id, owner=board.accounts.admin().id)
    assert (card.status, card.failed) == ("todo", False)
    assert card.comments == []


@pytest.mark.factory_green_ok(reason="ajout mécanique de owner=, attente inchangée")
def test_recovery_still_badges_an_interrupted_work_run() -> None:
    board = open_board(":memory:")
    card_id = in_progress_card(board)
    review_card = in_progress_card(board)
    ok(lambda: board.start_run("worker", card_id, "work"))
    open_review(board, review_card)

    ok(lambda: board.recover_interrupted_runs("user"))

    work = board.get_card("user", card_id, owner=board.accounts.admin().id)
    assert (work.status, work.failed, work.failure_reason) == ("in_progress", True, "interrupted")
    assert work.comments == []
    judged = board.get_card("user", review_card, owner=board.accounts.admin().id)
    assert (judged.status, judged.failed) == ("in_review", False)


@pytest.mark.factory_green_ok(reason="ajout mécanique de owner=, attente inchangée")
def test_stdio_server_start_closes_an_interrupted_review_as_reviewer(tmp_path: Path) -> None:
    database = tmp_path / "kanban.db"
    board = open_board(database)
    card_id = in_progress_card(board)
    open_review(board, card_id)
    board.close()

    create_server({"KANBAN_ACTOR": "worker", "KANBAN_DB": str(database)})

    check = open_board(database)
    card = check.get_card("user", card_id, owner=check.accounts.admin().id)
    check.close()
    assert (card.status, card.failed) == ("in_review", False)
    assert [(c.author, c.body) for c in card.comments] == [("reviewer", INTERRUPTED)]


# --- retouch_count remis à 0 à chaque entrée « En cours » ------------------------------------------


@pytest.mark.factory_green_ok(reason="ajout mécanique de owner=, attente inchangée")
def test_a_rejection_resets_the_retouch_count_and_counts_one_revision() -> None:
    board = open_board(":memory:")
    card_id = at_cap_in_review(board)
    assert board.get_card("user", card_id, owner=board.accounts.admin().id).retouch_count == 2

    card = board.move_card("user", card_id, "in_progress", owner=board.accounts.admin().id)

    assert (card.status, card.stage) == ("in_progress", "work")
    assert (card.retouch_count, card.revision_count, card.failed) == (0, 1, False)


@pytest.mark.factory_green_ok(reason="ajout mécanique de owner=, attente inchangée")
def test_the_third_rejection_sets_too_many_rejections_with_a_zero_retouch_count() -> None:
    board = open_board(":memory:")
    card_id = at_cap_in_review(board)
    for _ in range(2):
        board.move_card("user", card_id, "in_progress", owner=board.accounts.admin().id)
        for _ in range(3):
            judge(board, card_id, "needs_fixes")
    assert board.get_card("user", card_id, owner=board.accounts.admin().id).revision_count == 2

    card = board.move_card("user", card_id, "in_progress", owner=board.accounts.admin().id)

    assert (card.failed, card.failure_reason) == (True, "too_many_rejections")
    assert (card.revision_count, card.retouch_count) == (3, 0)


@pytest.mark.factory_green_ok(reason="ajout mécanique de owner=, attente inchangée")
def test_acknowledging_a_failure_resets_the_retouch_count() -> None:
    board = open_board(":memory:")
    card_id = retouched_card(board)
    run = ok(lambda: board.start_run("worker", card_id, "work"))
    close(board, "worker", run, status="failed")
    assert board.get_card("user", card_id, owner=board.accounts.admin().id).failed is True

    card = board.move_card("user", card_id, "in_progress", owner=board.accounts.admin().id)

    assert (card.failed, card.retouch_count) == (False, 0)


@pytest.mark.factory_green_ok(reason="ajout mécanique de owner=, attente inchangée")
def test_entering_progress_from_needs_info_resets_the_retouch_count() -> None:
    board = open_board(":memory:")
    card_id = retouched_card(board)
    triage = ok(lambda: board.start_run("triage", card_id, "triage"))
    close(board, "triage", triage, outcome="needs_info", comment="Quelle audience ?")
    assert board.get_card("user", card_id, owner=board.accounts.admin().id).status == "needs_info"

    card = board.move_card("user", card_id, "in_progress", owner=board.accounts.admin().id)

    assert (card.status, card.retouch_count) == ("in_progress", 0)


@pytest.mark.factory_green_ok(reason="ajout mécanique de owner=, attente inchangée")
def test_entering_progress_from_todo_after_a_cancellation_resets_the_retouch_count() -> None:
    board = open_board(":memory:")
    card_id = retouched_card(board)
    run = ok(lambda: board.start_run("worker", card_id, "work"))
    board.move_card("user", card_id, "todo", owner=board.accounts.admin().id)
    close(board, "worker", run, status="cancelled")
    assert board.get_card("user", card_id, owner=board.accounts.admin().id).status == "todo"

    card = board.move_card("user", card_id, "in_progress", owner=board.accounts.admin().id)

    assert (card.status, card.stage, card.retouch_count) == ("in_progress", "triage", 0)


@pytest.mark.factory_green_ok(reason="retouch_count est déjà hors de la liste des champs éditables")
def test_update_card_still_refuses_retouch_count() -> None:
    board = open_board(":memory:")
    card_id = board.create_card("user", CARD, owner=board.accounts.admin().id).id

    refused(
        InvalidInput,
        lambda: board.update_card(
            "user", card_id, {"retouch_count": 1}, owner=board.accounts.admin().id
        ),
    )

    assert board.get_card("user", card_id, owner=board.accounts.admin().id).retouch_count == 0


# --- « Terminé » réservé à `user` -------------------------------------------------------------------


def review_card(board: Board) -> int:
    """Carte « En revue », déposée par l'utilisateur (indépendant des règles du juge)."""
    card_id = in_progress_card(board)
    board.move_card("user", card_id, "in_review", owner=board.accounts.admin().id)
    assert board.get_card("user", card_id, owner=board.accounts.admin().id).status == "in_review"
    return card_id


@pytest.mark.factory_green_ok(reason="ajout mécanique de owner=, attente inchangée")
@pytest.mark.parametrize("actor", ["triage", "worker", "reviewer"])
def test_moving_to_done_is_refused_to_every_actor_but_the_user(actor: str) -> None:
    board = open_board(":memory:")
    card_id = review_card(board)
    before = board.get_card("user", card_id, owner=board.accounts.admin().id)

    refused(
        ActorNotAllowed, lambda: board.move_card(actor, card_id, "done", owner=board.accounts.admin().id)
    )

    assert board.get_card("user", card_id, owner=board.accounts.admin().id) == before


@pytest.mark.factory_green_ok(reason="ajout mécanique de owner=, attente inchangée")
def test_the_done_refusal_names_the_user() -> None:
    board = open_board(":memory:")
    card_id = review_card(board)
    try:
        board.move_card("worker", card_id, "done", owner=board.accounts.admin().id)
    except ActorNotAllowed as error:
        assert "user" in str(error)
        return
    raise AssertionError("ActorNotAllowed attendu : l'opération a réussi")


@pytest.mark.factory_green_ok(reason="ajout mécanique de owner=, attente inchangée")
def test_the_done_actor_check_comes_before_the_card_and_the_transition_checks() -> None:
    board = open_board(":memory:")
    todo = board.create_card("user", CARD, owner=board.accounts.admin().id).id

    refused(
        ActorNotAllowed, lambda: board.move_card("worker", 999, "done", owner=board.accounts.admin().id)
    )
    refused(
        ActorNotAllowed, lambda: board.move_card("worker", todo, "done", owner=board.accounts.admin().id)
    )


@pytest.mark.factory_green_ok(reason="le passage de l'utilisateur en « Terminé » est déjà accepté")
def test_the_user_can_still_move_a_reviewed_card_to_done() -> None:
    board = open_board(":memory:")
    card_id = review_card(board)

    assert board.move_card("user", card_id, "done", owner=board.accounts.admin().id).status == "done"


@pytest.mark.factory_green_ok(reason="ajout mécanique de owner=, attente inchangée")
@pytest.mark.parametrize("actor", ["triage", "worker", "reviewer"])
def test_stdio_move_to_done_is_refused_to_every_actor_but_the_user(tmp_path: Path, actor: str) -> None:
    database = tmp_path / "kanban.db"
    board = open_board(database)
    card_id = review_card(board)
    board.close()
    server = create_server({"KANBAN_ACTOR": actor, "KANBAN_DB": str(database)})

    message = ""
    try:
        asyncio.run(server.call_tool("move_card", {"id": card_id, "status": "done"}))
    except ToolError as error:
        message = str(error)
    else:
        raise AssertionError("ToolError attendu : move_card vers done a réussi")

    assert "user" in message
    check = open_board(database)
    assert check.get_card("user", card_id, owner=check.accounts.admin().id).status == "in_review"
    check.close()


@pytest.mark.factory_green_ok(reason="le jeton user passe déjà en « Terminé » par HTTP (critère 18)")
def test_http_user_token_can_move_a_reviewed_card_to_done(tmp_path: Path) -> None:
    database = tmp_path / "kanban.db"
    board = open_board(database)
    card_id = review_card(board)
    board.close()
    token = "u" * 16 + "-user-token-" + "1" * 16

    with TestClient(
        create_kanban_app({"KANBAN_TOKEN_USER": token, "KANBAN_DB": str(database)})
    ) as client:
        response = http_move(client, card_id, token)

    assert response.status_code == 200
    assert not response.json()["result"].get("isError")
    check = open_board(database)
    assert check.get_card("user", card_id, owner=check.accounts.admin().id).status == "done"
    check.close()


@pytest.mark.factory_green_ok(reason="seul le jeton user existe : tout autre jeton reçoit déjà 401")
def test_http_any_other_token_is_refused_with_401(tmp_path: Path) -> None:
    database = tmp_path / "kanban.db"
    board = open_board(database)
    card_id = review_card(board)
    board.close()
    user_token = "u" * 16 + "-user-token-" + "1" * 16
    worker_token = "w" * 16 + "-worker-token-" + "3" * 16

    with TestClient(
        create_kanban_app({"KANBAN_TOKEN_USER": user_token, "KANBAN_DB": str(database)})
    ) as client:
        response = http_move(client, card_id, worker_token)

    assert response.status_code == 401
    check = open_board(database)
    assert check.get_card("user", card_id, owner=check.accounts.admin().id).status == "in_review"
    check.close()


def http_move(client: TestClient, card_id: int, token: str) -> Any:
    body = {
        "jsonrpc": "2.0",
        "id": 1,
        "method": "tools/call",
        "params": {"name": "move_card", "arguments": {"id": card_id, "status": "done"}},
    }
    headers = {
        "Host": "127.0.0.1:8000",
        "Content-Type": "application/json",
        "Accept": "application/json, text/event-stream",
        "Authorization": f"Bearer {token}",
    }
    return client.post("/mcp", content=json.dumps(body), headers=headers)
