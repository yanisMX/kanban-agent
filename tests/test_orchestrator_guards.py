"""Ticket 06 : les garde-fous de l'orchestrateur (seam 3 : `reconcile_once` et `wait_idle`).

Durée maximale, plafond quotidien, pause de limite d'usage, annulation et sa course, sur un vrai
tableau, avec un faux lanceur bloquant et une horloge réglable. `load_limits` (seam 4) en tête.
"""

from __future__ import annotations

import asyncio
import sqlite3
from collections.abc import Awaitable, Callable, Mapping
from contextlib import closing
from datetime import datetime, timedelta
from pathlib import Path
from typing import Any

import pytest
from orchestrator_fakes import (
    LIMITS,
    T0,
    Env,
    FakeRunner,
    Step,
    make_env,
    ready_outcome,
    report_outcome,
    report_writer,
    settle,
    step,
    until,
    write_report,
)

from app.kanban.errors import KanbanError
from app.kanban.model import Stage
from app.orchestrator.ports import AgentOutcome, AgentRequest
from app.orchestrator.profiles import (
    PROFILES,
    AgentProfile,
    LimitsConfigError,
    ServerLimits,
    load_limits,
)
from app.orchestrator.prompts import load_prompts
from app.orchestrator.reconciler import Orchestrator

BUDGETS = {"triage": 0.05, "work": 0.5}
ACTORS = {"triage": "triage", "work": "worker"}
RESET = T0 + timedelta(hours=2)
KINDS = ["triage", "work"]


def card_of(env: Env, card_id: int) -> Any:
    return env.board.get_card("user", card_id, owner=env.board.accounts.admin().id)


def run_rows(tmp_path: Path) -> list[tuple[int, str, str, float, int]]:
    with closing(sqlite3.connect(tmp_path / "kanban.db")) as connection:
        rows = connection.execute(
            "SELECT card_id, kind, status, cost_usd, cost_estimated FROM runs ORDER BY id"
        ).fetchall()
    return [(int(r[0]), str(r[1]), str(r[2]), float(r[3]), int(r[4])) for r in rows]


def play(env: Env, scenario: Callable[[], Awaitable[None]], limit: float = 2.0) -> None:
    """Joue le scénario ; un scénario bloqué devient une `AssertionError`, les tâches sont arrêtées."""

    async def main() -> None:
        try:
            await asyncio.wait_for(scenario(), limit)
        except TimeoutError as error:
            raise AssertionError("scénario bloqué : l'orchestrateur n'a pas repris la main") from error
        finally:
            await env.orch.shutdown()

    asyncio.run(main())


class Blocker:
    """Faux agent qui écrit un fichier de travail puis attend, jusqu'à son annulation."""

    def __init__(self) -> None:
        self.started = False
        self.cancelled = False

    async def __call__(self, request: AgentRequest) -> AgentOutcome:
        (request.workdir / "notes.md").write_text("travail partiel", encoding="utf-8")
        self.started = True
        try:
            await asyncio.Event().wait()
        except asyncio.CancelledError:
            self.cancelled = True
            raise
        return ready_outcome()


def runner_for(kind: str, behaviour: Step) -> FakeRunner:
    return FakeRunner(triage=behaviour) if kind == "triage" else FakeRunner(work=behaviour)


def set_behaviour(runner: FakeRunner, kind: str, behaviour: Step) -> None:
    if kind == "triage":
        runner.triage = behaviour
    else:
        runner.work = behaviour


def fast_profiles(seconds: float) -> Mapping[Stage, AgentProfile]:
    return {
        "triage": {**PROFILES["triage"], "max_run_seconds": seconds},
        "work": {**PROFILES["work"], "max_run_seconds": seconds},
    }


def new_orchestrator(env: Env, profiles: Mapping[Stage, AgentProfile] = PROFILES) -> Orchestrator:
    return Orchestrator(
        env.board,
        env.runner,
        env.files,
        prompts=load_prompts(),
        limits=LIMITS,
        clock=env.clock,
        profiles=profiles,
    )


def limited(**changes: Any) -> AgentOutcome:
    fields: dict[str, Any] = {
        "status": "rate_limited",
        "cost_usd": 0.03,
        "structured_output": None,
        "resets_at": RESET,
    }
    fields.update(changes)
    return ready_outcome(**fields)


def work_requests(env: Env) -> int:
    return len([r for r in env.runner.requests if r.kind == "work"])


# --- load_limits : refus par l'entrée exposée de la configuration ------------------------------


def test_load_limits_defaults_when_absent_or_empty() -> None:
    expected = ServerLimits(
        max_turns=20, max_budget_usd=0.5, daily_budget_usd=8.0, max_concurrent_runs=1
    )
    assert load_limits({}) == expected
    empty = {
        "MAX_TURNS": "",
        "MAX_BUDGET_USD": "",
        "DAILY_BUDGET_USD": "",
        "MAX_CONCURRENT_RUNS": "",
    }
    assert load_limits(empty) == expected


def test_load_limits_reads_every_variable() -> None:
    env = {
        "MAX_TURNS": "10",
        "MAX_BUDGET_USD": "0.25",
        "DAILY_BUDGET_USD": "5",
        "MAX_CONCURRENT_RUNS": "2",
    }
    assert load_limits(env) == ServerLimits(
        max_turns=10, max_budget_usd=0.25, daily_budget_usd=5.0, max_concurrent_runs=2
    )


REFUSED = [
    (name, value)
    for name in ("MAX_BUDGET_USD", "DAILY_BUDGET_USD")
    for value in ("nan", "inf", "-inf", "1e400", "-1", "0", "abc")
] + [
    (name, value)
    for name in ("MAX_TURNS", "MAX_CONCURRENT_RUNS")
    for value in ("0", "-1", "2.5", "abc", "nan")
]


@pytest.mark.parametrize(("name", "value"), REFUSED)
def test_load_limits_refuses_a_bad_value_and_names_the_variable(name: str, value: str) -> None:
    try:
        load_limits({name: value})
    except LimitsConfigError as error:
        assert name in str(error)
        return
    raise AssertionError(f"{name}={value!r} devait être refusé")


# --- durée maximale -----------------------------------------------------------------------------


@pytest.mark.parametrize("kind", KINDS)
def test_a_blocked_agent_is_cut_at_its_maximum_duration(tmp_path: Path, kind: str) -> None:
    blocker = Blocker()
    env = make_env(tmp_path, runner_for(kind, blocker))
    env.orch = new_orchestrator(env, fast_profiles(0.05))
    card_id = env.submit()
    other = env.submit()

    async def scenario() -> None:
        if kind == "work":
            await step(env)
        await step(env)
        await step(env)

    play(env, scenario)
    assert blocker.cancelled
    card = card_of(env, card_id)
    assert (card.status, card.failed, card.failure_reason) == ("in_progress", True, "timeout")
    timed_out = [row for row in run_rows(tmp_path) if row[2] == "timeout"]
    assert timed_out[0] == (card_id, kind, "timeout", BUDGETS[kind], 1)
    author, body = env.comments(card_id)[-1]
    assert author == ACTORS[kind]
    assert "Échec (timeout) : durée maximale dépassée." in body
    assert "(estimé)" in body
    assert env.running_card_ids() == []
    # La file n'est pas verrouillée : la carte suivante a reçu son tri.
    assert any(r.kind == "triage" and r.workdir.name == str(other) for r in env.runner.requests)


# --- plafond quotidien ---------------------------------------------------------------------------


def daily(amount: float) -> ServerLimits:
    return ServerLimits(max_turns=20, max_budget_usd=0.5, daily_budget_usd=amount, max_concurrent_runs=1)


def test_over_the_daily_cap_nothing_starts_one_comment_then_it_restarts_after_midnight(
    tmp_path: Path,
) -> None:
    env = make_env(tmp_path, FakeRunner(triage=ready_outcome(cost_usd=0.25)), limits=daily(0.6))
    card_id = env.submit()

    async def first_day() -> None:
        await settle(env, 5)

    play(env, first_day)
    # Le tri a coûté 0,25 $ ; la réalisation (0,50 $) dépasserait 0,6 $.
    assert [r.kind for r in env.runner.requests] == ["triage"]
    card = card_of(env, card_id)
    assert (card.status, card.stage, card.failed) == ("in_progress", "work", False)
    assert env.running_card_ids() == []
    [(author, body)] = env.comments(card_id)
    assert author == "worker"
    assert "Budget du jour atteint" in body and "minuit UTC" in body

    env.clock.advance(14 * 3600 + 1)  # 00:00:01 UTC le lendemain
    play(env, first_day)
    assert [r.kind for r in env.runner.requests] == ["triage", "work", "review"]
    assert card_of(env, card_id).status == "in_review"
    cap_comments = [b for _, b in env.comments(card_id) if "Budget du jour atteint" in b]
    assert len(cap_comments) == 1


@pytest.mark.factory_green_ok(reason="égalité au plafond : le lancement sans plafond passe déjà")
def test_exactly_at_the_daily_cap_the_run_starts(tmp_path: Path) -> None:
    env = make_env(tmp_path, FakeRunner(triage=ready_outcome(cost_usd=0.25)), limits=daily(0.75))
    card_id = env.submit()
    play(env, lambda: settle(env, 4))
    assert [r.kind for r in env.runner.requests] == ["triage", "work", "review"]
    assert card_of(env, card_id).status == "in_review"
    assert [b for _, b in env.comments(card_id) if "Budget du jour" in b] == []


def test_an_open_run_of_today_counts_for_its_budget(tmp_path: Path) -> None:
    env = make_env(tmp_path, limits=daily(0.07))
    opened = env.submit()
    waiting = env.submit()
    env.board.start_run("triage", opened, "triage", budget_usd=0.05)  # ouverte à la main, jamais close
    play(env, lambda: settle(env, 3))
    assert env.runner.requests == []
    assert [a for a, _ in env.comments(waiting)] == ["triage"]
    assert "Budget du jour atteint" in env.comments(waiting)[0][1]
    assert card_of(env, waiting).failed is False


# --- limite d'usage ------------------------------------------------------------------------------


@pytest.mark.parametrize("kind", KINDS)
def test_usage_limit_pauses_until_the_reset_time(tmp_path: Path, kind: str) -> None:
    env = make_env(tmp_path, runner_for(kind, limited()))
    card_id = env.submit()
    env.submit()
    expected_requests = 1 if kind == "triage" else 2

    async def paused() -> None:
        await settle(env, 6)

    play(env, paused)
    assert len(env.runner.requests) == expected_requests
    assert run_rows(tmp_path)[-1] == (card_id, kind, "rate_limited", 0.03, 0)
    assert [row[2] for row in run_rows(tmp_path)].count("rate_limited") == 1
    card = card_of(env, card_id)
    assert (card.status, card.stage, card.failed) == ("in_progress", kind, False)
    notices = [(a, b) for a, b in env.comments(card_id) if "Limite d'usage" in b]
    assert len(notices) == 1
    assert notices[0][0] == ACTORS[kind]
    assert "12:00 UTC" in notices[0][1]

    env.clock.now = RESET - timedelta(seconds=1)
    play(env, paused)
    assert len(env.runner.requests) == expected_requests

    env.clock.now = RESET
    set_behaviour(env.runner, kind, ready_outcome() if kind == "triage" else report_writer())
    play(env, paused)
    assert len(env.runner.requests) > expected_requests
    assert card_of(env, card_id).status == "in_review"


def test_usage_limit_without_a_reset_time_pauses_fifteen_minutes(tmp_path: Path) -> None:
    env = make_env(tmp_path, FakeRunner(work=limited(resets_at=None, cost_usd=None)))
    card_id = env.submit()

    async def passes() -> None:
        await settle(env, 4)

    play(env, passes)
    assert work_requests(env) == 1
    # Coût inconnu : le budget de l'agent, signalé comme estimé.
    assert run_rows(tmp_path)[-1] == (card_id, "work", "rate_limited", 0.5, 1)
    [notice] = [b for _, b in env.comments(card_id) if "Limite d'usage" in b]
    assert "10:15 UTC" in notice

    env.clock.advance(14 * 60)
    play(env, passes)
    assert work_requests(env) == 1

    env.clock.advance(60)  # 10:15 pile : la pause est finie
    play(env, passes)
    assert work_requests(env) > 1


def test_a_new_orchestrator_tries_once_then_pauses_again(tmp_path: Path) -> None:
    env = make_env(tmp_path, FakeRunner(work=limited()))
    env.submit()

    async def passes() -> None:
        await settle(env, 4)

    play(env, passes)
    assert work_requests(env) == 1
    play(env, passes)
    assert work_requests(env) == 1  # même orchestrateur : en pause

    env.orch = new_orchestrator(env)  # redémarrage : la pause, en mémoire, est perdue
    play(env, passes)
    assert work_requests(env) == 2  # une seule nouvelle tentative, qui remet en pause
    play(env, passes)
    assert work_requests(env) == 2


# --- coût enregistré -----------------------------------------------------------------------------


@pytest.mark.factory_green_ok(reason="coût réel déjà enregistré tel quel par le cycle du ticket 05")
def test_the_recorded_cost_is_the_real_one_when_the_agent_gives_it(tmp_path: Path) -> None:
    env = make_env(tmp_path, FakeRunner(work=report_writer()))
    card_id = env.submit()
    play(env, lambda: settle(env, 3))
    assert run_rows(tmp_path) == [
        (card_id, "triage", "success", 0.01, 0),
        (card_id, "work", "success", 0.2, 0),
        (card_id, "review", "success", 0.01, 0),
    ]


# --- annulation ----------------------------------------------------------------------------------


@pytest.mark.factory_green_ok(reason="ajout mécanique de owner=, attente inchangée")
@pytest.mark.parametrize("kind", KINDS)
def test_a_cancellation_stops_the_agent_and_closes_the_run_cancelled(tmp_path: Path, kind: str) -> None:
    blocker = Blocker()
    env = make_env(tmp_path, runner_for(kind, blocker))
    card_id = env.submit()

    async def cancel() -> None:
        if kind == "work":
            await step(env)
        await env.orch.reconcile_once()
        await until(lambda: blocker.started)
        env.board.move_card("user", card_id, "todo", owner=env.board.accounts.admin().id)
        await env.orch.reconcile_once()
        await env.orch.wait_idle()

    play(env, cancel)
    assert blocker.cancelled
    assert run_rows(tmp_path)[-1] == (card_id, kind, "cancelled", BUDGETS[kind], 1)
    card = card_of(env, card_id)
    assert (card.status, card.stage, card.failed, card.failure_reason) == ("todo", None, False, None)
    assert env.running_card_ids() == []
    author, body = env.comments(card_id)[-1]
    assert author == ACTORS[kind]
    assert body.startswith("Exécution annulée.")
    assert "(estimé)" in body and "notes.md" in body
    assert env.files.listing(card_id) == ["notes.md"]

    # La carte garde son fil et ses fichiers : elle repart du tri une fois remise « En cours ».
    set_behaviour(env.runner, kind, ready_outcome() if kind == "triage" else report_writer())
    env.board.move_card("user", card_id, "in_progress", owner=env.board.accounts.admin().id)
    play(env, lambda: settle(env, 3))
    assert card_of(env, card_id).status == "in_review"
    assert (env.files.workdir(card_id) / "notes.md").is_file()


@pytest.mark.factory_green_ok(reason="ajout mécanique de owner=, attente inchangée")
def test_an_orphan_cancelled_run_is_closed_without_a_task(tmp_path: Path) -> None:
    env = make_env(tmp_path)
    card_id = env.submit()
    env.board.start_run("triage", card_id, "triage", budget_usd=0.05)  # exécution sans tâche
    env.board.move_card(
        "user", card_id, "todo", owner=env.board.accounts.admin().id
    )  # annulation demandée
    assert env.running_card_ids() == [card_id]

    play(env, env.orch.reconcile_once)
    assert env.running_card_ids() == []
    assert run_rows(tmp_path) == [(card_id, "triage", "cancelled", 0.05, 1)]
    card = card_of(env, card_id)
    assert (card.status, card.failed) == ("todo", False)


@pytest.mark.factory_green_ok(reason="ajout mécanique de owner=, attente inchangée")
@pytest.mark.parametrize("kind", KINDS)
def test_an_agent_finishing_during_the_cancellation_does_not_move_the_card(
    tmp_path: Path, kind: str
) -> None:
    holder: dict[str, Env] = {}

    def finishing(request: AgentRequest) -> AgentOutcome:
        if kind == "work":
            write_report(request)
        holder["env"].board.move_card(
            "user", int(request.workdir.name), "todo", owner=holder["env"].board.accounts.admin().id
        )
        return ready_outcome() if kind == "triage" else report_outcome()

    env = make_env(tmp_path, runner_for(kind, finishing))
    holder["env"] = env
    card_id = env.submit()
    play(env, lambda: settle(env, 4))
    card = card_of(env, card_id)
    assert (card.status, card.stage, card.failed) == ("todo", None, False)
    assert run_rows(tmp_path)[-1][2] == "cancelled"
    assert env.running_card_ids() == []
    comments = env.comments(card_id)
    assert comments, "aucun commentaire d'annulation"
    author, body = comments[-1]
    assert author == ACTORS[kind]
    assert body.startswith("Exécution annulée")
    assert all("Résumé du rapport." not in text for _, text in comments)


# --- durcissement 4 : pause plafonnée à 24 h -----------------------------------------------------


def _is_paused_until_cap(tmp_path: Path, resets_at: datetime) -> None:
    env = make_env(tmp_path, FakeRunner(work=limited(resets_at=resets_at)))
    env.submit()

    async def passes() -> None:
        await settle(env, 4)

    play(env, passes)
    assert work_requests(env) == 1

    env.clock.now = T0 + timedelta(hours=24) - timedelta(seconds=1)
    play(env, passes)
    assert work_requests(env) == 1  # toujours en pause une seconde avant le plafond

    env.clock.now = T0 + timedelta(hours=24)
    env.runner.work = report_writer()
    play(env, passes)
    if work_requests(env) <= 1:
        raise AssertionError("la pause dépasse 24 h : l'orchestrateur n'a pas repris au plafond")


def test_a_reset_announced_in_three_days_resumes_after_at_most_24_hours(tmp_path: Path) -> None:
    _is_paused_until_cap(tmp_path, T0 + timedelta(days=3))


def test_a_naive_reset_announced_in_three_days_is_capped_too(tmp_path: Path) -> None:
    _is_paused_until_cap(tmp_path, (T0 + timedelta(days=3)).replace(tzinfo=None))


@pytest.mark.factory_green_ok(
    reason="la reprise à 2 h existe déjà : contrôle que le plafond ne la raccourcit pas"
)
def test_a_reset_in_two_hours_is_not_shortened_by_the_cap(tmp_path: Path) -> None:
    env = make_env(tmp_path, FakeRunner(work=limited()))
    env.submit()

    async def passes() -> None:
        await settle(env, 4)

    play(env, passes)
    assert work_requests(env) == 1
    env.clock.now = RESET - timedelta(seconds=1)
    play(env, passes)
    assert work_requests(env) == 1
    env.clock.now = RESET
    env.runner.work = report_writer()
    play(env, passes)
    assert work_requests(env) > 1


# --- durcissement 4 : un orphelin s'annule sans relire la carte ------------------------------------


def _unreadable(error: Exception) -> Callable[..., Any]:
    def failing(*args: Any, **kwargs: Any) -> Any:
        raise error

    return failing


@pytest.mark.factory_green_ok(reason="ajout mécanique de owner=, attente inchangée")
@pytest.mark.parametrize(
    "error", [sqlite3.OperationalError("base verrouillée"), KanbanError("carte illisible")]
)
def test_an_orphan_is_cancelled_even_when_its_card_cannot_be_read(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, error: Exception
) -> None:
    env = make_env(tmp_path)
    card_id = env.submit()
    env.board.start_run("triage", card_id, "triage", budget_usd=0.05)  # exécution sans tâche
    env.board.move_card(
        "user", card_id, "todo", owner=env.board.accounts.admin().id
    )  # annulation demandée
    assert env.running_card_ids() == [card_id]

    with monkeypatch.context() as patch:
        patch.setattr(env.board, "get_card", _unreadable(error))
        for _ in range(2):
            try:
                asyncio.run(env.orch.reconcile_once())
            except Exception as raised:
                raise AssertionError(f"reconcile_once a levé {raised!r}") from raised
    assert env.running_card_ids() == []
    assert run_rows(tmp_path) == [(card_id, "triage", "cancelled", 0.05, 1)]
