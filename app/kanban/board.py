"""Cœur du tableau : `Board` porte toutes les règles (validation, machine à états, corrections,
Échec, verrou d'exécution, acteur de chaque action).

Module pur : il voit le stockage à travers le port `Store` / `Transaction`, jamais `sqlite3`.
Interface complète : section « Interfaces » de docs/features/kanban-etape-1-mcp/architecture.md.
"""

from __future__ import annotations

from collections.abc import Mapping
from contextlib import AbstractContextManager
from datetime import datetime
from typing import Any, Protocol

from app.kanban.model import (
    Actor,
    Card,
    CardDetail,
    CardDraft,
    Comment,
    Role,
    Run,
    RunKind,
    Status,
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
    raise NotImplementedError


class Board:
    """Le tableau. Chaque opération reçoit l'acteur en premier argument et le vérifie.

    Ordre des contrôles : acteur → forme (`InvalidInput`) → existence (`CardNotFound`,
    `RunNotFound`) → verrou (`CardLocked`) → règle (`TransitionRefused`, `EditRefused`,
    `CardFailed`, `RunNotRunning`). Un refus n'écrit rien.
    """

    def __init__(self, store: Store) -> None:
        raise NotImplementedError

    def create_card(self, actor: str, data: Mapping[str, Any]) -> Card:
        """Valide `data` contre `NewCard` ; carte en `todo`, sans Échec, `revision_count = 0`."""
        raise NotImplementedError

    def list_cards(
        self, actor: str, *, status: str | None = None, role: str | None = None
    ) -> list[Card]:
        """Cartes par `id` croissant ; filtres combinables ; filtre hors liste → `InvalidInput`."""
        raise NotImplementedError

    def get_card(self, actor: str, card_id: int) -> CardDetail:
        """La carte et ses commentaires dans l'ordre chronologique."""
        raise NotImplementedError

    def update_card(self, actor: str, card_id: int, changes: Mapping[str, Any]) -> Card:
        """Modifie les champs éditables ; `params` fusionné champ à champ puis revalidé.

        Permis hors verrou, et en `todo`, en `needs_info` ou avec le badge Échec.
        """
        raise NotImplementedError

    def move_card(self, actor: str, card_id: int, status: str) -> Card:
        """Déplace selon la machine à états ; le 3e rejet pose l'Échec `too_many_rejections`."""
        raise NotImplementedError

    def add_comment(self, actor: str, card_id: int, body: str) -> Comment:
        """Ajoute un commentaire dont l'auteur est `actor` ; permis même sur une carte verrouillée."""
        raise NotImplementedError

    def start_run(self, actor: str, card_id: int, kind: str) -> Run:
        """Ouvre une exécution `running` ; `CardLocked` si une autre tourne, `CardFailed` si Échec."""
        raise NotImplementedError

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
        raise NotImplementedError

    def recover_interrupted_runs(self, actor: str) -> list[Run]:
        """Passe chaque exécution `running` en `failed`, badge `interrupted` ; idempotent."""
        raise NotImplementedError

    def close(self) -> None:
        """Ferme le stockage."""
        raise NotImplementedError
