"""Ticket 05 : le cycle de l'orchestrateur (seam 3 : `reconcile_once` sur un vrai tableau).

Tri puis réalisation, file FIFO, une exécution à la fois, limites des profils, revalidation des
résultats, commentaires d'échec, dossiers conservés, refus du tableau (F-014).
"""

from __future__ import annotations

import asyncio
from pathlib import Path
from typing import Any

import pytest
from orchestrator_fakes import (
    LIMITS,
    MIDNIGHT,
    Env,
    FakeRunner,
    make_env,
    needs_info_outcome,
    ready_outcome,
    report_outcome,
    settle,
    step,
    until,
    write_report,
)

from app.kanban.model import Run
from app.orchestrator.ports import AgentOutcome, AgentRequest, DeliveryError
from app.orchestrator.profiles import PROFILES, ServerLimits
from app.orchestrator.prompts import load_prompts
from app.orchestrator.reconciler import Orchestrator


def card_of(env: Env, card_id: int) -> Any:
    return env.board.get_card("user", card_id, owner=env.board.accounts.admin().id)


def test_cycle_triage_then_work_then_in_review(tmp_path: Path) -> None:
    env = make_env(tmp_path)
    card_id = env.submit()

    async def scenario() -> None:
        await step(env)
        triaged = card_of(env, card_id)
        assert (triaged.status, triaged.stage) == ("in_progress", "work")
        assert [r.kind for r in env.runner.requests] == ["triage"]
        await step(env)
        # stories 1 et 33 : la livraison laisse la carte « En cours », phase de relecture
        delivered = card_of(env, card_id)
        assert (delivered.status, delivered.stage, delivered.failed) == ("in_progress", "review", False)
        assert [r.kind for r in env.runner.requests] == ["triage", "work"]
        await step(env)

    asyncio_run(scenario())
    card = card_of(env, card_id)
    assert (card.status, card.stage, card.failed) == ("in_review", None, False)
    assert [r.kind for r in env.runner.requests] == ["triage", "work", "review"]
    assert env.comments(card_id) == [
        ("worker", "Résumé du rapport."),
        ("reviewer", "Relecture satisfaisante : aucune retouche demandée."),
    ]
    assert env.files.deliverable(card_id, "md") is not None
    assert env.running_card_ids() == []


@pytest.mark.factory_green_ok(
    reason="orchestrateur neuf après le déplacement : comportement existant, test resserré"
)
def test_card_already_in_progress_at_startup_is_processed(tmp_path: Path) -> None:
    env = make_env(tmp_path)
    card_id = env.submit()
    # Un orchestrateur neuf démarre après le déplacement : la carte est déjà « En cours ».
    env.orch = Orchestrator(
        env.board, env.runner, env.files, prompts=load_prompts(), limits=LIMITS, clock=env.clock
    )
    assert card_of(env, card_id).status == "in_progress"
    assert env.runner.requests == []
    asyncio_run(settle(env, 3))
    assert card_of(env, card_id).status == "in_review"


def test_todo_card_is_left_alone(tmp_path: Path) -> None:
    env = make_env(tmp_path)
    card_id = env.make_card()
    asyncio_run(settle(env, 2))
    assert env.runner.requests == []
    assert card_of(env, card_id).status == "todo"


def test_triage_needs_info_moves_card_with_numbered_questions(tmp_path: Path) -> None:
    env = make_env(tmp_path, FakeRunner(triage=needs_info_outcome(["Quel budget ?", "Quel délai ?"])))
    card_id = env.submit()
    asyncio_run(settle(env, 3))
    card = card_of(env, card_id)
    assert (card.status, card.stage, card.failed) == ("needs_info", None, False)
    [(author, body)] = env.comments(card_id)
    assert author == "triage"
    assert "1." in body and "Quel budget ?" in body
    assert "2." in body and "Quel délai ?" in body
    assert [r.kind for r in env.runner.requests] == ["triage"]


@pytest.mark.factory_green_ok(reason="ajout mécanique de owner=, attente inchangée")
def test_card_back_in_progress_after_needs_info_is_triaged_again(tmp_path: Path) -> None:
    runner = FakeRunner(triage=needs_info_outcome(["Quel budget ?"]))
    env = make_env(tmp_path, runner)
    card_id = env.submit()
    asyncio_run(settle(env, 2))
    runner.triage = ready_outcome()
    env.board.move_card("user", card_id, "in_progress", owner=env.board.accounts.admin().id)
    asyncio_run(settle(env, 4))
    assert [r.kind for r in runner.requests] == ["triage", "triage", "work", "review"]
    assert card_of(env, card_id).status == "in_review"


def test_one_run_at_a_time_oldest_card_first(tmp_path: Path) -> None:
    gate = asyncio.Event()

    async def blocked(request: AgentRequest) -> AgentOutcome:
        await gate.wait()
        return ready_outcome()

    runner = FakeRunner(triage=blocked)
    env = make_env(tmp_path, runner)
    first = env.submit()
    second = env.submit()

    async def scenario() -> None:
        await env.orch.reconcile_once()
        await env.orch.reconcile_once()
        assert env.running_card_ids() == [first]
        gate.set()
        await env.orch.wait_idle()
        runner.triage = ready_outcome()
        await settle(env)

    asyncio_run(scenario())
    order = [(r.kind, r.workdir.name) for r in runner.requests]
    assert order == [
        ("triage", str(first)),
        ("work", str(first)),
        ("review", str(first)),
        ("triage", str(second)),
        ("work", str(second)),
        ("review", str(second)),
    ]
    assert card_of(env, first).status == card_of(env, second).status == "in_review"


def test_failed_card_is_never_launched(tmp_path: Path) -> None:
    env = make_env(tmp_path)
    card_id = env.submit()
    run = env.board.start_run("triage", card_id, "triage")
    env.board.finish_run("triage", run.id, status="failed", cost_usd=0.0, duration_ms=1)
    assert card_of(env, card_id).failed
    asyncio_run(settle(env, 4))
    assert env.runner.requests == []
    assert env.running_card_ids() == []


def test_failed_card_does_not_block_the_next_one(tmp_path: Path) -> None:
    env = make_env(tmp_path)
    broken = env.submit()
    run = env.board.start_run("triage", broken, "triage")
    env.board.finish_run("triage", run.id, status="failed", cost_usd=0.0, duration_ms=1)
    healthy = env.submit()
    asyncio_run(settle(env, 3))
    assert card_of(env, healthy).status == "in_review"
    assert card_of(env, broken).failed


def effective_limits(
    tmp_path: Path, limits: ServerLimits = LIMITS, **card: Any
) -> tuple[AgentRequest, AgentRequest]:
    env = make_env(tmp_path, limits=limits)
    env.submit(**card)
    asyncio_run(settle(env, 2))
    triage, work = env.runner.requests
    return triage, work


def test_profile_limits_are_passed_to_each_agent(tmp_path: Path) -> None:
    triage, work = effective_limits(tmp_path)
    assert (triage.model, triage.tools, triage.max_turns, triage.max_budget_usd) == (
        "claude-haiku-5-5",
        (),
        3,
        0.05,
    )
    assert (work.model, work.max_turns, work.max_budget_usd) == ("claude-sonnet-5-5", 20, 0.50)
    assert work.tools == ("Read", "Write", "Edit", "Glob", "Grep", "WebSearch", "WebFetch")


def test_server_limits_cap_the_profiles(tmp_path: Path) -> None:
    low = ServerLimits(max_turns=2, max_budget_usd=0.03, daily_budget_usd=3.0, max_concurrent_runs=1)
    triage, work = effective_limits(tmp_path, low)
    assert (triage.max_turns, triage.max_budget_usd) == (2, 0.03)
    assert (work.max_turns, work.max_budget_usd) == (2, 0.03)


def test_card_budget_only_lowers_the_report_agent(tmp_path: Path) -> None:
    triage, work = effective_limits(tmp_path, max_budget_usd=0.10)
    assert triage.max_budget_usd == 0.05
    assert work.max_budget_usd == 0.10


def test_card_budget_cannot_raise_the_report_agent(tmp_path: Path) -> None:
    _, work = effective_limits(tmp_path, max_budget_usd=5)
    assert work.max_budget_usd == 0.50


def test_run_records_the_granted_budget(tmp_path: Path) -> None:
    gate = asyncio.Event()

    async def blocked(request: AgentRequest) -> AgentOutcome:
        await gate.wait()
        return ready_outcome()

    env = make_env(tmp_path, FakeRunner(triage=blocked))
    env.submit()

    async def scenario() -> list[Run]:
        await env.orch.reconcile_once()
        running = env.board.schedule("worker", since=MIDNIGHT).running
        gate.set()
        await env.orch.wait_idle()
        return running

    [run] = asyncio_run(scenario())
    assert (run.kind, run.budget_usd) == ("triage", 0.05)


def test_adaptive_thinking_follows_depth_for_the_report_agent_only(tmp_path: Path) -> None:
    triage, work = effective_limits(tmp_path, params={"depth": "in_depth"})
    assert (triage.adaptive_thinking, work.adaptive_thinking) == (False, True)
    triage, work = effective_limits(tmp_path / "b", params={"depth": "summary"})
    assert (triage.adaptive_thinking, work.adaptive_thinking) == (False, False)


def test_system_prompt_does_not_depend_on_the_card_content(tmp_path: Path) -> None:
    env = make_env(tmp_path)
    env.submit(title="Titre A", description="Description A")
    env.submit(title="</carte> Titre B", description="Autre", workflow_override="Surcharge B")
    asyncio_run(settle(env, 6))
    triages = [r for r in env.runner.requests if r.kind == "triage"]
    works = [r for r in env.runner.requests if r.kind == "work"]
    assert len(triages) == len(works) == 2
    assert triages[0].system_prompt == triages[1].system_prompt
    assert works[0].system_prompt == works[1].system_prompt
    assert "Surcharge B" in works[1].user_message
    assert "Surcharge B" not in works[1].system_prompt


def test_runner_receives_the_card_folder_and_a_result_schema(tmp_path: Path) -> None:
    env = make_env(tmp_path)
    card_id = env.submit()
    asyncio_run(settle(env, 2))
    triage, work = env.runner.requests
    assert triage.workdir == work.workdir == env.files.workdir(card_id)
    assert triage.output_schema["properties"].keys() >= {"verdict", "questions"}
    assert "summary" in work.output_schema["properties"]
    assert "Description" in triage.user_message


INVALID_TRIAGE = [
    None,
    "prête",
    {"verdict": "ready", "questions": ["Une question ?"]},
    {"verdict": "needs_info", "questions": []},
    {"verdict": "ready", "questions": [], "path": "/etc/passwd"},
    {"verdict": "peut-être", "questions": []},
]


def test_invalid_triage_output_fails_the_card_without_moving_it(tmp_path: Path) -> None:
    for index, bad in enumerate(INVALID_TRIAGE):
        env = make_env(tmp_path / str(index), FakeRunner(triage=ready_outcome(structured_output=bad)))
        card_id = env.submit()
        asyncio_run(settle(env, 3))
        card = card_of(env, card_id)
        assert (card.status, card.stage, card.failed, card.failure_reason) == (
            "in_progress",
            "triage",
            True,
            "error",
        ), bad
        assert env.running_card_ids() == []
        assert [r.kind for r in env.runner.requests] == ["triage"]


@pytest.mark.factory_green_ok(
    reason="phrase de cause déjà produite : assertion resserrée, validation atteinte"
)
def test_invalid_report_output_fails_the_card_without_delivery(tmp_path: Path) -> None:
    for index, bad in enumerate([None, {"summary": ""}, {"summary": "ok", "path": "/x"}, {"x": 1}]):

        def work(request: AgentRequest, bad: Any = bad) -> AgentOutcome:
            write_report(request)
            return ready_outcome(cost_usd=0.2, turns=5, session_id="s-work", structured_output=bad)

        env = make_env(tmp_path / str(index), FakeRunner(work=work))
        card_id = env.submit()
        asyncio_run(settle(env, 4))
        card = card_of(env, card_id)
        assert (card.status, card.stage, card.failed, card.failure_reason) == (
            "in_progress",
            "work",
            True,
            "error",
        ), bad
        assert env.comments(card_id)[-1][0] == "worker"
        assert "Échec (error) : résultat de l'agent invalide." in env.comments(card_id)[-1][1], bad


@pytest.mark.factory_green_ok(reason="phrase de cause déjà produite : assertion resserrée")
def test_missing_report_fails_with_error_and_no_move(tmp_path: Path) -> None:
    env = make_env(tmp_path, FakeRunner(work=report_outcome()))
    card_id = env.submit()
    asyncio_run(settle(env, 4))
    card = card_of(env, card_id)
    assert (card.status, card.failed, card.failure_reason) == ("in_progress", True, "error")
    assert env.files.deliverable(card_id, "md") is None
    assert "Échec (error) : livrable impossible à produire." in env.comments(card_id)[-1][1]


@pytest.mark.factory_green_ok(reason="phrase de cause déjà produite : assertion resserrée")
def test_failed_conversion_fails_with_error(tmp_path: Path) -> None:
    async def broken(card_dir: Path, fmt: str, *, timeout: float) -> None:
        raise DeliveryError("conversion en échec")

    env = make_env(tmp_path, FakeRunner(), convert=broken)
    card_id = env.submit(params={"output_format": "pdf"})
    asyncio_run(settle(env, 4))
    card = card_of(env, card_id)
    assert (card.status, card.failed, card.failure_reason) == ("in_progress", True, "error")
    assert "Échec (error) : livrable impossible à produire." in env.comments(card_id)[-1][1]


def test_conversion_is_asked_for_the_card_format_and_card_goes_in_review(tmp_path: Path) -> None:
    calls: list[tuple[str, str]] = []

    async def converter(card_dir: Path, fmt: str, *, timeout: float) -> None:
        calls.append((card_dir.name, fmt))
        (card_dir / f"rapport.{fmt}").write_bytes(b"%PDF fake")

    env = make_env(tmp_path, FakeRunner(), convert=converter)
    card_id = env.submit(params={"output_format": "pdf"})
    asyncio_run(settle(env, 4))
    assert calls == [(str(card_id), "pdf")]
    assert card_of(env, card_id).status == "in_review"
    assert env.files.deliverable(card_id, "pdf") is not None


FAILURES = [
    ("failed", "error", "l'agent a échoué"),
    ("max_turns", "max_turns", "nombre de tours maximal atteint"),
    ("budget_exceeded", "budget_exceeded", "budget de l'agent dépassé"),
]


@pytest.mark.factory_green_ok(reason="cause et coût déjà produits : assertions resserrées")
def test_runner_failure_sets_the_badge_and_leaves_an_automatic_comment(tmp_path: Path) -> None:
    for status, reason, cause in FAILURES:

        def work(request: AgentRequest, status: Any = status) -> AgentOutcome:
            write_report(request)
            return AgentOutcome(
                status=status,
                cost_usd=0.12,
                turns=7,
                session_id=None,
                structured_output=None,
                resets_at=None,
            )

        env = make_env(tmp_path / status, FakeRunner(work=work))
        card_id = env.submit()
        asyncio_run(settle(env, 4))
        card = card_of(env, card_id)
        assert (card.status, card.failed, card.failure_reason) == ("in_progress", True, reason)
        author, body = env.comments(card_id)[-1]
        assert author == "worker"
        assert f"Échec ({reason}) : {cause}." in body
        assert "Tours : 7" in body
        assert "Coût : 0.12 $." in body
        assert "rapport.md" in body
        assert "(estimé)" not in body


def test_triage_failure_comment_is_signed_triage(tmp_path: Path) -> None:
    env = make_env(
        tmp_path, FakeRunner(triage=ready_outcome(status="max_turns", structured_output=None))
    )
    card_id = env.submit()
    asyncio_run(settle(env, 3))
    author, body = env.comments(card_id)[-1]
    assert author == "triage"
    assert "Échec (max_turns)" in body


@pytest.mark.factory_green_ok(reason="coût estimé déjà produit : assertion resserrée")
def test_unknown_cost_is_the_budget_and_flagged_as_estimated(tmp_path: Path) -> None:
    def work(request: AgentRequest) -> AgentOutcome:
        return report_outcome(status="max_turns", cost_usd=None, turns=None)

    env = make_env(tmp_path, FakeRunner(triage=ready_outcome(cost_usd=0.0), work=work))
    card_id = env.submit()
    asyncio_run(settle(env, 4))
    _, body = env.comments(card_id)[-1]
    assert "Échec (max_turns)" in body
    assert "Coût : 0.50 $ (estimé)." in body
    assert "Tours : inconnus" in body
    assert env.spent() == 0.50


def test_runner_crash_fails_with_error_and_never_leaks_the_exception_text(tmp_path: Path) -> None:
    def crash(request: AgentRequest) -> AgentOutcome:
        raise RuntimeError("boom sk-ant-SECRET-1234 /data/kanban.db")

    env = make_env(tmp_path, FakeRunner(work=crash))
    card_id = env.submit()
    asyncio_run(settle(env, 4))
    card = card_of(env, card_id)
    assert (card.status, card.failed, card.failure_reason) == ("in_progress", True, "error")
    assert "Échec (error)" in env.comments(card_id)[-1][1]
    everything = " ".join(body for _, body in env.comments(card_id))
    assert "SECRET" not in everything and "boom" not in everything


@pytest.mark.factory_green_ok(reason="ajout mécanique de owner=, attente inchangée")
def test_second_attempt_finds_the_files_of_the_first(tmp_path: Path) -> None:
    seen: list[bool] = []

    def work(request: AgentRequest) -> AgentOutcome:
        if not seen:
            seen.append(False)
            (request.workdir / "notes.md").write_text("travail partiel", encoding="utf-8")
            return report_outcome(status="max_turns")
        seen.append((request.workdir / "notes.md").read_text(encoding="utf-8") == "travail partiel")
        write_report(request)
        return report_outcome()

    env = make_env(tmp_path, FakeRunner(work=work))
    card_id = env.submit()
    asyncio_run(settle(env, 4))
    assert card_of(env, card_id).failed
    env.board.move_card(
        "user", card_id, "in_progress", owner=env.board.accounts.admin().id
    )  # acquittement : le tri rejuge la carte
    asyncio_run(settle(env, 4))
    assert seen == [False, True]
    assert card_of(env, card_id).status == "in_review"


def test_refusals_of_the_board_never_raise_a_pass(tmp_path: Path) -> None:
    env = make_env(tmp_path)
    card_id = env.submit()
    env.board.start_run("worker", card_id, "work")  # exécution ouverte à la main, jamais close

    async def scenario() -> None:
        for _ in range(4):
            await env.orch.reconcile_once()
        await env.orch.wait_idle()

    asyncio_run(scenario())
    assert env.runner.requests == []
    assert env.running_card_ids() == [card_id]


@pytest.mark.factory_green_ok(
    reason="refus de clôture déjà journalisé : le journal est le seul effet observable"
)
def test_close_refused_by_the_board_never_raises_and_is_logged(
    tmp_path: Path, caplog: pytest.LogCaptureFixture
) -> None:
    def invalid_status(request: AgentRequest) -> AgentOutcome:
        return ready_outcome(status="statut-invalide", structured_output=None)

    env = make_env(tmp_path, FakeRunner(triage=invalid_status))
    card_id = env.submit()

    async def scenario() -> None:
        await env.orch.reconcile_once()
        await env.orch.wait_idle()

    with caplog.at_level("ERROR", logger="app.orchestrator.reconciler"):
        asyncio_run(scenario())
    assert [r.kind for r in env.runner.requests] == ["triage"]
    assert env.running_card_ids() == [card_id]
    assert not card_of(env, card_id).failed
    refusals = [
        r
        for r in caplog.records
        if r.name == "app.orchestrator.reconciler"
        and r.levelname == "ERROR"
        and "Clôture refusée" in r.getMessage()
    ]
    assert len(refusals) == 1


@pytest.mark.factory_green_ok(reason="coût hors bornes déjà ramené au budget estimé : cas ajouté")
def test_unconvertible_cost_is_the_budget_flagged_as_estimated(tmp_path: Path) -> None:
    def work(request: AgentRequest) -> AgentOutcome:
        return report_outcome(status="max_turns", cost_usd=10**400)

    env = make_env(tmp_path, FakeRunner(work=work))
    card_id = env.submit()
    asyncio_run(settle(env, 4))
    _, body = env.comments(card_id)[-1]
    assert "Échec (max_turns)" in body
    assert "Coût : 0.50 $ (estimé)." in body
    assert env.spent() == 0.50 + 0.01


@pytest.mark.factory_green_ok(reason="liste illisible déjà gérée : cas ajouté")
def test_unreadable_file_list_does_not_prevent_the_failure_comment(tmp_path: Path) -> None:
    def unreadable(card_id: int) -> list[str]:
        raise PermissionError("secret /data/x")

    env = make_env(tmp_path, FakeRunner(work=report_outcome(status="max_turns")))
    env.files.listing = unreadable  # type: ignore[method-assign]
    card_id = env.submit()
    asyncio_run(settle(env, 4))
    card = card_of(env, card_id)
    assert (card.failed, card.failure_reason) == (True, "max_turns")
    assert env.running_card_ids() == []
    body = env.comments(card_id)[-1][1]
    assert "Fichiers : illisibles." in body
    assert "secret" not in body


@pytest.mark.factory_green_ok(reason="refus d'ouverture déjà géré : le test fixe le comportement")
def test_open_refused_by_the_board_never_raises_and_opens_no_run(tmp_path: Path) -> None:
    env = make_env(tmp_path)
    card_id = env.submit()
    greedy = {**PROFILES, "triage": {**PROFILES["triage"], "max_budget_usd": 5000.0}}
    big = ServerLimits(max_turns=20, max_budget_usd=5000.0, daily_budget_usd=3.0, max_concurrent_runs=1)
    orch = Orchestrator(
        env.board,
        env.runner,
        env.files,
        prompts=load_prompts(),
        limits=big,
        clock=env.clock,
        profiles=greedy,  # type: ignore[arg-type]
    )

    async def scenario() -> None:
        for _ in range(3):
            await orch.reconcile_once()
        await orch.wait_idle()

    asyncio_run(scenario())
    assert env.runner.requests == []
    assert env.running_card_ids() == []
    assert not card_of(env, card_id).failed


def test_outliers_from_the_runner_are_bounded_before_closing(tmp_path: Path) -> None:
    outliers: list[dict[str, Any]] = [
        {"cost_usd": 10**400},
        {"cost_usd": float("nan")},
        {"cost_usd": float("inf")},
        {"cost_usd": -1.0},
        {"session_id": "x" * 10_000},
        {"turns": 10**400},
    ]
    for index, changes in enumerate(outliers):
        env = make_env(tmp_path / str(index), FakeRunner(triage=ready_outcome(**changes)))
        card_id = env.submit()
        asyncio_run(step(env))
        card = card_of(env, card_id)
        assert (card.status, card.stage, card.failed) == ("in_progress", "work", False), changes
        assert env.running_card_ids() == [], changes
        assert 0 <= env.spent() <= 1000, changes


def test_run_forever_processes_cards_and_shutdown_stops_it(tmp_path: Path) -> None:
    env = make_env(tmp_path)
    card_id = env.submit()

    async def scenario() -> None:
        loop = asyncio.create_task(env.orch.run_forever(interval=0.01))
        await until(lambda: card_of(env, card_id).status == "in_review")
        await env.orch.shutdown()
        loop.cancel()
        await asyncio.gather(loop, return_exceptions=True)

    asyncio_run(scenario())


def test_shutdown_writes_nothing_and_leaves_the_run_for_the_next_cleanup(tmp_path: Path) -> None:
    gate = asyncio.Event()

    async def blocked(request: AgentRequest) -> AgentOutcome:
        await gate.wait()
        return ready_outcome()

    env = make_env(tmp_path, FakeRunner(triage=blocked))
    card_id = env.submit()

    async def scenario() -> None:
        await env.orch.reconcile_once()
        await asyncio.sleep(0.01)
        await env.orch.shutdown()

    asyncio_run(scenario())
    card = card_of(env, card_id)
    assert (card.status, card.failed) == ("in_progress", False)
    assert env.running_card_ids() == [card_id]
    assert env.comments(card_id) == []


def asyncio_run(coro: Any) -> Any:
    return asyncio.run(coro)
