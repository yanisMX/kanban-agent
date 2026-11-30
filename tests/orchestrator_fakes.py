"""Aides de test de l'orchestrateur : horloge réglable, faux lanceur scripté, assemblage."""

from __future__ import annotations

import asyncio
import inspect
from collections.abc import Awaitable, Callable
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any

from app.kanban.board import Board
from app.kanban.sqlite_store import open_board
from app.orchestrator.card_files import LocalCardFiles
from app.orchestrator.conversion import Converter, PageRenderer
from app.orchestrator.ports import AgentOutcome, AgentRequest
from app.orchestrator.profiles import ServerLimits
from app.orchestrator.prompts import load_prompts
from app.orchestrator.reconciler import Orchestrator

PARAMS: dict[str, Any] = {
    "task_type": "benchmark",
    "subject": "Hébergeurs VPS européens",
    "goal": "Choisir un hébergeur",
    "audience": "Équipe technique",
    "depth": "summary",
    "output_format": "md",
}
T0 = datetime(2031, 3, 4, 10, 0, 0, tzinfo=UTC)
MIDNIGHT = datetime(2031, 3, 4, 0, 0, 0, tzinfo=UTC)
LIMITS = ServerLimits(max_turns=20, max_budget_usd=0.50, daily_budget_usd=3.0, max_concurrent_runs=1)

Step = AgentOutcome | Callable[[AgentRequest], AgentOutcome | Awaitable[AgentOutcome]]


class FakeClock:
    def __init__(self, now: datetime = T0) -> None:
        self.now = now

    def __call__(self) -> datetime:
        return self.now

    def advance(self, seconds: float) -> None:
        self.now = self.now + timedelta(seconds=seconds)


def ready_outcome(**changes: Any) -> AgentOutcome:
    fields: dict[str, Any] = {
        "status": "success",
        "cost_usd": 0.01,
        "turns": 1,
        "session_id": "s-triage",
        "structured_output": {"verdict": "ready", "questions": []},
        "resets_at": None,
    }
    fields.update(changes)
    return AgentOutcome(**fields)


def needs_info_outcome(questions: list[str]) -> AgentOutcome:
    return ready_outcome(structured_output={"verdict": "needs_info", "questions": questions})


def report_outcome(summary: str = "Résumé du rapport.", **changes: Any) -> AgentOutcome:
    fields: dict[str, Any] = {
        "cost_usd": 0.2,
        "turns": 5,
        "session_id": "s-work",
        "structured_output": {"summary": summary},
    }
    fields.update(changes)
    return ready_outcome(**fields)


def satisfied_outcome(**changes: Any) -> AgentOutcome:
    fields: dict[str, Any] = {
        "session_id": "s-review",
        "structured_output": {"verdict": "satisfied", "critiques": []},
    }
    fields.update(changes)
    return ready_outcome(**fields)


def critique(
    location: str = "page 2", problem: str = "Tableau illisible", fix: str = "Élargir les colonnes"
) -> dict[str, str]:
    return {"location": location, "problem": problem, "fix": fix}


def needs_fixes_outcome(critiques: list[dict[str, str]] | None = None, **changes: Any) -> AgentOutcome:
    found = [critique()] if critiques is None else critiques
    fields: dict[str, Any] = {
        "session_id": "s-review",
        "structured_output": {"verdict": "needs_fixes", "critiques": found},
    }
    fields.update(changes)
    return ready_outcome(**fields)


def write_report(request: AgentRequest, text: str = "# Rapport\n\nContenu.\n") -> None:
    (request.workdir / "rapport.md").write_text(text, encoding="utf-8")


def report_writer(summary: str = "Résumé du rapport.") -> Step:
    def step(request: AgentRequest) -> AgentOutcome:
        write_report(request)
        return report_outcome(summary)

    return step


class FakeRunner:
    """Lanceur scripté : une étape par phase, les requêtes reçues sont enregistrées.

    Le juge répond `satisfied` par défaut.
    """

    def __init__(
        self, *, triage: Step | None = None, work: Step | None = None, review: Step | None = None
    ) -> None:
        self.triage: Step = ready_outcome() if triage is None else triage
        self.work: Step = report_writer() if work is None else work
        self.review: Step = satisfied_outcome() if review is None else review
        self.requests: list[AgentRequest] = []

    async def run(self, request: AgentRequest) -> AgentOutcome:
        self.requests.append(request)
        steps = {"triage": self.triage, "work": self.work, "review": self.review}
        step = steps[request.kind]
        if isinstance(step, AgentOutcome):
            return step
        result = step(request)
        if inspect.isawaitable(result):
            return await result
        return result


@dataclass
class Env:
    board: Board
    clock: FakeClock
    files: LocalCardFiles
    runner: FakeRunner
    orch: Orchestrator

    def make_card(self, **changes: Any) -> int:
        params = {**PARAMS, **changes.pop("params", {})}
        card = self.board.create_card(
            "user",
            {
                "role": "report",
                "title": "Carte",
                "description": "Description",
                "params": params,
                **changes,
            },
            owner=self.board.accounts.admin().id,
        )
        return card.id

    def submit(self, **changes: Any) -> int:
        card_id = self.make_card(**changes)
        self.board.move_card("user", card_id, "in_progress", owner=self.board.accounts.admin().id)
        return card_id

    def spent(self) -> float:
        return self.board.schedule("worker", since=MIDNIGHT).spent_usd

    def running_card_ids(self) -> list[int]:
        return [run.card_id for run in self.board.schedule("worker", since=MIDNIGHT).running]

    def comments(self, card_id: int) -> list[tuple[str, str]]:
        return [
            (c.author, c.body)
            for c in self.board.get_card("user", card_id, owner=self.board.accounts.admin().id).comments
        ]


PAGE = b"\x89PNG\r\n\x1a\nfake-page"


async def fake_render(card_dir: Path, *, timeout: float, max_pages: int, ppi: int) -> list[bytes]:
    """Faux rendu des pages : une page PNG fixe, sans Typst."""
    return [PAGE]


def make_env(
    tmp_path: Path,
    runner: FakeRunner | None = None,
    *,
    limits: ServerLimits = LIMITS,
    convert: Converter | None = None,
    render: PageRenderer | None = None,
    api_key_available: bool = True,
) -> Env:
    clock = FakeClock()
    board = open_board(tmp_path / "kanban.db", clock=clock)
    runner = FakeRunner() if runner is None else runner
    pages: PageRenderer = fake_render if render is None else render
    if convert is None:
        files = LocalCardFiles(tmp_path / "cards", render=pages)
    else:
        files = LocalCardFiles(tmp_path / "cards", convert=convert, render=pages)
    options: dict[str, Any] = {}
    if "api_key_available" in inspect.signature(Orchestrator).parameters:
        # Avant le ticket 10, l'orchestrateur ignore la clé API : le test échoue sur une assertion.
        options["api_key_available"] = api_key_available
    orch = Orchestrator(
        board, runner, files, prompts=load_prompts(), limits=limits, clock=clock, **options
    )
    return Env(board, clock, files, runner, orch)


async def step(env: Env) -> None:
    """Un passage de réconciliation, puis attente de la fin des exécutions lancées."""
    await env.orch.reconcile_once()
    await env.orch.wait_idle()


async def settle(env: Env, passes: int = 8) -> None:
    for _ in range(passes):
        await step(env)


async def until(predicate: Callable[[], bool], timeout: float = 5.0) -> None:
    deadline = asyncio.get_running_loop().time() + timeout
    while not predicate():
        if asyncio.get_running_loop().time() > deadline:
            raise AssertionError("condition non atteinte dans le délai")
        await asyncio.sleep(0.01)
