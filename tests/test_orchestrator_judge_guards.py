"""Ticket 10 : les garde-fous du juge (seam 8 : `reconcile_once` sur un vrai tableau, faux lanceur).

Échecs du juge sans badge, annulation pendant la relecture et sa course, orphelin `review`,
redémarrage, plafond quotidien avant relecture et retouche, limite d'usage puis reprise.
"""

from __future__ import annotations

import asyncio
import sqlite3
from collections.abc import Awaitable, Callable, Mapping
from contextlib import closing
from datetime import timedelta
from pathlib import Path
from typing import Any

import pytest
from orchestrator_fakes import (
    LIMITS,
    T0,
    Env,
    FakeRunner,
    make_env,
    needs_fixes_outcome,
    ready_outcome,
    report_outcome,
    satisfied_outcome,
    settle,
    step,
    until,
)

from app.kanban.model import Stage
from app.orchestrator.card_files import LocalCardFiles
from app.orchestrator.ports import AgentOutcome, AgentRequest, DeliveryError, ReviewMaterial
from app.orchestrator.profiles import PROFILES, AgentProfile, ServerLimits
from app.orchestrator.prompts import load_prompts
from app.orchestrator.reconciler import Orchestrator

RESET = T0 + timedelta(hours=2)
RESTART_NOTE = (
    "Relecture interrompue : le serveur a redémarré pendant la relecture ; le livrable n'a pas été relu."
)


def card_of(env: Env, card_id: int) -> Any:
    return env.board.get_card("user", card_id, owner=env.board.accounts.admin().id)


def run_rows(tmp_path: Path) -> list[tuple[int, str, str, float, int]]:
    with closing(sqlite3.connect(tmp_path / "kanban.db")) as connection:
        rows = connection.execute(
            "SELECT card_id, kind, status, cost_usd, cost_estimated FROM runs ORDER BY id"
        ).fetchall()
    return [(int(r[0]), str(r[1]), str(r[2]), float(r[3]), int(r[4])) for r in rows]


def kinds(env: Env) -> list[str]:
    return [request.kind for request in env.runner.requests]


def play(env: Env, scenario: Callable[[], Awaitable[None]], limit: float = 3.0) -> None:
    async def main() -> None:
        try:
            await asyncio.wait_for(scenario(), limit)
        except TimeoutError as error:
            raise AssertionError("scénario bloqué : l'orchestrateur n'a pas repris la main") from error
        finally:
            await env.orch.shutdown()

    asyncio.run(main())


def passes(env: Env, count: int) -> Callable[[], Awaitable[None]]:
    async def scenario() -> None:
        await settle(env, count)

    return scenario


class Blocker:
    def __init__(self) -> None:
        self.started = False
        self.cancelled = False

    async def __call__(self, request: AgentRequest) -> AgentOutcome:
        self.started = True
        try:
            await asyncio.Event().wait()
        except asyncio.CancelledError:
            self.cancelled = True
            raise
        return satisfied_outcome()


def limited(**changes: Any) -> AgentOutcome:
    fields: dict[str, Any] = {
        "status": "rate_limited",
        "cost_usd": 0.03,
        "structured_output": None,
        "resets_at": RESET,
    }
    fields.update(changes)
    return ready_outcome(**fields)


def fast_review(seconds: float) -> Mapping[Stage, AgentProfile]:
    return {
        "triage": PROFILES["triage"],
        "work": PROFILES["work"],
        "review": {**PROFILES["review"], "max_run_seconds": seconds},
    }


def with_profiles(env: Env, profiles: Mapping[Stage, AgentProfile]) -> None:
    env.orch = Orchestrator(
        env.board,
        env.runner,
        env.files,
        prompts=load_prompts(),
        limits=LIMITS,
        clock=env.clock,
        profiles=profiles,
    )


def daily(amount: float) -> ServerLimits:
    return ServerLimits(max_turns=20, max_budget_usd=0.5, daily_budget_usd=amount, max_concurrent_runs=1)


def assert_in_review_without_badge(env: Env, card_id: int, why: str) -> None:
    card = card_of(env, card_id)
    assert (card.status, card.stage, card.failed, card.failure_reason) == (
        "in_review",
        None,
        False,
        None,
    ), why
    assert env.running_card_ids() == [], why


# --- chaque cause d'échec du juge mène « En revue » sans badge, avec sa cause et son coût -----------

FAILURES: list[tuple[str, dict[str, Any], str]] = [
    ("failed", {"status": "failed", "cost_usd": 0.04, "turns": 2}, "le juge a échoué"),
    (
        "budget_exceeded",
        {"status": "budget_exceeded", "cost_usd": 0.15, "turns": 3},
        "budget du juge dépassé",
    ),
    (
        "max_turns",
        {"status": "max_turns", "cost_usd": 0.07, "turns": 3},
        "nombre de tours maximal atteint",
    ),
]


@pytest.mark.factory_green_ok(
    reason="le garde-fou existe depuis le ticket 09 : contrôle du coût et de la cause"
)
@pytest.mark.parametrize("status", [f[0] for f in FAILURES])
def test_a_judge_that_ends_in_failure_puts_the_card_in_review_with_its_cause_and_cost(
    tmp_path: Path, status: str
) -> None:
    [(_, fields, cause)] = [f for f in FAILURES if f[0] == status]
    env = make_env(tmp_path, FakeRunner(review=ready_outcome(structured_output=None, **fields)))
    card_id = env.submit()
    play(env, passes(env, 8))
    assert kinds(env) == ["triage", "work", "review"]
    assert_in_review_without_badge(env, card_id, status)
    author, body = env.comments(card_id)[-1]
    assert author == "reviewer"
    expected = (
        f"Relecture impossible : {cause}. Tours : {fields['turns']}. Coût : {fields['cost_usd']:.2f} $."
    )
    assert body.startswith(expected), body
    assert body.endswith("Le livrable n'a pas été relu."), body
    assert "Échec" not in body and "(estimé)" not in body
    assert run_rows(tmp_path)[-1] == (card_id, "review", status, fields["cost_usd"], 0)


@pytest.mark.factory_green_ok(reason="le garde-fou existe depuis le ticket 09 : contrôle de la clôture")
def test_a_judge_that_crashes_puts_the_card_in_review_with_the_estimated_cost(tmp_path: Path) -> None:
    def crash(request: AgentRequest) -> AgentOutcome:
        raise RuntimeError("plantage du lanceur")

    env = make_env(tmp_path, FakeRunner(review=crash))
    card_id = env.submit()
    play(env, passes(env, 8))
    assert kinds(env) == ["triage", "work", "review"]
    assert_in_review_without_badge(env, card_id, "crash")
    author, body = env.comments(card_id)[-1]
    assert author == "reviewer"
    assert body.startswith(
        "Relecture impossible : le juge a échoué. Tours : inconnus. Coût : 0.15 $ (estimé)."
    )
    assert run_rows(tmp_path)[-1] == (card_id, "review", "failed", 0.15, 1)


@pytest.mark.factory_green_ok(reason="le garde-fou existe depuis le ticket 09 : contrôle de la durée")
def test_a_judge_that_exceeds_its_duration_is_cut_and_the_card_goes_in_review(tmp_path: Path) -> None:
    blocker = Blocker()
    env = make_env(tmp_path, FakeRunner(review=blocker))
    with_profiles(env, fast_review(0.05))
    card_id = env.submit()
    play(env, passes(env, 8))
    assert blocker.cancelled
    assert_in_review_without_badge(env, card_id, "timeout")
    author, body = env.comments(card_id)[-1]
    assert author == "reviewer"
    assert body.startswith(
        "Relecture impossible : durée maximale dépassée. Tours : inconnus. Coût : 0.15 $ (estimé)."
    )
    assert run_rows(tmp_path)[-1] == (card_id, "review", "timeout", 0.15, 1)


@pytest.mark.factory_green_ok(reason="le garde-fou existe depuis le ticket 09 : contrôle de la matière")
def test_a_review_material_that_cannot_be_prepared_puts_the_card_in_review(tmp_path: Path) -> None:
    class BrokenFiles(LocalCardFiles):
        async def review_material(self, card_id: int, fmt: Any) -> ReviewMaterial:
            raise DeliveryError("rendu en échec")

    env = make_env(tmp_path)
    env.files = BrokenFiles(tmp_path / "cards")
    with_profiles(env, PROFILES)
    card_id = env.submit()
    play(env, passes(env, 8))
    assert kinds(env) == ["triage", "work"]
    assert_in_review_without_badge(env, card_id, "matière")
    author, body = env.comments(card_id)[-1]
    assert author == "reviewer"
    assert body.startswith("Relecture impossible : rendu des pages impossible.")
    assert run_rows(tmp_path)[-1][1:3] == ("review", "failed")


# --- annulation pendant la relecture et sa course ----------------------------------------------------


@pytest.mark.factory_green_ok(reason="l'annulation d'un juge en vol existe depuis le ticket 09")
def test_a_return_to_todo_during_the_review_cancels_the_judge(tmp_path: Path) -> None:
    blocker = Blocker()
    env = make_env(tmp_path, FakeRunner(review=blocker))
    card_id = env.submit()

    async def scenario() -> None:
        await step(env)
        await step(env)
        await env.orch.reconcile_once()
        await until(lambda: blocker.started)
        env.board.move_card("user", card_id, "todo", owner=env.board.accounts.admin().id)
        await env.orch.reconcile_once()
        await env.orch.wait_idle()

    play(env, scenario)
    assert blocker.cancelled
    card = card_of(env, card_id)
    assert (card.status, card.stage, card.failed) == ("todo", None, False)
    assert run_rows(tmp_path)[-1] == (card_id, "review", "cancelled", 0.15, 1)
    assert env.running_card_ids() == []
    author, body = env.comments(card_id)[-1]
    assert (author, body.startswith("Exécution annulée.")) == ("reviewer", True)


@pytest.mark.factory_green_ok(
    reason="la course avec l'annulation est réglée par le cœur depuis le ticket 03"
)
@pytest.mark.parametrize("verdict", ["satisfied", "needs_fixes"])
def test_a_judge_finishing_after_the_cancellation_moves_nothing_and_adds_no_critique(
    tmp_path: Path, verdict: str
) -> None:
    holder: dict[str, Env] = {}

    def finishing(request: AgentRequest) -> AgentOutcome:
        holder["env"].board.move_card(
            "user", int(request.workdir.name), "todo", owner=holder["env"].board.accounts.admin().id
        )
        return satisfied_outcome() if verdict == "satisfied" else needs_fixes_outcome()

    env = make_env(tmp_path, FakeRunner(review=finishing))
    holder["env"] = env
    card_id = env.submit()
    play(env, passes(env, 6))
    card = card_of(env, card_id)
    assert (card.status, card.stage, card.failed, card.retouch_count) == ("todo", None, False, 0)
    assert run_rows(tmp_path)[-1][1:3] == ("review", "cancelled")
    assert kinds(env) == ["triage", "work", "review"]
    comments = env.comments(card_id)
    assert all("Relecture" not in text for _, text in comments)
    author, body = comments[-1]
    assert (author, body.startswith("Exécution annulée")) == ("reviewer", True)


@pytest.mark.factory_green_ok(reason="ajout mécanique de owner=, attente inchangée")
def test_an_orphan_review_run_with_a_cancellation_is_closed_without_a_task(tmp_path: Path) -> None:
    env = make_env(tmp_path)
    card_id = env.submit()
    play(env, passes(env, 2))  # tri puis réalisation : la carte attend le juge
    assert kinds(env) == ["triage", "work"]
    env.board.start_run("reviewer", card_id, "review", budget_usd=0.15)  # exécution sans tâche
    env.board.move_card(
        "user", card_id, "todo", owner=env.board.accounts.admin().id
    )  # annulation demandée
    assert env.running_card_ids() == [card_id]

    play(env, passes(env, 1))
    assert env.running_card_ids() == []
    assert run_rows(tmp_path)[-1] == (card_id, "review", "cancelled", 0.15, 1)
    card = card_of(env, card_id)
    assert (card.status, card.failed) == ("todo", False)


# --- redémarrage -------------------------------------------------------------------------------------


@pytest.mark.factory_green_ok(reason="le nettoyage du démarrage existe depuis le ticket 03")
def test_a_restart_during_the_review_puts_the_card_in_review_and_the_judge_is_not_run_again(
    tmp_path: Path,
) -> None:
    env = make_env(tmp_path)
    card_id = env.submit()
    play(env, passes(env, 2))
    env.board.start_run("reviewer", card_id, "review", budget_usd=0.15)  # le serveur s'arrête ici
    env.board.recover_interrupted_runs("user")  # nettoyage du démarrage suivant
    play(env, passes(env, 4))
    assert kinds(env) == ["triage", "work"]
    assert_in_review_without_badge(env, card_id, "redémarrage")
    assert env.comments(card_id)[-1] == ("reviewer", RESTART_NOTE)
    assert run_rows(tmp_path)[-1] == (card_id, "review", "failed", 0.15, 1)


# --- plafond quotidien avant relecture et retouche ---------------------------------------------------


@pytest.mark.factory_green_ok(reason="le plafond s'applique déjà à tout profil : contrôle pour le juge")
def test_a_review_that_would_pass_the_daily_cap_does_not_start_then_runs_after_midnight(
    tmp_path: Path,
) -> None:
    runner = FakeRunner(triage=ready_outcome(cost_usd=0.05), work=None)
    env = make_env(tmp_path, runner, limits=daily(0.75))
    runner.work = lambda request: _write_and_report(request, cost=0.6)
    card_id = env.submit()
    play(env, passes(env, 6))
    assert kinds(env) == ["triage", "work"]
    card = card_of(env, card_id)
    assert (card.status, card.stage, card.failed) == ("in_progress", "review", False)
    assert env.running_card_ids() == []
    notices = [(a, b) for a, b in env.comments(card_id) if "Budget du jour atteint" in b]
    assert [a for a, _ in notices] == ["reviewer"]

    env.clock.advance(14 * 3600 + 1)
    play(env, passes(env, 4))
    assert kinds(env) == ["triage", "work", "review"]
    assert card_of(env, card_id).status == "in_review"
    assert len([1 for _, b in env.comments(card_id) if "Budget du jour atteint" in b]) == 1


@pytest.mark.factory_green_ok(
    reason="le plafond s'applique déjà à tout profil : contrôle pour la retouche"
)
def test_a_retouch_that_would_pass_the_daily_cap_does_not_start_then_runs_after_midnight(
    tmp_path: Path,
) -> None:
    runner = FakeRunner(
        triage=ready_outcome(cost_usd=0.05),
        review=needs_fixes_outcome(cost_usd=0.2),
    )
    env = make_env(tmp_path, runner, limits=daily(0.9))
    card_id = env.submit()
    play(env, passes(env, 8))
    assert kinds(env) == ["triage", "work", "review"]
    card = card_of(env, card_id)
    assert (card.status, card.stage, card.failed, card.retouch_count) == (
        "in_progress",
        "work",
        False,
        1,
    )
    notices = [(a, b) for a, b in env.comments(card_id) if "Budget du jour atteint" in b]
    assert [a for a, _ in notices] == ["worker"]

    env.clock.advance(14 * 3600 + 1)
    runner.review = satisfied_outcome()
    play(env, passes(env, 4))
    assert kinds(env) == ["triage", "work", "review", "work", "review"]
    assert card_of(env, card_id).status == "in_review"


def _write_and_report(request: AgentRequest, *, cost: float) -> AgentOutcome:
    (request.workdir / "rapport.md").write_text("# Rapport\n\nContenu.\n", encoding="utf-8")
    return report_outcome(cost_usd=cost)


# --- limite d'usage pendant la relecture, puis reprise -----------------------------------------------


@pytest.mark.factory_green_ok(reason="la pause existe depuis l'étape 3 et le cœur garde la carte (03)")
def test_a_usage_limit_during_the_review_pauses_then_the_card_is_judged_again_without_failure(
    tmp_path: Path,
) -> None:
    env = make_env(tmp_path, FakeRunner(review=limited()))
    card_id = env.submit()
    play(env, passes(env, 8))
    assert kinds(env) == ["triage", "work", "review"]
    card = card_of(env, card_id)
    assert (card.status, card.stage, card.failed, card.failure_reason) == (
        "in_progress",
        "review",
        False,
        None,
    )
    assert run_rows(tmp_path)[-1] == (card_id, "review", "rate_limited", 0.03, 0)
    [notice] = [(a, b) for a, b in env.comments(card_id) if "Limite d'usage" in b]
    assert notice[0] == "reviewer" and "12:00 UTC" in notice[1]

    env.clock.now = RESET - timedelta(seconds=1)
    play(env, passes(env, 4))
    assert kinds(env) == ["triage", "work", "review"]

    env.clock.now = RESET
    env.runner.review = satisfied_outcome()
    play(env, passes(env, 4))
    assert kinds(env) == ["triage", "work", "review", "review"]
    card = card_of(env, card_id)
    assert (card.status, card.stage, card.failed) == ("in_review", None, False)
    assert [row[2] for row in run_rows(tmp_path) if row[1] == "review"] == ["rate_limited", "success"]
