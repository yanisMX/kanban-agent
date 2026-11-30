"""Ticket 02 : budget d'une exécution, clôture avec issue, commentaire et permissions par acteur,
statuts de clôture, coût estimé et file d'attente (`schedule`).

Seam 1 : `Board` sur `open_board(..., clock=...)`, exécutions ouvertes à la main.
"""

from collections.abc import Callable
from datetime import UTC, datetime, timedelta
from typing import Any, TypeVar

import pytest

from app.kanban.board import Board
from app.kanban.errors import ActorNotAllowed, InvalidInput, KanbanError, UnknownActor
from app.kanban.model import Run
from app.kanban.sqlite_store import open_board

PARAMS = {
    "task_type": "benchmark",
    "subject": "Hébergeurs VPS européens",
    "goal": "Choisir un hébergeur",
    "audience": "Équipe technique",
    "depth": "summary",
    "output_format": "md",
}
CARD = {"role": "report", "title": "Carte", "description": "Description", "params": PARAMS}
T0 = datetime(2031, 3, 4, 10, 0, 0, tzinfo=UTC)
MIDNIGHT = datetime(2031, 3, 4, 0, 0, 0, tzinfo=UTC)


class FakeClock:
    def __init__(self, now: datetime) -> None:
        self.now = now

    def __call__(self) -> datetime:
        return self.now

    def advance(self, seconds: float) -> None:
        self.now = self.now + timedelta(seconds=seconds)


T = TypeVar("T")


def loose(board: Board) -> Any:
    """Le tableau sans types : l'interface du ticket 02 n'existe pas encore (mypy strict)."""
    return board


def ok(action: Callable[[], T]) -> T:
    """Exécute `action` ; tout refus ou toute erreur d'interface devient une `AssertionError`."""
    try:
        return action()
    except Exception as error:
        raise AssertionError(f"l'opération devait réussir : {error!r}") from error


def refused(expected: type[KanbanError], action: Callable[[], object]) -> None:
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


def open_run(board: Board, kind: str, card_id: int | None = None, **options: Any) -> tuple[int, Run]:
    card_id = in_progress_card(board) if card_id is None else card_id
    actor = "worker" if kind == "work" else "triage"
    return card_id, ok(lambda: loose(board).start_run(actor, card_id, kind, **options))


def close(board: Board, actor: str, run: Run, **fields: Any) -> Run:
    """`finish_run` avec les champs obligatoires par défaut ; un champ inconnu est un échec rouge."""
    arguments: dict[str, Any] = {"status": "success", "cost_usd": 0.1, "duration_ms": 100}
    arguments.update(fields)
    closed: Run = ok(lambda: loose(board).finish_run(actor, run.id, **arguments))
    return closed


def untouched_after(board: Board, card_id: int, actor: str, run: Run, **fields: Any) -> None:
    """La clôture est refusée par `expected` sans rien écrire : carte, fil et exécution intacts."""
    arguments: dict[str, Any] = {"status": "success", "cost_usd": 0.1, "duration_ms": 100}
    arguments.update(fields)
    before = board.get_card("user", card_id, owner=board.accounts.admin().id)
    try:
        loose(board).finish_run(actor, run.id, **arguments)
    except KanbanError:
        pass
    except Exception as error:
        raise AssertionError(f"refus métier attendu, reçu {error!r}") from error
    else:
        raise AssertionError("la clôture aurait dû être refusée")
    assert board.get_card("user", card_id, owner=board.accounts.admin().id) == before
    # l'exécution est toujours ouverte : une clôture valide réussit encore
    ok(lambda: loose(board).finish_run(actor, run.id, status="failed", cost_usd=0.1, duration_ms=1))


# --- Budget d'une exécution -----------------------------------------------------------------


def test_start_run_records_its_budget() -> None:
    board = open_board(":memory:")
    _card_id, run = open_run(board, "work", budget_usd=0.5)
    assert run.budget_usd == 0.5
    assert run.cost_estimated is False
    assert run.cancel_requested is False


@pytest.mark.factory_green_ok(reason="sans budget, l'exécution n'en porte pas (caractérisation)")
def test_start_run_without_a_budget_records_none() -> None:
    board = open_board(":memory:")
    _card_id, run = open_run(board, "work")
    assert run.budget_usd is None


def test_start_run_accepts_a_budget_of_exactly_1000() -> None:
    board = open_board(":memory:")
    _card_id, run = open_run(board, "work", budget_usd=1000)
    assert run.budget_usd == 1000


@pytest.mark.parametrize("budget", [0, -1, 0.0, float("nan"), float("inf"), True, "1", 1000.01, 10**400])
def test_start_run_refuses_an_invalid_budget_and_opens_nothing(budget: Any) -> None:
    board = open_board(":memory:")
    card_id = in_progress_card(board)

    refused(InvalidInput, lambda: loose(board).start_run("worker", card_id, "work", budget_usd=budget))

    # rien n'a été ouvert : une ouverture valide réussit
    assert (
        ok(lambda: loose(board).start_run("worker", card_id, "work", budget_usd=0.5)).status == "running"
    )


# --- Statuts de clôture et badges -----------------------------------------------------------


@pytest.mark.factory_green_ok(reason="ajout mécanique de owner=, attente inchangée")
def test_timeout_sets_the_timeout_badge() -> None:
    board = open_board(":memory:")
    card_id, run = open_run(board, "work")

    done = close(board, "worker", run, status="timeout", cost_usd=0.5, duration_ms=600_000)

    assert done.status == "timeout"
    card = board.get_card("user", card_id, owner=board.accounts.admin().id)
    assert (card.failed, card.failure_reason, card.status) == (True, "timeout", "in_progress")


@pytest.mark.factory_green_ok(reason="ajout mécanique de owner=, attente inchangée")
@pytest.mark.parametrize("status", ["cancelled", "rate_limited"])
def test_cancelled_and_rate_limited_closures_set_no_badge(status: str) -> None:
    board = open_board(":memory:")
    card_id, run = open_run(board, "work")

    done = close(board, "worker", run, status=status, cost_usd=0.5, duration_ms=1_000)

    assert done.status == status
    card = board.get_card("user", card_id, owner=board.accounts.admin().id)
    assert (card.failed, card.failure_reason) == (False, None)
    assert (card.status, card.stage) == ("in_progress", "triage")
    assert ok(lambda: loose(board).schedule("worker", since=MIDNIGHT)).next_card is not None


def test_a_cost_estimate_flag_is_read_back_as_given() -> None:
    board = open_board(":memory:")
    _card_id, run = open_run(board, "work", budget_usd=0.5)

    done = close(board, "worker", run, status="timeout", cost_usd=0.5, cost_estimated=True)

    assert done.cost_estimated is True
    assert done.cost_usd == 0.5
    assert done.duration_ms == 100


@pytest.mark.factory_green_ok(reason="caractérisation : finish_run enregistre déjà coût et durée")
def test_every_closure_records_cost_and_duration() -> None:
    board = open_board(":memory:")
    _card_id, run = open_run(board, "work")

    done = close(board, "worker", run, cost_usd=0.25, duration_ms=1234)

    assert (done.cost_usd, done.duration_ms, done.cost_estimated) == (0.25, 1234, False)
    assert done.ended_at is not None


# --- Issues : effets -------------------------------------------------------------------------


@pytest.mark.factory_green_ok(reason="ajout mécanique de owner=, attente inchangée")
def test_ready_keeps_the_card_in_progress_in_the_work_stage() -> None:
    board = open_board(":memory:")
    card_id, run = open_run(board, "triage")

    done = close(board, "triage", run, outcome="ready")

    assert done.status == "success"
    card = board.get_card("user", card_id, owner=board.accounts.admin().id)
    assert (card.status, card.stage, card.failed) == ("in_progress", "work", False)
    assert card.comments == []


@pytest.mark.factory_green_ok(reason="ajout mécanique de owner=, attente inchangée")
def test_needs_info_moves_the_card_and_posts_the_comment_as_triage() -> None:
    board = open_board(":memory:")
    card_id, run = open_run(board, "triage")

    close(board, "triage", run, outcome="needs_info", comment="1. Quelle audience ?\n2. Quel budget ?")

    card = board.get_card("user", card_id, owner=board.accounts.admin().id)
    assert (card.status, card.stage, card.failed) == ("needs_info", None, False)
    assert [(c.author, c.body) for c in card.comments] == [
        ("triage", "1. Quelle audience ?\n2. Quel budget ?")
    ]


@pytest.mark.factory_green_ok(reason="ajout mécanique de owner=, attente inchangée")
def test_delivered_moves_the_card_to_review_and_posts_the_comment_as_worker() -> None:
    board = open_board(":memory:")
    card_id, run = open_run(board, "work")

    close(board, "worker", run, outcome="delivered", comment="Rapport prêt, trois sources.")

    card = board.get_card("user", card_id, owner=board.accounts.admin().id)
    assert (card.status, card.stage, card.failed) == ("in_progress", "review", False)
    assert [(c.author, c.body) for c in card.comments] == [("worker", "Rapport prêt, trois sources.")]


@pytest.mark.factory_green_ok(reason="ajout mécanique de owner=, attente inchangée")
def test_a_delivery_after_a_retouch_keeps_the_retouch_count_and_enters_the_review_stage() -> None:
    board = open_board(":memory:")
    card_id, first = open_run(board, "work")
    close(board, "worker", first, outcome="delivered", comment="Version 1")
    judged = ok(lambda: loose(board).start_run("reviewer", card_id, "review"))
    close(board, "reviewer", judged, outcome="needs_fixes", comment="1. Tableau illisible")
    retouched = board.get_card("user", card_id, owner=board.accounts.admin().id)
    assert (retouched.stage, retouched.retouch_count) == ("work", 1)
    _, second = open_run(board, "work", card_id)

    close(board, "worker", second, outcome="delivered", comment="Version 2")

    card = board.get_card("user", card_id, owner=board.accounts.admin().id)
    assert (card.status, card.stage, card.retouch_count, card.failed) == (
        "in_progress",
        "review",
        1,
        False,
    )


@pytest.mark.factory_green_ok(reason="ajout mécanique de owner=, attente inchangée")
def test_the_comment_is_trimmed_like_any_comment() -> None:
    board = open_board(":memory:")
    card_id, run = open_run(board, "work")

    close(board, "worker", run, outcome="delivered", comment="  Fini  \n")

    assert [
        c.body for c in board.get_card("user", card_id, owner=board.accounts.admin().id).comments
    ] == ["Fini"]


@pytest.mark.factory_green_ok(reason="ajout mécanique de owner=, attente inchangée")
def test_the_closure_unlocks_the_card_after_an_outcome() -> None:
    board = open_board(":memory:")
    card_id, run = open_run(board, "work")
    close(board, "worker", run, outcome="delivered", comment="Fini")

    assert (
        ok(
            lambda: board.move_card("user", card_id, "needs_info", owner=board.accounts.admin().id)
        ).status
        == "needs_info"
    )


# --- Issues : refus sans rien écrire ---------------------------------------------------------


@pytest.mark.factory_green_ok(reason="ajout mécanique de owner=, attente inchangée")
@pytest.mark.parametrize(
    ("actor", "outcome"),
    [
        ("worker", "ready"),
        ("user", "ready"),
        ("reviewer", "ready"),
        ("worker", "needs_info"),
        ("user", "needs_info"),
    ],
)
def test_a_triage_outcome_from_the_wrong_actor_is_refused(actor: str, outcome: str) -> None:
    board = open_board(":memory:")
    card_id, run = open_run(board, "triage")
    fields: dict[str, Any] = {"outcome": outcome, "comment": "1. Question ?"}

    before = board.get_card("user", card_id, owner=board.accounts.admin().id)
    refused(
        ActorNotAllowed,
        lambda: loose(board).finish_run(
            actor, run.id, status="success", cost_usd=0.1, duration_ms=1, **fields
        ),
    )
    assert board.get_card("user", card_id, owner=board.accounts.admin().id) == before
    # rien n'a été écrit : l'exécution est toujours ouverte, le bon acteur la clôt
    close(board, "triage", run, outcome=outcome, comment="1. Question ?")


@pytest.mark.factory_green_ok(reason="ajout mécanique de owner=, attente inchangée")
@pytest.mark.parametrize("actor", ["triage", "user", "reviewer"])
def test_a_delivery_from_the_wrong_actor_is_refused(actor: str) -> None:
    board = open_board(":memory:")
    card_id, run = open_run(board, "work")

    refused(
        ActorNotAllowed,
        lambda: loose(board).finish_run(
            actor,
            run.id,
            status="success",
            cost_usd=0.1,
            duration_ms=1,
            outcome="delivered",
            comment="Fini",
        ),
    )
    assert board.get_card("user", card_id, owner=board.accounts.admin().id).status == "in_progress"
    assert board.get_card("user", card_id, owner=board.accounts.admin().id).comments == []
    ok(lambda: loose(board).finish_run("worker", run.id, status="success", cost_usd=0.1, duration_ms=1))


def test_a_wrong_actor_message_names_the_expected_actor() -> None:
    board = open_board(":memory:")
    _card_id, run = open_run(board, "work")
    try:
        loose(board).finish_run(
            "triage",
            run.id,
            status="success",
            cost_usd=0,
            duration_ms=0,
            outcome="delivered",
            comment="x",
        )
    except ActorNotAllowed as error:
        assert "worker" in str(error)
    except Exception as error:
        raise AssertionError(f"ActorNotAllowed attendu, reçu {error!r}") from error
    else:
        raise AssertionError("ActorNotAllowed attendu")


@pytest.mark.factory_green_ok(reason="ajout mécanique de owner=, attente inchangée")
def test_a_delivery_on_a_triage_run_is_refused() -> None:
    board = open_board(":memory:")
    card_id, run = open_run(board, "triage")

    refused(
        InvalidInput,
        lambda: loose(board).finish_run(
            "worker",
            run.id,
            status="success",
            cost_usd=0.1,
            duration_ms=1,
            outcome="delivered",
            comment="Fini",
        ),
    )
    assert board.get_card("user", card_id, owner=board.accounts.admin().id).status == "in_progress"


@pytest.mark.factory_green_ok(reason="ajout mécanique de owner=, attente inchangée")
@pytest.mark.parametrize("outcome", ["ready", "needs_info"])
def test_a_triage_outcome_on_a_work_run_is_refused(outcome: str) -> None:
    board = open_board(":memory:")
    card_id, run = open_run(board, "work")

    refused(
        InvalidInput,
        lambda: loose(board).finish_run(
            "triage",
            run.id,
            status="success",
            cost_usd=0.1,
            duration_ms=1,
            outcome=outcome,
            comment="1. Q ?",
        ),
    )
    card = board.get_card("user", card_id, owner=board.accounts.admin().id)
    assert (card.status, card.stage, card.comments) == ("in_progress", "triage", [])


@pytest.mark.parametrize("status", ["failed", "timeout", "budget_exceeded", "max_turns", "rate_limited"])
def test_an_outcome_requires_a_success_status(status: str) -> None:
    board = open_board(":memory:")
    card_id, run = open_run(board, "triage")

    untouched_after(board, card_id, "triage", run, status=status, outcome="ready")


@pytest.mark.factory_green_ok(reason="ajout mécanique de owner=, attente inchangée")
@pytest.mark.parametrize("comment", [None, "", "   \n "])
@pytest.mark.parametrize("outcome", ["needs_info", "delivered"])
def test_needs_info_and_delivered_require_a_comment(outcome: str, comment: str | None) -> None:
    board = open_board(":memory:")
    kind = "triage" if outcome == "needs_info" else "work"
    card_id, run = open_run(board, kind)
    actor = "triage" if kind == "triage" else "worker"
    fields: dict[str, Any] = {"outcome": outcome}
    if comment is not None:
        fields["comment"] = comment

    refused(
        InvalidInput,
        lambda: loose(board).finish_run(
            actor, run.id, status="success", cost_usd=0.1, duration_ms=1, **fields
        ),
    )
    card = board.get_card("user", card_id, owner=board.accounts.admin().id)
    assert (card.status, card.comments) == ("in_progress", [])
    ok(lambda: loose(board).finish_run(actor, run.id, status="failed", cost_usd=0.1, duration_ms=1))


@pytest.mark.factory_green_ok(reason="ajout mécanique de owner=, attente inchangée")
def test_a_comment_of_more_than_10000_characters_is_refused() -> None:
    board = open_board(":memory:")
    card_id, run = open_run(board, "work")

    refused(
        InvalidInput,
        lambda: loose(board).finish_run(
            "worker",
            run.id,
            status="success",
            cost_usd=0.1,
            duration_ms=1,
            outcome="delivered",
            comment="x" * 10_001,
        ),
    )
    assert board.get_card("user", card_id, owner=board.accounts.admin().id).status == "in_progress"


@pytest.mark.factory_green_ok(reason="ajout mécanique de owner=, attente inchangée")
def test_a_comment_of_exactly_10000_characters_is_accepted() -> None:
    board = open_board(":memory:")
    card_id, run = open_run(board, "work")

    close(board, "worker", run, outcome="delivered", comment="x" * 10_000)

    card = board.get_card("user", card_id, owner=board.accounts.admin().id)
    assert (card.status, card.stage) == ("in_progress", "review")


def test_an_unknown_outcome_is_refused() -> None:
    board = open_board(":memory:")
    card_id, run = open_run(board, "work")

    untouched_after(board, card_id, "worker", run, outcome="approved", comment="Fini")


# --- File d'attente : `schedule` ------------------------------------------------------------


def test_schedule_of_an_empty_board_is_empty() -> None:
    board = open_board(":memory:")

    view = ok(lambda: loose(board).schedule("worker", since=MIDNIGHT))

    assert view.next_card is None
    assert view.cancelling == []
    assert view.running == []
    assert view.spent_usd == 0


def test_schedule_checks_the_actor() -> None:
    board = open_board(":memory:")
    refused(UnknownActor, lambda: loose(board).schedule("admin", since=MIDNIGHT))


@pytest.mark.factory_green_ok(reason="ajout mécanique de owner=, attente inchangée")
def test_schedule_picks_the_smallest_id_in_progress() -> None:
    board = open_board(":memory:")
    todo = board.create_card("user", CARD, owner=board.accounts.admin().id).id
    first = in_progress_card(board)
    second = in_progress_card(board)

    view = ok(lambda: loose(board).schedule("worker", since=MIDNIGHT))

    assert todo < first < second
    assert view.next_card is not None
    assert view.next_card.id == first


def test_schedule_skips_failed_cards_and_cards_with_a_running_run() -> None:
    board = open_board(":memory:")
    failed = in_progress_card(board)
    _c, failed_run = open_run(board, "work", failed)
    close(board, "worker", failed_run, status="failed")
    busy = in_progress_card(board)
    open_run(board, "triage", busy)
    waiting = in_progress_card(board)

    view = ok(lambda: loose(board).schedule("worker", since=MIDNIGHT))

    assert view.next_card is not None
    assert view.next_card.id == waiting
    assert [r.card_id for r in view.running] == [busy]


def test_schedule_has_no_next_card_when_all_are_failed_or_busy() -> None:
    board = open_board(":memory:")
    busy = in_progress_card(board)
    open_run(board, "triage", busy)

    view = ok(lambda: loose(board).schedule("worker", since=MIDNIGHT))

    assert view.next_card is None


def test_a_closed_run_makes_its_card_schedulable_again() -> None:
    board = open_board(":memory:")
    card_id, run = open_run(board, "triage")
    close(board, "triage", run, outcome="ready")

    view = ok(lambda: loose(board).schedule("worker", since=MIDNIGHT))

    assert view.next_card is not None
    assert (view.next_card.id, view.next_card.stage) == (card_id, "work")
    assert view.running == []


def test_schedule_spent_counts_closed_costs_and_open_budgets_since_the_date() -> None:
    clock = FakeClock(MIDNIGHT - timedelta(hours=2))
    board = open_board(":memory:", clock=clock)
    old_card, old_run = open_run(board, "work")
    close(board, "worker", old_run, cost_usd=1.0)  # commencée la veille : exclue

    clock.now = MIDNIGHT  # exactement `since` : incluse
    first_card, first_run = open_run(board, "triage")
    close(board, "triage", first_run, outcome="ready", cost_usd=0.3)
    clock.now = MIDNIGHT + timedelta(hours=5)
    second_card, _second = open_run(board, "work", budget_usd=0.5)
    third_card = in_progress_card(board)
    open_run(board, "triage", third_card, budget_usd=0.05)

    view = ok(lambda: loose(board).schedule("worker", since=MIDNIGHT))

    assert (old_card, first_card, second_card) is not None
    assert view.spent_usd == pytest.approx(0.3 + 0.5 + 0.05)


def test_schedule_spent_excludes_everything_before_since() -> None:
    clock = FakeClock(MIDNIGHT - timedelta(seconds=1))
    board = open_board(":memory:", clock=clock)
    _card, run = open_run(board, "work", budget_usd=0.5)
    close(board, "worker", run, cost_usd=0.4)
    open_run(board, "work", budget_usd=0.5)

    view = ok(lambda: loose(board).schedule("worker", since=MIDNIGHT))

    assert view.spent_usd == 0


@pytest.mark.factory_green_ok(reason="ajout mécanique de owner=, attente inchangée")
def test_schedule_spent_counts_a_cancelled_run_at_its_recorded_cost() -> None:
    clock = FakeClock(T0)
    board = open_board(":memory:", clock=clock)
    card_id, run = open_run(board, "work", budget_usd=0.5)
    board.move_card("user", card_id, "todo", owner=board.accounts.admin().id)
    close(board, "worker", run, status="cancelled", cost_usd=0.5, cost_estimated=True)

    view = ok(lambda: loose(board).schedule("worker", since=MIDNIGHT))

    assert view.spent_usd == pytest.approx(0.5)
    assert view.cancelling == []
