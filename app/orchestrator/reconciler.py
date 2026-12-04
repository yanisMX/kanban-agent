"""Orchestrateur : boucle de réconciliation qui lance le tri puis la réalisation des cartes « En cours ».

Noyau pur : le lanceur d'agent, les dossiers de cartes et l'horloge sont injectés.
"""

from __future__ import annotations

import asyncio
import logging
import math
from collections.abc import Mapping
from datetime import UTC, datetime, timedelta

from app.kanban.accounts import billing_source
from app.kanban.board import Board
from app.kanban.errors import KanbanError
from app.kanban.model import BillingSource, Candidate, Card, Run, RunOutcome, Schedule, Stage
from app.orchestrator.ports import (
    AgentOutcome,
    AgentRequest,
    AgentRunner,
    CardFiles,
    Clock,
    DeliveryError,
    EgressUnavailable,
    ReviewMaterial,
)
from app.orchestrator.profiles import PROFILES, AgentProfile, ServerLimits
from app.orchestrator.prompts import Prompts
from app.orchestrator.results import (
    ReportResult,
    ReviewResult,
    TriageResult,
    output_schema,
    review_comment,
)

logger = logging.getLogger(__name__)

_MAX_COST = 1_000.0
_MAX_DURATION_MS = 7 * 24 * 3600 * 1000
_MAX_SESSION_ID = 200
_MAX_TURNS_SHOWN = 10**9
_CAUSES = {
    "failed": "l'agent a échoué",
    "budget_exceeded": "budget de l'agent dépassé",
    "max_turns": "nombre de tours maximal atteint",
    "timeout": "durée maximale dépassée",
}
_EGRESS_CAUSE = "sortie réseau indisponible (proxy arrêté), relancer la carte plus tard"
_INVALID_CAUSE = "résultat de l'agent invalide"
_REVIEW_CAUSES = {
    "failed": "le juge a échoué",
    "budget_exceeded": "budget du juge dépassé",
    "max_turns": "nombre de tours maximal atteint",
    "timeout": "durée maximale dépassée",
}
_REVIEW_INVALID_CAUSE = "résultat du juge invalide"
_REVIEW_MATERIAL_CAUSE = "rendu des pages impossible"
_REVIEW_REASONS = {_REVIEW_INVALID_CAUSE, _REVIEW_MATERIAL_CAUSE, _EGRESS_CAUSE}
_NO_DELIVERABLE_CAUSE = "livrable impossible à produire"
_DEFAULT_PAUSE = timedelta(minutes=15)
_MAX_PAUSE = timedelta(hours=24)
NO_KEY_NOTE = (
    "Aucune clé API n'est configurée : la carte attend. "
    "L'abonnement n'est jamais utilisé pour la carte d'un proche."
)
_Started = tuple[Run, Card, AgentProfile, float, BillingSource]
_REASONS = {"failed": "error", "budget_exceeded": "budget_exceeded", "max_turns": "max_turns"}


def _midnight(now: datetime) -> datetime:
    return now.astimezone(UTC).replace(hour=0, minute=0, second=0, microsecond=0)


class Orchestrator:
    """Lance au plus `max_concurrent_runs` exécutions, une carte à la fois par ordre d'`id`."""

    def __init__(
        self,
        board: Board,
        runner: AgentRunner,
        files: CardFiles,
        *,
        prompts: Prompts,
        limits: ServerLimits,
        clock: Clock | None = None,
        profiles: Mapping[Stage, AgentProfile] = PROFILES,
        api_key_available: bool = False,
    ) -> None:
        """`clock` absente : `datetime.now(UTC)`."""
        self._board = board
        self._runner = runner
        self._files = files
        self._prompts = prompts
        self._limits = limits
        self._clock: Clock = clock if clock is not None else (lambda: datetime.now(UTC))
        self._profiles = profiles
        self._api_key_available = api_key_available
        self._tasks: set[asyncio.Task[None]] = set()
        self._run_tasks: dict[int, asyncio.Task[None]] = {}
        self._cancel_seen: set[int] = set()
        self._pause_until: dict[BillingSource, datetime] = {}
        self._cap_notified: set[tuple[int, str, str | None]] = set()
        self._owners: dict[int, int] = {}  # carte → propriétaire, appris au lancement

    def _in_flight(self) -> int:
        return sum(1 for task in self._tasks if not task.done())

    def pause_until(self, source: BillingSource) -> datetime | None:
        """Heure de reprise de la source si elle est en pause, sinon None."""
        resume = self._pause_until.get(source)
        return resume if resume is not None and self._clock() < resume else None

    async def reconcile_once(self) -> None:
        """Un passage : annulations, pause, concurrence, plafond, puis au plus un lancement en tâche
        de fond. Ne lève pas sur un refus du tableau."""
        now = self._clock()
        view = self._board.schedule("worker", since=_midnight(now))
        for cancelling in view.cancelling:
            self._cancel(cancelling)
        if self._in_flight() >= self._limits.max_concurrent_runs:
            return
        for candidate in view.candidates:
            run = self._try_start(candidate, view, now)
            if run is not None:
                self._launch(*run)
                return

    def _try_start(self, candidate: Candidate, view: Schedule, now: datetime) -> _Started | None:
        """Ouvre l'exécution de la candidate si rien ne la bloque ; sinon note la cause et rend None."""
        card = candidate.card
        if candidate.owner_status != "active" or card.stage is None:
            return None
        source = billing_source(candidate.owner_role)
        if self.pause_until(source) is not None:
            return None  # le commentaire de la pause existe déjà
        profile = self._profiles[card.stage]
        if source == "api_key" and not self._api_key_available:
            self._notify(card, profile, "no_key", NO_KEY_NOTE, None)
            return None
        budget = min(profile["max_budget_usd"], self._limits.max_budget_usd)
        if profile["card_budget_applies"] and card.max_budget_usd is not None:
            budget = min(budget, card.max_budget_usd)
        limit = self._limits.daily_budget_usd
        if view.spent_usd + budget > limit + 1e-9:
            note = (
                f"Budget du jour atteint ({view.spent_usd:.2f} $ engagés sur {limit:.2f} $) : "
                "la carte repartira après minuit UTC."
            )
            self._notify(card, profile, "absolute", note, now)
            return None
        own = candidate.owner_daily_budget_usd
        if candidate.owner_spent_usd + budget > own + 1e-9:
            note = (
                f"Plafond personnel du jour atteint ({candidate.owner_spent_usd:.2f} sur {own:.2f} $) : "
                "la carte repartira après minuit UTC."
            )
            self._notify(card, profile, "personal", note, now)
            return None
        key_limit = view.api_key_daily_budget_usd
        if source == "api_key" and view.api_key_spent_usd + budget > key_limit + 1e-9:
            note = (
                f"Plafond du jour de la clé API atteint ({view.api_key_spent_usd:.2f} sur "
                f"{key_limit:.2f} $) : la carte repartira après minuit UTC."
            )
            self._notify(card, profile, "api_key", note, now)
            return None
        try:
            run = self._board.start_run(profile["actor"], card.id, profile["kind"], budget_usd=budget)
        except KanbanError as error:
            logger.warning("Ouverture d'exécution refusée pour la carte %s : %s", card.id, error)
            return None
        return run, card, profile, budget, source

    def _launch(
        self, run: Run, card: Card, profile: AgentProfile, budget: float, source: BillingSource
    ) -> None:
        task = asyncio.create_task(self._execute(run, card, profile, budget, source))
        self._tasks.add(task)
        self._run_tasks[run.id] = task

        def forget(_: asyncio.Task[None], run_id: int = run.id) -> None:
            self._run_tasks.pop(run_id, None)
            self._cancel_seen.discard(run_id)

        task.add_done_callback(self._tasks.discard)
        task.add_done_callback(forget)

    def _cancel(self, run: Run) -> None:
        task = self._run_tasks.get(run.id)
        if task is not None:
            if not task.done():
                self._cancel_seen.add(run.id)
                task.cancel()
            return
        profile = self._profiles.get(run.kind)
        if profile is None:
            logger.error("Exécution orpheline %s de type inconnu.", run.id)
            return
        budget = run.budget_usd if run.budget_usd is not None else 0.0
        self._close_cancelled(run, run.card_id, profile["actor"], budget)

    def _notify(
        self, card: Card, profile: AgentProfile, cause: str, text: str, now: datetime | None
    ) -> None:
        """Un seul commentaire par carte, cause et jour UTC (la clé absente n'a pas de jour)."""
        self._owners[card.id] = card.owner_id
        day = None if now is None else now.astimezone(UTC).date().isoformat()
        key = (card.id, cause, day)
        if key in self._cap_notified:
            return
        self._cap_notified.add(key)
        self._comment(profile["actor"], card.id, text)

    def _comment(self, actor: str, card_id: int, text: str) -> None:
        try:
            owner = self._owners.get(card_id)  # inconnu (reprise après redémarrage) : l'administrateur
            owner = self._board.accounts.admin().id if owner is None else owner
            self._board.add_comment(actor, card_id, text, owner=owner)
        except KanbanError as error:
            logger.warning("Commentaire refusé sur la carte %s : %s", card_id, error)

    def _file_names(self, card_id: int) -> str:
        try:
            return ", ".join(self._files.listing(card_id)) or "aucun"
        except OSError:
            logger.exception("Liste des fichiers illisible pour la carte %s.", card_id)
            return "illisibles"

    def _close_cancelled(self, run: Run, card_id: int, actor: str, budget: float) -> None:
        self._close(run, card_id, actor, budget, "cancelled", None, "")

    async def wait_idle(self) -> None:
        """Attend la fin des exécutions lancées."""
        while self._tasks:
            await asyncio.gather(*list(self._tasks), return_exceptions=True)
            self._tasks = {task for task in self._tasks if not task.done()}

    async def run_forever(self, interval: float = 2.0) -> None:
        """Boucle de passages ; l'exception d'un passage est journalisée, la boucle continue."""
        while True:
            try:
                await self.reconcile_once()
            except Exception:
                logger.exception("Passage de réconciliation en erreur.")
            await asyncio.sleep(interval)

    async def shutdown(self) -> None:
        """Annule les tâches en vol sans rien écrire ; le nettoyage du prochain démarrage les clôt."""
        tasks = list(self._tasks)
        for task in tasks:
            task.cancel()
        await asyncio.gather(*tasks, return_exceptions=True)
        self._tasks = set()

    async def _execute(
        self, run: Run, card: Card, profile: AgentProfile, budget: float, source: BillingSource
    ) -> None:
        actor = profile["actor"]
        outcome: AgentOutcome | None = None
        guard = asyncio.timeout(profile["max_run_seconds"])
        is_review = profile["kind"] == "review"
        self._owners[card.id] = card.owner_id  # propriétaire connu pour les commentaires de la carte
        try:
            detail = self._board.get_card(actor, card.id, owner=card.owner_id)
            async with guard:
                material: ReviewMaterial | None = None
                if is_review:
                    try:
                        material = await self._files.review_material(card.id, card.params.output_format)
                    except DeliveryError as error:
                        logger.warning("Matière du juge impossible, carte %s : %s", card.id, error)
                        self._close(run, card.id, actor, budget, "failed", None, _REVIEW_MATERIAL_CAUSE)
                        return
                request = AgentRequest(
                    kind=profile["kind"],
                    model=profile["model"],
                    tools=profile["tools"],
                    system_prompt=self._prompts.system_prompt(
                        profile["kind"], card.role, card.params.task_type
                    ),
                    user_message=(
                        self._prompts.review_message(detail, material)
                        if material is not None
                        else self._prompts.user_message(detail)
                    ),
                    workdir=self._files.workdir(card.id),
                    max_turns=min(profile["max_turns"], self._limits.max_turns),
                    max_budget_usd=budget,
                    adaptive_thinking=profile["kind"] == "work" and card.params.depth == "in_depth",
                    output_schema=output_schema(profile["result_model"]),
                    billing_source=source,
                    images=material.pages if material is not None else (),
                )
                outcome = await self._runner.run(request)
        except asyncio.CancelledError:
            if run.id in self._cancel_seen:
                self._close(run, card.id, actor, budget, "cancelled", None, "")
                return
            raise
        except EgressUnavailable:
            logger.warning("Proxy de sortie injoignable pour la carte %s.", card.id)
            self._close(run, card.id, actor, budget, "failed", None, _EGRESS_CAUSE)
            return
        except TimeoutError:
            if guard.expired():
                self._close(run, card.id, actor, budget, "timeout", None, _CAUSES["timeout"])
            else:
                logger.exception("Plantage du lanceur sur la carte %s.", card.id)
                self._close(run, card.id, actor, budget, "failed", None, _CAUSES["failed"])
            return
        except Exception:
            logger.exception("Plantage du lanceur sur la carte %s.", card.id)
            self._close(run, card.id, actor, budget, "failed", None, _CAUSES["failed"])
            return
        if outcome.status == "rate_limited":
            closed = self._close(run, card.id, actor, budget, "rate_limited", outcome, "")
            if closed is not None and closed.status == "rate_limited":
                self._pause(source, outcome, actor, card.id)
            return
        if outcome.status != "success":
            self._close(
                run, card.id, actor, budget, outcome.status, outcome, _CAUSES.get(outcome.status, "")
            )
            return
        try:
            result = profile["result_model"].model_validate(outcome.structured_output)
        except Exception:
            invalid = _REVIEW_INVALID_CAUSE if is_review else _INVALID_CAUSE
            self._close(run, card.id, actor, budget, "failed", outcome, invalid)
            return
        if isinstance(result, ReviewResult):
            note = review_comment(result, retouch_count=card.retouch_count)
            self._close(run, card.id, actor, budget, "success", outcome, "", result.verdict, note)
            return
        if isinstance(result, TriageResult):
            if result.verdict == "ready":
                self._close(run, card.id, actor, budget, "success", outcome, "", "ready")
            else:
                questions = "\n".join(f"{n}. {text}" for n, text in enumerate(result.questions, 1))
                self._close(run, card.id, actor, budget, "success", outcome, "", "needs_info", questions)
            return
        if not isinstance(result, ReportResult):
            self._close(run, card.id, actor, budget, "failed", outcome, _INVALID_CAUSE)
            return
        try:
            await self._files.deliver(card.id, card.params.output_format)
        except Exception as error:
            logger.warning("Livrable impossible pour la carte %s : %s", card.id, error)
            self._close(run, card.id, actor, budget, "failed", outcome, _NO_DELIVERABLE_CAUSE)
            return
        self._close(run, card.id, actor, budget, "success", outcome, "", "delivered", result.summary)

    def _pause(self, source: BillingSource, outcome: AgentOutcome, actor: str, card_id: int) -> None:
        now = self._clock()
        resets = outcome.resets_at
        if isinstance(resets, datetime):
            resets = resets if resets.tzinfo is not None else resets.replace(tzinfo=UTC)
        if not isinstance(resets, datetime) or resets <= now:
            resets = now + _DEFAULT_PAUSE
        resets = min(resets, now + _MAX_PAUSE)
        self._pause_until[source] = resets
        name = "de l'abonnement" if source == "subscription" else "de la clé API"
        shown = resets.astimezone(UTC).strftime("%H:%M")
        self._comment(
            actor,
            card_id,
            f"Limite d'usage {name} atteinte : reprise vers {shown} UTC.",
        )

    def _close(
        self,
        run: Run,
        card_id: int,
        actor: str,
        budget: float,
        status: str,
        outcome: AgentOutcome | None,
        cause: str,
        issue: RunOutcome | None = None,
        comment: str | None = None,
    ) -> Run | None:
        cost, estimated = self._cost(outcome, budget)
        turns = outcome.turns if outcome is not None else None
        if status in ("rate_limited", "cancelled"):
            comment = None
        elif status != "success":
            reason = _REASONS.get(status, status)
            shown = (
                str(turns)
                if isinstance(turns, int)
                and not isinstance(turns, bool)
                and 0 <= turns <= _MAX_TURNS_SHOWN
                else "inconnus"
            )
            if run.kind == "review":
                cause = cause if cause in _REVIEW_REASONS else _REVIEW_CAUSES.get(status, cause)
                comment = (
                    f"Relecture impossible : {cause}. Tours : {shown}. "
                    f"Coût : {cost:.2f} ${' (estimé)' if estimated else ''}. "
                    "Le livrable n'a pas été relu."
                )
            else:
                comment = None
            comment = comment or (
                f"Échec ({reason}) : {cause}. Tours : {shown}. "
                f"Coût : {cost:.2f} ${' (estimé)' if estimated else ''}. "
                f"Fichiers : {self._file_names(card_id)}."
            )
        session = outcome.session_id if outcome is not None else None
        if not isinstance(session, str) or len(session) > _MAX_SESSION_ID:
            session = None
        try:
            done = self._board.finish_run(
                actor,
                run.id,
                status=status,
                cost_usd=cost,
                duration_ms=self._duration(run),
                session_id=session,
                cost_estimated=estimated,
                outcome=issue,
                comment=comment,
            )
        except KanbanError as error:
            logger.error("Clôture refusée pour l'exécution %s : %s", run.id, error)
            return None
        if done.status == "cancelled":
            self._comment(
                actor,
                card_id,
                f"Exécution annulée. Coût : {cost:.2f} ${' (estimé)' if estimated else ''}. "
                f"Fichiers : {self._file_names(card_id)}.",
            )
        return done

    @staticmethod
    def _cost(outcome: AgentOutcome | None, budget: float) -> tuple[float, bool]:
        raw = None if outcome is None else outcome.cost_usd
        if raw is None or isinstance(raw, bool):
            return budget, True
        try:
            value = float(raw)
        except (OverflowError, TypeError, ValueError):
            return budget, True
        if math.isnan(value) or math.isinf(value):
            return budget, True
        return min(max(value, 0.0), _MAX_COST), False

    def _duration(self, run: Run) -> int:
        if run.started_at is None:
            return 0
        elapsed = int((self._clock() - run.started_at).total_seconds() * 1000)
        return min(max(elapsed, 0), _MAX_DURATION_MS)
