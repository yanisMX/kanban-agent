"""Cœur du tableau : `Board` porte toutes les règles (validation, machine à états, corrections,
Échec, verrou d'exécution, acteur de chaque action).

Module pur : il voit le stockage à travers le port `Store` / `Transaction`, jamais `sqlite3`.
Interface complète : section « Interfaces » de docs/features/kanban-etape-1-mcp/architecture.md.
"""

from __future__ import annotations

import math
from collections.abc import Callable, Mapping
from contextlib import AbstractContextManager
from datetime import UTC, datetime
from typing import Any, Protocol, get_args

from pydantic import ValidationError

from app.kanban.errors import (
    CardFailed,
    CardLocked,
    CardNotFound,
    EditRefused,
    InvalidInput,
    RunNotFound,
    RunNotRunning,
    TransitionRefused,
    UnknownActor,
)
from app.kanban.model import (
    Actor,
    Card,
    CardDetail,
    CardDraft,
    Comment,
    NewCard,
    Role,
    Run,
    RunKind,
    Status,
)

_ACTORS: tuple[str, ...] = get_args(Actor)
_STATUSES: tuple[str, ...] = get_args(Status)
_ROLES: tuple[str, ...] = get_args(Role)

_RUN_KINDS: tuple[str, ...] = get_args(RunKind)
_MAX_SESSION_ID_LENGTH = 200
_FINAL_RUN_STATUSES: tuple[str, ...] = ("success", "failed", "budget_exceeded", "max_turns")
_FAILURE_OF_RUN: dict[str, str] = {
    "failed": "error",
    "budget_exceeded": "budget_exceeded",
    "max_turns": "max_turns",
}

_TRANSITIONS: dict[str, tuple[str, ...]] = {
    "todo": ("in_progress",),
    "in_progress": ("needs_info", "in_review"),
    "needs_info": ("todo", "in_progress"),
    "in_review": ("done", "in_progress"),
    "done": (),
}
_ACKNOWLEDGE: tuple[str, ...] = ("todo", "in_progress")
_MAX_REJECTIONS = 3
_MAX_COMMENT = 10_000
_EDITABLE: tuple[str, ...] = (
    "title",
    "description",
    "params",
    "workflow_override",
    "max_budget_usd",
)


_MAX_SHOWN = 50
_MAX_ERRORS = 10
_MAX_COST_USD = 1_000
_MAX_DURATION_MS = 604_800_000


def _clip(value: object) -> str:
    """Valeur reçue bornée à 50 caractères, suivie de « … » si elle est coupée."""
    try:
        text = str(value)
    except Exception:  # entier de plus de 4 300 chiffres, ou `__str__` qui lève
        return "(nombre trop long)"
    return text if len(text) <= _MAX_SHOWN else text[:_MAX_SHOWN] + "…"


def _describe(error: ValidationError) -> str:
    items = error.errors()
    parts = []
    for item in items[:_MAX_ERRORS]:
        field = _clip(".".join(str(p) for p in item["loc"])) or "(donnée)"
        parts.append(f"{field} : {item['msg']}")
    message = "Donnée invalide, " + " ; ".join(parts)
    if len(items) > _MAX_ERRORS:
        message += f" ; … {len(items) - _MAX_ERRORS} autres erreurs omises"
    return message


def _check_filter(name: str, value: str | None, allowed: tuple[str, ...]) -> None:
    if value is not None and value not in allowed:
        raise InvalidInput(
            f"Filtre « {name} » invalide : {_clip(value)!r}. Valeurs permises : {', '.join(allowed)}."
        )


class Transaction(Protocol):
    """Port de stockage, interne au paquet : lectures et écritures d'une transaction ouverte."""

    def get_card(self, card_id: int) -> Card | None: ...

    def find_cards(self, status: Status | None, role: Role | None) -> list[Card]: ...

    def insert_card(self, draft: CardDraft) -> Card: ...

    def save_card(self, card: Card) -> None: ...

    def comments_of(self, card_id: int) -> list[Comment]: ...

    def insert_comment(self, card_id: int, author: Actor, body: str, at: datetime) -> Comment: ...

    def get_run(self, run_id: int) -> Run | None: ...

    def running_run(self, card_id: int) -> Run | None: ...

    def running_runs(self) -> list[Run]: ...

    def insert_run(self, card_id: int, kind: RunKind, at: datetime) -> Run: ...

    def save_run(self, run: Run) -> None: ...


class Store(Protocol):
    """Port de stockage : `transaction(write=True)` sérialise vérification et écriture."""

    def transaction(self, *, write: bool) -> AbstractContextManager[Transaction]: ...

    def close(self) -> None: ...


def parse_actor(value: str | None) -> Actor:
    """Renvoie l'acteur connu ; `UnknownActor` si `value` est absent ou inconnu."""
    if value not in _ACTORS:
        raise UnknownActor(f"Acteur inconnu : {value!r}. Acteurs connus : {', '.join(_ACTORS)}.")
    return value  # type: ignore[return-value]


class Board:
    """Le tableau. Chaque opération reçoit l'acteur en premier argument et le vérifie.

    Ordre des contrôles : acteur → forme (`InvalidInput`) → existence (`CardNotFound`,
    `RunNotFound`) → verrou (`CardLocked`) → règle (`TransitionRefused`, `EditRefused`,
    `CardFailed`, `RunNotRunning`). Un refus n'écrit rien.
    """

    def __init__(self, store: Store, clock: Callable[[], datetime] | None = None) -> None:
        self._store = store
        self._clock: Callable[[], datetime] = clock or (lambda: datetime.now(UTC))

    def create_card(self, actor: str, data: Mapping[str, Any]) -> Card:
        """Valide `data` contre `NewCard` ; carte en `todo`, sans Échec, `revision_count = 0`."""
        parse_actor(actor)
        try:
            new = NewCard.model_validate(dict(data))
        except ValidationError as error:
            raise InvalidInput(_describe(error)) from None
        now = self._clock()
        draft = CardDraft(
            role=new.role,
            title=new.title,
            description=new.description,
            status="todo",
            failed=False,
            failure_reason=None,
            revision_count=0,
            workflow_override=new.workflow_override,
            max_budget_usd=new.max_budget_usd,
            params=new.params,
            created_at=now,
            updated_at=now,
        )
        with self._store.transaction(write=True) as tx:
            return tx.insert_card(draft)

    def list_cards(
        self, actor: str, *, status: str | None = None, role: str | None = None
    ) -> list[Card]:
        """Cartes par `id` croissant ; filtres combinables ; filtre hors liste → `InvalidInput`."""
        parse_actor(actor)
        _check_filter("status", status, _STATUSES)
        _check_filter("role", role, _ROLES)
        with self._store.transaction(write=False) as tx:
            return tx.find_cards(status, role)  # type: ignore[arg-type]

    def get_card(self, actor: str, card_id: int) -> CardDetail:
        """La carte et ses commentaires dans l'ordre chronologique."""
        parse_actor(actor)
        with self._store.transaction(write=False) as tx:
            card = tx.get_card(card_id)
            if card is None:
                raise CardNotFound(f"Carte inconnue : {card_id}.")
            comments = tx.comments_of(card_id)
        return CardDetail(**card.model_dump(), comments=comments)

    def update_card(self, actor: str, card_id: int, changes: Mapping[str, Any]) -> Card:
        """Modifie les champs éditables ; `params` fusionné champ à champ puis revalidé.

        Permis hors verrou, et en `todo`, en `needs_info` ou avec le badge Échec.
        """
        parse_actor(actor)
        unknown = [name for name in changes if name not in _EDITABLE]
        if unknown:
            cited = ", ".join(_clip(name) for name in unknown[:_MAX_ERRORS])
            if len(unknown) > _MAX_ERRORS:
                cited += f", … {len(unknown) - _MAX_ERRORS} autres omis"
            raise InvalidInput(
                f"Champ non modifiable ou inconnu : {cited}. "
                f"Champs modifiables : {', '.join(_EDITABLE)}."
            )
        if not changes:
            raise InvalidInput(f"Modification vide. Champs modifiables : {', '.join(_EDITABLE)}.")
        with self._store.transaction(write=True) as tx:
            card = tx.get_card(card_id)
            if card is None:
                raise CardNotFound(f"Carte inconnue : {card_id}.")
            run = tx.running_run(card_id)
            if run is not None:
                raise CardLocked(f"Carte verrouillée par l'exécution n° {run.id}.")
            if not card.failed and card.status not in ("todo", "needs_info"):
                raise EditRefused(
                    f"Modification refusée : la carte est en {card.status}. "
                    "Elle est permise en todo, en needs_info ou avec le badge Échec."
                )
            merged: dict[str, Any] = {
                "role": card.role,
                "title": card.title,
                "description": card.description,
                "params": card.params.model_dump(),
                "workflow_override": card.workflow_override,
                "max_budget_usd": card.max_budget_usd,
            }
            for name, value in changes.items():
                if name == "params" and isinstance(value, Mapping):
                    merged["params"] = {**merged["params"], **value}
                else:
                    merged[name] = value
            try:
                new = NewCard.model_validate(merged)
            except ValidationError as error:
                raise InvalidInput(_describe(error)) from None
            updated = card.model_copy(
                update={
                    "title": new.title,
                    "description": new.description,
                    "params": new.params,
                    "workflow_override": new.workflow_override,
                    "max_budget_usd": new.max_budget_usd,
                    "updated_at": self._clock(),
                }
            )
            tx.save_card(updated)
            return updated

    def move_card(self, actor: str, card_id: int, status: str) -> Card:
        """Déplace selon la machine à états ; le 3e rejet pose l'Échec `too_many_rejections`."""
        parse_actor(actor)
        _check_filter("status", status, _STATUSES)
        with self._store.transaction(write=True) as tx:
            card = tx.get_card(card_id)
            if card is None:
                raise CardNotFound(f"Carte inconnue : {card_id}.")
            run = tx.running_run(card_id)
            if run is not None:
                raise CardLocked(f"Carte verrouillée par l'exécution n° {run.id}.")
            allowed = _ACKNOWLEDGE if card.failed else _TRANSITIONS[card.status]
            if status not in allowed:
                possible = ", ".join(allowed) if allowed else "aucune (statut final)"
                raise TransitionRefused(
                    f"Déplacement refusé : de {card.status} vers {status}. "
                    f"Transitions possibles : {possible}."
                )
            changes: dict[str, Any] = {"status": status, "updated_at": self._clock()}
            changes["stage"] = None
            if status == "in_progress":
                changes["stage"] = "work" if card.status == "in_review" and not card.failed else "triage"
            if card.failed:
                changes.update(failed=False, failure_reason=None, revision_count=0)
            elif card.status == "in_review" and status == "in_progress":
                count = card.revision_count + 1
                changes["revision_count"] = count
                if count >= _MAX_REJECTIONS:
                    changes.update(failed=True, failure_reason="too_many_rejections")
            moved = card.model_copy(update=changes)
            tx.save_card(moved)
            return moved

    def add_comment(self, actor: str, card_id: int, body: str) -> Comment:
        """Ajoute un commentaire dont l'auteur est `actor` ; permis même sur une carte verrouillée."""
        author = parse_actor(actor)
        text = body.strip()
        if not text or len(text) > _MAX_COMMENT:
            raise InvalidInput(
                f"Commentaire invalide : de 1 à {_MAX_COMMENT} caractères "
                f"après retrait des espaces ({len(text)} reçus)."
            )
        with self._store.transaction(write=True) as tx:
            if tx.get_card(card_id) is None:
                raise CardNotFound(f"Carte inconnue : {card_id}.")
            return tx.insert_comment(card_id, author, text, self._clock())

    def start_run(self, actor: str, card_id: int, kind: str) -> Run:
        """Ouvre une exécution `running` ; `CardLocked` si une autre tourne, `CardFailed` si Échec."""
        parse_actor(actor)
        if kind not in _RUN_KINDS:
            raise InvalidInput(
                f"Type d'exécution (kind) invalide : {_clip(kind)!r}. Valeurs permises : "
                f"{', '.join(_RUN_KINDS)}."
            )
        with self._store.transaction(write=True) as tx:
            card = tx.get_card(card_id)
            if card is None:
                raise CardNotFound(f"Carte inconnue : {card_id}.")
            running = tx.running_run(card_id)
            if running is not None:
                raise CardLocked(f"Carte verrouillée par l'exécution n° {running.id}.")
            if card.failed:
                raise CardFailed(
                    f"Ouverture refusée : la carte est en Échec ({card.failure_reason}). "
                    "Acquittez l'Échec en déplaçant la carte vers todo ou in_progress."
                )
            return tx.insert_run(card_id, kind, self._clock())  # type: ignore[arg-type]

    def finish_run(
        self,
        actor: str,
        run_id: int,
        *,
        status: str,
        cost_usd: float,
        duration_ms: int,
        session_id: str | None = None,
    ) -> Run:
        """Clôture l'exécution, lève le verrou ; un statut d'échec pose le badge correspondant."""
        parse_actor(actor)
        if status not in _FINAL_RUN_STATUSES:
            raise InvalidInput(
                f"Statut de clôture invalide : {_clip(status)!r}. "
                f"Valeurs permises : {', '.join(_FINAL_RUN_STATUSES)}."
            )
        cost_error = (
            f"Coût invalide : {_clip(cost_usd)!r}. Un nombre de 0 à {_MAX_COST_USD} est attendu."
        )
        if isinstance(cost_usd, bool) or not isinstance(cost_usd, int | float):
            raise InvalidInput(
                f"Coût invalide : {_clip(cost_usd)!r}. Un nombre positif ou nul est attendu."
            )
        if (isinstance(cost_usd, float) and not math.isfinite(cost_usd)) or cost_usd < 0:
            raise InvalidInput(
                f"Coût invalide : {_clip(cost_usd)!r}. Un nombre positif ou nul est attendu."
            )
        if cost_usd > _MAX_COST_USD:
            raise InvalidInput(cost_error)
        if isinstance(duration_ms, bool) or not isinstance(duration_ms, int) or duration_ms < 0:
            raise InvalidInput(
                f"Durée invalide : {_clip(duration_ms)!r}. Un entier positif ou nul est attendu."
            )
        if duration_ms > _MAX_DURATION_MS:
            raise InvalidInput(
                f"Durée invalide : {_clip(duration_ms)!r}. Un entier de 0 à {_MAX_DURATION_MS} ms "
                "(7 jours) est attendu."
            )
        if session_id is not None and (
            not isinstance(session_id, str) or len(session_id) > _MAX_SESSION_ID_LENGTH
        ):
            raise InvalidInput(
                f"Identifiant de session invalide : {_MAX_SESSION_ID_LENGTH} caractères au plus."
            )
        with self._store.transaction(write=True) as tx:
            run = tx.get_run(run_id)
            if run is None:
                raise RunNotFound(f"Exécution inconnue : {run_id}.")
            if run.status != "running":
                raise RunNotRunning(f"Exécution {run_id} déjà clôturée (statut {run.status}).")
            now = self._clock()
            done = run.model_copy(
                update={
                    "status": status,
                    "cost_usd": cost_usd,
                    "duration_ms": duration_ms,
                    "session_id": session_id,
                    "ended_at": now,
                }
            )
            tx.save_run(done)
            reason = _FAILURE_OF_RUN.get(status)
            if reason is not None:
                self._mark_failed(tx, run.card_id, reason, now)
            return done

    def recover_interrupted_runs(self, actor: str) -> list[Run]:
        """Passe chaque exécution `running` en `failed`, badge `interrupted` ; idempotent."""
        parse_actor(actor)
        recovered: list[Run] = []
        with self._store.transaction(write=True) as tx:
            now = self._clock()
            for run in tx.running_runs():
                if run.started_at is None:
                    elapsed = 0
                else:
                    elapsed = int((now - run.started_at).total_seconds() * 1000)
                done = run.model_copy(
                    update={
                        "status": "failed",
                        "cost_usd": 0.0,
                        "duration_ms": max(elapsed, 0),
                        "ended_at": now,
                    }
                )
                tx.save_run(done)
                self._mark_failed(tx, run.card_id, "interrupted", now)
                recovered.append(done)
        return recovered

    @staticmethod
    def _mark_failed(tx: Transaction, card_id: int, reason: str, now: datetime) -> None:
        card = tx.get_card(card_id)
        if card is not None:
            tx.save_card(
                card.model_copy(update={"failed": True, "failure_reason": reason, "updated_at": now})
            )

    def close(self) -> None:
        """Ferme le stockage."""
        self._store.close()
