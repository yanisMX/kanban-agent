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

from pydantic import BaseModel, ValidationError

from app.kanban.accounts import Accounts
from app.kanban.errors import (
    ActorNotAllowed,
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
    MAX_RETOUCHES,
    Account,
    Actor,
    BudgetSettings,
    Candidate,
    Card,
    CardDetail,
    CardDraft,
    CardRuns,
    Comment,
    Depth,
    Invitation,
    NewCard,
    OutputFormat,
    ReportParams,
    Role,
    Run,
    RunKind,
    RunOutcome,
    Schedule,
    Status,
    TaskType,
)

_ACTORS: tuple[str, ...] = get_args(Actor)
_STATUSES: tuple[str, ...] = get_args(Status)
_ROLES: tuple[str, ...] = get_args(Role)

_RUN_KINDS: tuple[str, ...] = get_args(RunKind)
_MAX_SESSION_ID_LENGTH = 200
_OUTCOMES: tuple[str, ...] = get_args(RunOutcome)
_FINAL_RUN_STATUSES: tuple[str, ...] = (
    "success",
    "failed",
    "budget_exceeded",
    "max_turns",
    "timeout",
    "cancelled",
    "rate_limited",
)
_FAILURE_OF_RUN: dict[str, str] = {
    "failed": "error",
    "budget_exceeded": "budget_exceeded",
    "max_turns": "max_turns",
    "timeout": "timeout",
}
_OUTCOME_ACTOR: dict[str, str] = {
    "ready": "triage",
    "needs_info": "triage",
    "delivered": "worker",
    "satisfied": "reviewer",
    "needs_fixes": "reviewer",
}
_OUTCOME_KIND: dict[str, str] = {
    "ready": "triage",
    "needs_info": "triage",
    "delivered": "work",
    "satisfied": "review",
    "needs_fixes": "review",
}
_INTERRUPTED_REVIEW = (
    "Relecture interrompue : le serveur a redémarré pendant la relecture ; le livrable n'a pas été relu."
)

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

    def find_cards(self, status: Status | None, role: Role | None, owner: int) -> list[Card]:
        """Cartes non supprimées du compte `owner`, par `id`."""
        ...

    def insert_card(self, draft: CardDraft) -> Card: ...

    def admin_account(self) -> Account: ...

    def account_by_uid(self, uid: str) -> Account | None: ...

    def account_by_email(self, email: str) -> Account | None: ...

    def save_account(self, account: Account) -> None: ...

    def get_account(self, account_id: int) -> Account | None: ...

    def insert_account(self, email: str, uid: str, budget_usd: float, at: datetime) -> Account:
        """Crée un compte `member` actif."""
        ...

    def list_accounts(self) -> list[Account]: ...

    def spent_by_owner(self, since: datetime) -> dict[int, float]:
        """Dépense par propriétaire depuis `since`, cartes supprimées comprises."""
        ...

    def invitation_by_email(self, email: str) -> Invitation | None: ...

    def get_invitation(self, invitation_id: int) -> Invitation | None: ...

    def list_invitations(self) -> list[Invitation]: ...

    def insert_invitation(self, email: str, invited_by: int, at: datetime) -> Invitation: ...

    def consume_invitation(self, invitation_id: int, at: datetime) -> None: ...

    def delete_invitation(self, invitation_id: int) -> None: ...

    def delete_sessions_of(self, account_id: int) -> None: ...

    def get_settings(self) -> BudgetSettings: ...

    def save_settings(self, settings: BudgetSettings) -> None: ...

    def insert_session(self, digest: str, account_id: int, at: datetime) -> None: ...

    def get_session(self, digest: str) -> tuple[Account, datetime, datetime] | None:
        """Compte, `created_at` et `last_seen_at` de la session de cette empreinte."""
        ...

    def touch_session(self, digest: str, at: datetime) -> None: ...

    def delete_session(self, digest: str) -> None: ...

    def delete_expired_sessions(self, idle_before: datetime, created_before: datetime) -> int: ...

    def save_card(self, card: Card) -> None: ...

    def comments_of(self, card_id: int) -> list[Comment]: ...

    def runs_of(self, card_id: int) -> list[Run]: ...

    def insert_comment(self, card_id: int, author: Actor, body: str, at: datetime) -> Comment: ...

    def get_run(self, run_id: int) -> Run | None: ...

    def running_run(self, card_id: int) -> Run | None: ...

    def running_runs(self) -> list[Run]: ...

    def insert_run(
        self, card_id: int, kind: RunKind, at: datetime, budget_usd: float | None = None
    ) -> Run: ...

    def candidates(self, since: datetime) -> list[Candidate]: ...

    def api_key_spent_since(self, since: datetime) -> float: ...

    def cancelling_runs(self) -> list[Run]: ...

    def spent_since(self, since: datetime) -> float: ...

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


def _owner_id(tx: Transaction, owner: int | None) -> int:
    """Écart provisoire à Q1 : `None` désigne l'administrateur."""
    return tx.admin_account().id if owner is None else owner


def _owned(tx: Transaction, card_id: int, owner: int | None) -> Card:
    """La carte du compte `owner`, sinon `CardNotFound` : absente, supprimée ou d'un autre compte."""
    card = tx.get_card(card_id)
    if card is None or card.deleted_at is not None or card.owner_id != _owner_id(tx, owner):
        raise CardNotFound(f"Carte inconnue : {card_id}.")
    return card


class Board:
    """Le tableau. Chaque opération reçoit l'acteur en premier argument et le vérifie.

    Ordre des contrôles : acteur → forme (`InvalidInput`) → existence (`CardNotFound`,
    `RunNotFound`) → verrou (`CardLocked`) → règle (`TransitionRefused`, `EditRefused`,
    `CardFailed`, `RunNotRunning`). Un refus n'écrit rien.
    """

    def __init__(self, store: Store, clock: Callable[[], datetime] | None = None) -> None:
        self._store = store
        self._clock: Callable[[], datetime] = clock or (lambda: datetime.now(UTC))
        self._accounts = Accounts(store, self._clock)

    @property
    def accounts(self) -> Accounts:
        """Les règles de comptes, sur le même magasin et la même horloge."""
        return self._accounts

    def create_card(self, actor: str, data: Mapping[str, Any], *, owner: int | None = None) -> Card:
        """Valide `data` contre `NewCard` ; carte en `todo` du compte `owner`, sans Échec."""
        parse_actor(actor)
        try:
            new = NewCard.model_validate(dict(data))
        except ValidationError as error:
            raise InvalidInput(_describe(error)) from None
        now = self._clock()
        with self._store.transaction(write=True) as tx:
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
                owner_id=_owner_id(tx, owner),
            )
            return tx.insert_card(draft)

    def list_cards(
        self,
        actor: str,
        *,
        status: str | None = None,
        role: str | None = None,
        owner: Any = None,  # int | None ; `Any` : un test déplie `**dict[str, str]` de filtres
    ) -> list[Card]:
        """Cartes par `id` croissant ; filtres combinables ; filtre hors liste → `InvalidInput`."""
        parse_actor(actor)
        _check_filter("status", status, _STATUSES)
        _check_filter("role", role, _ROLES)
        with self._store.transaction(write=False) as tx:
            return tx.find_cards(status, role, _owner_id(tx, owner))  # type: ignore[arg-type]

    def get_card(self, actor: str, card_id: int, *, owner: int | None = None) -> CardDetail:
        """La carte et ses commentaires dans l'ordre chronologique."""
        parse_actor(actor)
        with self._store.transaction(write=False) as tx:
            card = _owned(tx, card_id, owner)
            comments = tx.comments_of(card_id)
        return CardDetail(**card.model_dump(), comments=comments)

    def update_card(
        self, actor: str, card_id: int, changes: Mapping[str, Any], *, owner: int | None = None
    ) -> Card:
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
            card = _owned(tx, card_id, owner)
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

    def move_card(self, actor: str, card_id: int, status: str, *, owner: int | None = None) -> Card:
        """Déplace selon la machine à états ; le 3e rejet pose l'Échec `too_many_rejections`."""
        parse_actor(actor)
        _check_filter("status", status, _STATUSES)
        if status == "done" and actor != "user":
            raise ActorNotAllowed("Seul l'acteur user passe une carte en done.")
        with self._store.transaction(write=True) as tx:
            card = _owned(tx, card_id, owner)
            run = tx.running_run(card_id)
            if run is not None:
                if actor == "user" and card.status == "in_progress" and status == "todo":
                    cancelled = card.model_copy(
                        update={"status": "todo", "stage": None, "updated_at": self._clock()}
                    )
                    tx.save_card(cancelled)
                    tx.save_run(run.model_copy(update={"cancel_requested": True}))
                    return cancelled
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
                changes["retouch_count"] = 0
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
        """Commentaire sur une carte de l'administrateur (provisoire, voir `add_comment_for`)."""
        return self.add_comment_for(actor, card_id, body, owner=None)

    def add_comment_for(self, actor: str, card_id: int, body: str, *, owner: int | None) -> Comment:
        """Ajoute un commentaire dont l'auteur est `actor` ; permis même sur une carte verrouillée."""
        author = parse_actor(actor)
        text = body.strip()
        if not text or len(text) > _MAX_COMMENT:
            raise InvalidInput(
                f"Commentaire invalide : de 1 à {_MAX_COMMENT} caractères "
                f"après retrait des espaces ({len(text)} reçus)."
            )
        with self._store.transaction(write=True) as tx:
            _owned(tx, card_id, owner)
            return tx.insert_comment(card_id, author, text, self._clock())

    def list_runs(self, actor: str, card_id: int, *, owner: int | None = None) -> CardRuns:
        """Exécutions de la carte et coût total des exécutions closes."""
        parse_actor(actor)
        with self._store.transaction(write=False) as tx:
            _owned(tx, card_id, owner)
            runs = tx.runs_of(card_id)
        total = sum(r.cost_usd or 0.0 for r in runs if r.status != "running")
        return CardRuns(runs=runs, total_cost_usd=total)

    def delete_card(self, actor: str, card_id: int, *, owner: int | None = None) -> Card:
        """Suppression logique de la carte du compte `owner` ; `CardLocked` pendant une exécution."""
        if parse_actor(actor) != "user":
            raise ActorNotAllowed("Seul l'acteur user supprime une carte.")
        with self._store.transaction(write=True) as tx:
            card = _owned(tx, card_id, owner)
            run = tx.running_run(card_id)
            if run is not None:
                raise CardLocked(f"Carte verrouillée par l'exécution n° {run.id}.")
            now = self._clock()
            deleted = card.model_copy(update={"deleted_at": now, "updated_at": now})
            tx.save_card(deleted)
            return deleted

    def start_run(self, actor: str, card_id: int, kind: str, *, budget_usd: float | None = None) -> Run:
        """Ouvre une exécution `running` ; `CardLocked` si une autre tourne, `CardFailed` si Échec.

        `budget_usd`, s'il est donné, est un nombre fini de 0 (exclu) à 1 000, enregistré.
        """
        parse_actor(actor)
        if kind not in _RUN_KINDS:
            raise InvalidInput(
                f"Type d'exécution (kind) invalide : {_clip(kind)!r}. Valeurs permises : "
                f"{', '.join(_RUN_KINDS)}."
            )
        if budget_usd is not None and (
            isinstance(budget_usd, bool)
            or not isinstance(budget_usd, int | float)
            or (isinstance(budget_usd, float) and not math.isfinite(budget_usd))
            or budget_usd <= 0
            or budget_usd > _MAX_COST_USD
        ):
            raise InvalidInput(
                f"Budget invalide : {_clip(budget_usd)!r}. Un nombre de plus de 0 à {_MAX_COST_USD} "
                "est attendu."
            )
        with self._store.transaction(write=True) as tx:
            card = tx.get_card(card_id)
            if card is None or card.deleted_at is not None:
                raise CardNotFound(f"Carte inconnue : {card_id}.")
            running = tx.running_run(card_id)
            if running is not None:
                raise CardLocked(f"Carte verrouillée par l'exécution n° {running.id}.")
            if card.failed:
                raise CardFailed(
                    f"Ouverture refusée : la carte est en Échec ({card.failure_reason}). "
                    "Acquittez l'Échec en déplaçant la carte vers todo ou in_progress."
                )
            return tx.insert_run(card_id, kind, self._clock(), budget_usd)  # type: ignore[arg-type]

    def finish_run(
        self,
        actor: str,
        run_id: int,
        *,
        status: str,
        cost_usd: float,
        duration_ms: int,
        session_id: str | None = None,
        cost_estimated: bool = False,
        outcome: str | None = None,
        comment: str | None = None,
    ) -> Run:
        """Clôture l'exécution, lève le verrou ; un statut d'échec pose le badge correspondant.

        `outcome` (`ready`, `needs_info`, `delivered`) exige `status == "success"` et le bon acteur ;
        `comment` est ajouté sous `actor`. Si l'annulation a été demandée, la clôture devient
        `cancelled`, sans badge, issue ni commentaire.
        """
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
        if not isinstance(cost_estimated, bool):
            raise InvalidInput("Coût estimé invalide : un booléen est attendu.")
        text: str | None = None
        if comment is not None:
            text = comment.strip() if isinstance(comment, str) else ""
            if not text or len(text) > _MAX_COMMENT:
                raise InvalidInput(
                    f"Commentaire invalide : de 1 à {_MAX_COMMENT} caractères après retrait des espaces."
                )
        if outcome is not None:
            if outcome not in _OUTCOMES:
                raise InvalidInput(
                    f"Issue invalide : {_clip(outcome)!r}. Valeurs permises : {', '.join(_OUTCOMES)}."
                )
            if status != "success":
                raise InvalidInput("Une issue exige le statut de clôture success.")
            if outcome not in ("ready", "satisfied") and text is None:
                raise InvalidInput(f"L'issue {outcome} exige un commentaire.")
            if actor != _OUTCOME_ACTOR[outcome]:
                raise ActorNotAllowed(
                    f"L'issue {outcome} est réservée à l'acteur {_OUTCOME_ACTOR[outcome]}."
                )
        with self._store.transaction(write=True) as tx:
            run = tx.get_run(run_id)
            if run is None:
                raise RunNotFound(f"Exécution inconnue : {run_id}.")
            if run.status != "running":
                raise RunNotRunning(f"Exécution {run_id} déjà clôturée (statut {run.status}).")
            if outcome is not None and run.kind != _OUTCOME_KIND[outcome]:
                raise InvalidInput(
                    f"L'issue {outcome} exige une exécution de type {_OUTCOME_KIND[outcome]}."
                )
            now = self._clock()
            downgraded = run.cancel_requested and status != "cancelled"
            final = "cancelled" if downgraded else status
            done = run.model_copy(
                update={
                    "status": final,
                    "cost_usd": cost_usd,
                    "duration_ms": duration_ms,
                    "session_id": session_id,
                    "ended_at": now,
                    "cost_estimated": cost_estimated,
                }
            )
            tx.save_run(done)
            if downgraded:
                return done
            reason = _FAILURE_OF_RUN.get(final)
            if reason is not None and run.kind == "review":
                # le juge en échec ne pose aucun badge : la carte passe « En revue »
                judged = tx.get_card(run.card_id)
                if judged is not None and judged.status == "in_progress":
                    tx.save_card(
                        judged.model_copy(
                            update={"status": "in_review", "stage": None, "updated_at": now}
                        )
                    )
            elif reason is not None:
                self._mark_failed(tx, run.card_id, reason, now)
            if outcome is not None:
                card = tx.get_card(run.card_id)
                if card is not None:
                    update: dict[str, Any] = {"updated_at": now}
                    if outcome == "ready":
                        update["stage"] = "work"
                    elif outcome == "delivered":
                        update["stage"] = "review"
                    elif outcome == "needs_fixes" and card.retouch_count < MAX_RETOUCHES:
                        update.update(stage="work", retouch_count=card.retouch_count + 1)
                    else:
                        update.update(
                            status="needs_info" if outcome == "needs_info" else "in_review",
                            stage=None,
                        )
                    tx.save_card(card.model_copy(update=update))
            if text is not None and tx.get_card(run.card_id) is not None:
                tx.insert_comment(run.card_id, parse_actor(actor), text, now)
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
                        "status": "cancelled" if run.cancel_requested else "failed",
                        "cost_usd": 0.0 if run.budget_usd is None else run.budget_usd,
                        "cost_estimated": run.budget_usd is not None,
                        "duration_ms": max(elapsed, 0),
                        "ended_at": now,
                    }
                )
                tx.save_run(done)
                if run.cancel_requested:
                    pass
                elif run.kind == "review":
                    card = tx.get_card(run.card_id)
                    if card is not None and card.status == "in_progress":
                        tx.save_card(
                            card.model_copy(
                                update={"status": "in_review", "stage": None, "updated_at": now}
                            )
                        )
                        tx.insert_comment(run.card_id, "reviewer", _INTERRUPTED_REVIEW, now)
                else:
                    self._mark_failed(tx, run.card_id, "interrupted", now)
                recovered.append(done)
        return recovered

    def schedule(self, actor: str, *, since: datetime) -> Schedule:
        """Vue de la file en une lecture : carte suivante, annulations, exécutions, dépense."""
        parse_actor(actor)
        with self._store.transaction(write=False) as tx:
            start = since.astimezone(UTC)
            return Schedule(
                candidates=tx.candidates(start),
                cancelling=tx.cancelling_runs(),
                running=tx.running_runs(),
                spent_usd=tx.spent_since(start),
                api_key_spent_usd=tx.api_key_spent_since(start),
                api_key_daily_budget_usd=tx.get_settings().api_key_daily_budget_usd,
            )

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


def meta() -> dict[str, Any]:
    """Listes fermées, transitions, acquittement et bornes du modèle, lues dans le cœur."""

    def limit(model: type[BaseModel], name: str) -> int:
        for item in model.model_fields[name].metadata:
            found = getattr(item, "max_length", None)
            if found is not None:
                return int(found)
        raise LookupError(name)

    def exclusive_minimum(model: type[BaseModel], name: str) -> float:
        for item in model.model_fields[name].metadata:
            found = getattr(item, "gt", None)
            if found is not None:
                return float(found)
        raise LookupError(name)

    return {
        "roles": list(_ROLES),
        "statuses": list(_STATUSES),
        "task_types": list(get_args(TaskType)),
        "depths": list(get_args(Depth)),
        "output_formats": list(get_args(OutputFormat)),
        "transitions": {status: list(targets) for status, targets in _TRANSITIONS.items()},
        "acknowledge": list(_ACKNOWLEDGE),
        "limits": {
            "title_max_length": limit(NewCard, "title"),
            "description_max_length": limit(NewCard, "description"),
            "comment_max_length": _MAX_COMMENT,
            "workflow_override_max_length": limit(NewCard, "workflow_override"),
            "subject_max_length": limit(ReportParams, "subject"),
            "goal_max_length": limit(ReportParams, "goal"),
            "audience_max_length": limit(ReportParams, "audience"),
            "max_budget_usd_exclusive_minimum": exclusive_minimum(NewCard, "max_budget_usd"),
        },
    }
