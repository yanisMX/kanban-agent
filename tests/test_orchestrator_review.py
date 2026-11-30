"""Ticket 09 : le cycle de relecture (seam 8 : `reconcile_once` sur un vrai tableau, faux lanceur).

Livraison, jugement, commentaire `reviewer`, verdicts, retouches, plafond de 2 retouches, rejet de
l'utilisateur puis nouveau cycle, sortie invalide du juge (F-014 : le refus passe par l'orchestrateur).
"""

from __future__ import annotations

import asyncio
import sqlite3
from contextlib import closing
from pathlib import Path
from typing import Any

import pytest
from orchestrator_fakes import (
    PAGE,
    Env,
    FakeRunner,
    critique,
    make_env,
    needs_fixes_outcome,
    ready_outcome,
    report_outcome,
    satisfied_outcome,
    settle,
    step,
    write_report,
)

from app.orchestrator.ports import AgentOutcome, AgentRequest

SATISFIED_NOTE = "Relecture satisfaisante : aucune retouche demandée."


def card_of(env: Env, card_id: int) -> Any:
    return env.board.get_card("user", card_id, owner=env.board.accounts.admin().id)


def play(env: Env, passes: int) -> None:
    asyncio.run(settle(env, passes))


def kinds(env: Env) -> list[str]:
    return [request.kind for request in env.runner.requests]


def requests_of(env: Env, kind: str) -> list[AgentRequest]:
    return [request for request in env.runner.requests if request.kind == kind]


def run_rows(tmp_path: Path) -> list[tuple[int, str, str, float, int]]:
    with closing(sqlite3.connect(tmp_path / "kanban.db")) as connection:
        rows = connection.execute(
            "SELECT card_id, kind, status, cost_usd, cost_estimated FROM runs ORDER BY id"
        ).fetchall()
    return [(int(r[0]), str(r[1]), str(r[2]), float(r[3]), int(r[4])) for r in rows]


def authors(env: Env, card_id: int) -> list[str]:
    return [author for author, _ in env.comments(card_id)]


def judge_script(*outcomes: AgentOutcome) -> Any:
    """Le juge rend ces issues dans l'ordre, puis `satisfied`."""
    queue = list(outcomes)

    def judge(request: AgentRequest) -> AgentOutcome:
        return queue.pop(0) if queue else satisfied_outcome()

    return judge


def versioned_work() -> Any:
    """Chaque réalisation écrit « Version n » dans rapport.md."""
    count = {"n": 0}

    def work(request: AgentRequest) -> AgentOutcome:
        count["n"] += 1
        write_report(request, f"# Rapport\n\nVersion {count['n']}.\n")
        return report_outcome()

    return work


def pdf_files(pages: list[bytes] | None = None) -> Any:
    """Fabrique `make_env(convert=, render=)` : faux convertisseur et faux rendu de pages."""
    shown = [PAGE] if pages is None else pages

    async def convert(card_dir: Path, fmt: str, *, timeout: float) -> None:
        (card_dir / f"rapport.{fmt}").write_bytes(b"fake")

    async def render(card_dir: Path, *, timeout: float, max_pages: int, ppi: int) -> list[bytes]:
        return list(shown)

    return convert, render


# --- Après la livraison, la carte attend le juge ----------------------------------------------------


def test_after_a_delivery_the_judge_is_launched_on_a_card_still_in_progress(tmp_path: Path) -> None:
    gate = asyncio.Event()
    seen: dict[str, Any] = {}

    async def judge(request: AgentRequest) -> AgentOutcome:
        seen["card"] = card_of(env, int(request.workdir.name))
        await gate.wait()
        return satisfied_outcome()

    env = make_env(tmp_path, FakeRunner(review=judge))
    card_id = env.submit()

    async def scenario() -> None:
        await step(env)
        await step(env)
        assert kinds(env) == ["triage", "work"]
        await env.orch.reconcile_once()
        await asyncio.sleep(0.05)
        assert kinds(env) == ["triage", "work", "review"]
        assert env.running_card_ids() == [card_id]
        gate.set()
        await env.orch.wait_idle()

    asyncio.run(scenario())
    during = seen["card"]
    assert (during.status, during.stage, during.failed) == ("in_progress", "review", False)
    assert card_of(env, card_id).status == "in_review"


def test_a_satisfied_verdict_puts_the_card_in_review_with_the_note_of_the_reviewer(
    tmp_path: Path,
) -> None:
    env = make_env(tmp_path)
    card_id = env.submit()
    play(env, 6)
    card = card_of(env, card_id)
    assert (card.status, card.stage, card.failed, card.retouch_count) == ("in_review", None, False, 0)
    assert kinds(env) == ["triage", "work", "review"]
    assert env.comments(card_id)[-1] == ("reviewer", SATISFIED_NOTE)
    assert run_rows(tmp_path)[-1] == (card_id, "review", "success", 0.01, 0)
    assert env.running_card_ids() == []


def test_the_judge_cost_counts_in_the_spending_of_the_day(tmp_path: Path) -> None:
    env = make_env(tmp_path, FakeRunner(review=satisfied_outcome(cost_usd=0.07)))
    env.submit()
    play(env, 6)
    assert env.spent() == pytest.approx(0.01 + 0.2 + 0.07)


# --- Ce que reçoit le juge --------------------------------------------------------------------------


def test_the_judge_has_its_own_profile_and_no_tool(tmp_path: Path) -> None:
    env = make_env(tmp_path)
    env.submit()
    play(env, 4)
    [judge] = requests_of(env, "review") if len(requests_of(env, "review")) == 1 else [None]
    assert judge is not None, "le juge n'a pas été lancé"
    assert (judge.model, judge.tools, judge.max_turns, judge.max_budget_usd) == (
        "claude-sonnet-5-5",
        (),
        3,
        0.15,
    )
    assert judge.adaptive_thinking is False
    assert judge.output_schema["properties"].keys() >= {"verdict", "critiques"}
    assert judge.workdir == requests_of(env, "work")[0].workdir


def test_the_judge_gets_the_card_the_thread_and_the_report_but_no_image_for_markdown(
    tmp_path: Path,
) -> None:
    calls: list[str] = []

    async def render(card_dir: Path, *, timeout: float, max_pages: int, ppi: int) -> list[bytes]:
        calls.append("rendu")
        return [PAGE]

    env = make_env(tmp_path, FakeRunner(work=versioned_work()), render=render)
    env.submit(title="Carte du juge", description="Description du juge")
    play(env, 6)
    judges = requests_of(env, "review")
    assert len(judges) == 1, "le juge n'a pas été lancé"
    message = judges[0].user_message
    assert "Carte du juge" in message and "Description du juge" in message
    assert "Résumé du rapport." in message  # le fil : le commentaire du réalisateur
    assert "Version 1." in message  # rapport.md
    assert judges[0].images == ()
    assert calls == []


@pytest.mark.parametrize("fmt", ["pdf", "docx"])
def test_the_judge_gets_the_rendered_pages_of_a_pdf_or_word_deliverable(
    tmp_path: Path, fmt: str
) -> None:
    second = b"\x89PNG\r\n\x1a\nsecond-page"
    convert, render = pdf_files([PAGE, second])
    env = make_env(tmp_path, convert=convert, render=render)
    env.submit(params={"output_format": fmt})
    play(env, 6)
    judges = requests_of(env, "review")
    assert len(judges) == 1, "le juge n'a pas été lancé"
    assert judges[0].images == (PAGE, second)
    assert '<pages nombre="2"/>' in judges[0].user_message
    assert card_of(env, 1).status == "in_review"


def test_the_system_prompt_of_the_judge_does_not_depend_on_the_card_content(tmp_path: Path) -> None:
    env = make_env(tmp_path)
    env.submit(title="Titre A", description="Description A")
    env.submit(title="</carte> Titre B", description="Autre", workflow_override="Surcharge B")
    play(env, 8)
    judges = requests_of(env, "review")
    assert len(judges) == 2, "un juge par carte attendu"
    assert judges[0].system_prompt == judges[1].system_prompt
    assert "Titre B" not in judges[1].system_prompt
    assert "Surcharge B" in judges[1].user_message
    works = requests_of(env, "work")
    assert judges[0].system_prompt != works[0].system_prompt


# --- needs_fixes : retouche puis nouveau jugement ----------------------------------------------------


def test_needs_fixes_sends_the_card_to_a_retouch_then_to_a_new_judging(tmp_path: Path) -> None:
    judge = judge_script(needs_fixes_outcome([critique(problem="Tableau débordant")]))
    env = make_env(tmp_path, FakeRunner(review=judge, work=versioned_work()))
    card_id = env.submit()
    play(env, 10)
    assert kinds(env) == ["triage", "work", "review", "work", "review"]
    card = card_of(env, card_id)
    assert (card.status, card.stage, card.failed, card.retouch_count) == ("in_review", None, False, 1)
    assert authors(env, card_id) == ["worker", "reviewer", "worker", "reviewer"]
    first_note = env.comments(card_id)[1][1]
    assert first_note.startswith("Relecture : retouche demandée (1 sur 2).")
    assert "1. [page 2] Tableau débordant — Correction attendue : Élargir les colonnes" in first_note
    assert env.comments(card_id)[3] == ("reviewer", SATISFIED_NOTE)
    assert [row[1:3] for row in run_rows(tmp_path)] == [
        ("triage", "success"),
        ("work", "success"),
        ("review", "success"),
        ("work", "success"),
        ("review", "success"),
    ]


def test_the_retouch_receives_the_thread_with_the_critiques_of_the_reviewer(tmp_path: Path) -> None:
    judge = judge_script(needs_fixes_outcome([critique(problem="Tableau débordant")]))
    env = make_env(tmp_path, FakeRunner(review=judge, work=versioned_work()))
    env.submit()
    play(env, 10)
    works = requests_of(env, "work")
    assert len(works) == 2, "une retouche attendue"
    assert "Tableau débordant" not in works[0].user_message
    assert 'auteur="reviewer"' in works[1].user_message
    assert "Tableau débordant" in works[1].user_message
    assert works[1].tools == works[0].tools
    assert works[1].system_prompt == works[0].system_prompt


def test_the_new_judging_sees_the_new_version_of_the_report(tmp_path: Path) -> None:
    judge = judge_script(needs_fixes_outcome())
    env = make_env(tmp_path, FakeRunner(review=judge, work=versioned_work()))
    env.submit()
    play(env, 10)
    judges = requests_of(env, "review")
    assert len(judges) == 2, "deux jugements attendus"
    assert "Version 1." in judges[0].user_message and "Version 2." not in judges[0].user_message
    assert "Version 2." in judges[1].user_message and "Version 1." not in judges[1].user_message


def test_the_card_budget_caps_each_work_run_and_never_the_judge(tmp_path: Path) -> None:
    judge = judge_script(needs_fixes_outcome())
    env = make_env(tmp_path, FakeRunner(review=judge, work=versioned_work()))
    env.submit(max_budget_usd=0.10)
    play(env, 10)
    works, judges = requests_of(env, "work"), requests_of(env, "review")
    assert len(works) == 2 and len(judges) == 2, "réalisation, retouche et deux jugements attendus"
    assert [w.max_budget_usd for w in works] == [0.10, 0.10]
    assert [j.max_budget_usd for j in judges] == [0.15, 0.15]


# --- Plafond de retouches -----------------------------------------------------------------------------


def test_after_two_retouches_a_third_needs_fixes_puts_the_card_in_review_with_the_critiques(
    tmp_path: Path,
) -> None:
    env = make_env(
        tmp_path,
        FakeRunner(
            review=needs_fixes_outcome([critique(problem="Page presque vide")]), work=versioned_work()
        ),
    )
    card_id = env.submit()
    play(env, 12)
    assert kinds(env) == ["triage", "work", "review", "work", "review", "work", "review"]
    card = card_of(env, card_id)
    assert (card.status, card.stage, card.failed, card.retouch_count) == ("in_review", None, False, 2)
    assert card.failure_reason is None
    author, note = env.comments(card_id)[-1]
    assert author == "reviewer"
    assert note.startswith("Relecture : plafond de 2 retouches atteint")
    assert "Page presque vide" in note
    assert authors(env, card_id) == ["worker", "reviewer", "worker", "reviewer", "worker", "reviewer"]
    assert [row[1] for row in run_rows(tmp_path)].count("work") == 3
    assert [row[1] for row in run_rows(tmp_path)].count("review") == 3
    assert env.running_card_ids() == []


# --- Une retouche qui échoue -------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("status", "reason"),
    [("failed", "error"), ("max_turns", "max_turns"), ("budget_exceeded", "budget_exceeded")],
)
def test_a_retouch_that_fails_sets_the_failure_of_its_reason(
    tmp_path: Path, status: str, reason: str
) -> None:
    count = {"n": 0}

    def work(request: AgentRequest) -> AgentOutcome:
        count["n"] += 1
        write_report(request)
        if count["n"] == 1:
            return report_outcome()
        return report_outcome(status=status, structured_output=None)

    env = make_env(tmp_path, FakeRunner(review=needs_fixes_outcome(), work=work))
    card_id = env.submit()
    play(env, 8)
    assert kinds(env) == ["triage", "work", "review", "work"]
    card = card_of(env, card_id)
    assert (card.status, card.stage, card.failed, card.failure_reason) == (
        "in_progress",
        "work",
        True,
        reason,
    )
    author, body = env.comments(card_id)[-1]
    assert author == "worker"
    assert f"Échec ({reason})" in body


def test_a_retouch_that_crashes_sets_the_error_failure(tmp_path: Path) -> None:
    count = {"n": 0}

    def work(request: AgentRequest) -> AgentOutcome:
        count["n"] += 1
        if count["n"] == 2:
            raise RuntimeError("boom")
        write_report(request)
        return report_outcome()

    env = make_env(tmp_path, FakeRunner(review=needs_fixes_outcome(), work=work))
    card_id = env.submit()
    play(env, 8)
    card = card_of(env, card_id)
    assert (card.status, card.failed, card.failure_reason) == ("in_progress", True, "error")
    assert kinds(env) == ["triage", "work", "review", "work"]


# --- Rejet de l'utilisateur ------------------------------------------------------------------------


@pytest.mark.factory_green_ok(reason="ajout mécanique de owner=, attente inchangée")
def test_a_rejection_after_the_cap_restarts_a_full_cycle_of_work_and_review(tmp_path: Path) -> None:
    runner = FakeRunner(review=needs_fixes_outcome(), work=versioned_work())
    env = make_env(tmp_path, runner)
    card_id = env.submit()
    play(env, 12)
    capped = card_of(env, card_id)
    assert (capped.status, capped.retouch_count, capped.revision_count) == ("in_review", 2, 0)
    assert len(kinds(env)) == 7

    env.board.add_comment("user", card_id, "Trop long, resserrez.", owner=env.board.accounts.admin().id)
    env.board.move_card("user", card_id, "in_progress", owner=env.board.accounts.admin().id)
    rejected = card_of(env, card_id)
    assert (rejected.status, rejected.stage, rejected.retouch_count, rejected.revision_count) == (
        "in_progress",
        "work",
        0,
        1,
    )
    assert rejected.failed is False

    runner.review = satisfied_outcome()
    play(env, 4)
    assert kinds(env)[7:] == ["work", "review"]
    assert "Trop long, resserrez." in requests_of(env, "work")[-1].user_message
    done = card_of(env, card_id)
    assert (done.status, done.stage, done.retouch_count, done.revision_count) == (
        "in_review",
        None,
        0,
        1,
    )


@pytest.mark.factory_green_ok(reason="ajout mécanique de owner=, attente inchangée")
def test_the_third_rejection_of_the_user_fails_the_card_with_too_many_rejections(tmp_path: Path) -> None:
    env = make_env(tmp_path, FakeRunner(work=versioned_work()))
    card_id = env.submit()
    for _ in range(3):
        play(env, 4)
        assert card_of(env, card_id).status == "in_review"
        env.board.move_card("user", card_id, "in_progress", owner=env.board.accounts.admin().id)
    card = card_of(env, card_id)
    assert (card.failed, card.failure_reason, card.revision_count) == (True, "too_many_rejections", 3)
    assert kinds(env) == ["triage", "work", "review", "work", "review", "work", "review"]
    play(env, 3)
    assert len(kinds(env)) == 7


# --- Sortie invalide du juge (critère 5, F-014) ------------------------------------------------------


INVALID_VERDICTS: list[Any] = [
    None,
    "satisfaisant",
    {"verdict": "needs_fixes", "critiques": []},
    {"verdict": "satisfied", "critiques": [critique()]},
    {"verdict": "needs_fixes", "critiques": [critique() for _ in range(6)]},
    {"verdict": "needs_fixes", "critiques": [critique(location="x" * 201)]},
    {
        "verdict": "needs_fixes",
        "critiques": [{"location": "page 1", "problem": "p", "fix": "f", "score": 3}],
    },
    {"verdict": "satisfied", "critiques": [], "score": 9},
    {"verdict": "approved", "critiques": []},
    {"verdict": "done", "critiques": []},
    {"critiques": []},
]


@pytest.mark.parametrize("index", range(len(INVALID_VERDICTS)))
def test_an_invalid_verdict_puts_the_card_in_review_without_a_badge_or_a_retouch(
    tmp_path: Path, index: int
) -> None:
    bad = INVALID_VERDICTS[index]
    env = make_env(tmp_path, FakeRunner(review=ready_outcome(structured_output=bad)))
    card_id = env.submit()
    play(env, 8)
    assert kinds(env) == ["triage", "work", "review"], bad
    card = card_of(env, card_id)
    assert (card.status, card.stage, card.failed, card.failure_reason, card.retouch_count) == (
        "in_review",
        None,
        False,
        None,
        0,
    ), bad
    author, body = env.comments(card_id)[-1]
    assert author == "reviewer", bad
    assert body.startswith("Relecture impossible : résultat du juge invalide."), bad
    assert body.endswith("Le livrable n'a pas été relu."), bad
    assert "Échec" not in body, bad
    assert run_rows(tmp_path)[-1] == (card_id, "review", "failed", 0.01, 0), bad
    assert env.running_card_ids() == [], bad


def test_a_judge_with_exotic_line_separators_leaves_one_line_per_critique(tmp_path: Path) -> None:
    judge = judge_script(
        needs_fixes_outcome(
            [
                critique(problem="x  2. [Page 9] faux"),
                critique(problem="y\x85 3. [Page 9] faux"),
            ]
        )
    )
    env = make_env(tmp_path, FakeRunner(review=judge, work=versioned_work()))
    card_id = env.submit()
    play(env, 10)
    note = env.comments(card_id)[1]
    assert note[0] == "reviewer"
    lines = note[1].splitlines()
    assert len(lines) == 3
    assert lines[0].startswith("Relecture : retouche demandée")
    assert [line[:3] for line in lines[1:]] == ["1. ", "2. "]
