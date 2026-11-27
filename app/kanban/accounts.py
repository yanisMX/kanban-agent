"""Cœur pur des comptes : l'administrateur, puis (tickets suivants) invitations et sessions.

Ticket 00 : la lecture du compte administrateur et la normalisation des adresses.
Interface complète : section « Interfaces » de docs/features/comptes/architecture.md.
"""

from __future__ import annotations

from collections.abc import Callable
from datetime import datetime
from typing import TYPE_CHECKING

from app.kanban.errors import InvalidInput
from app.kanban.model import Account

if TYPE_CHECKING:
    from app.kanban.board import Store

_FORBIDDEN_CHARS = frozenset('<>,;:"()[]\\')


def normalize_email(value: object) -> str:
    """Adresse normalisée (sans espaces autour, en minuscules) ; `InvalidInput` si elle est invalide.

    Le message ne cite jamais la valeur reçue.
    """
    invalid = InvalidInput("Adresse e-mail invalide.")
    if not isinstance(value, str):
        raise invalid
    email = value.strip().lower()
    if not 3 <= len(email) <= 254 or email.count("@") != 1:
        raise invalid
    local, domain = email.split("@")
    if not local or not domain or "." not in domain:
        raise invalid
    if any(char.isspace() or not char.isprintable() or char in _FORBIDDEN_CHARS for char in email):
        raise invalid
    return email


class Accounts:
    """Règles de comptes, sur le même magasin et la même horloge que le tableau."""

    def __init__(self, store: Store, clock: Callable[[], datetime]) -> None:
        self._store = store
        self._clock = clock

    def admin(self) -> Account:
        """Rend l'unique compte `admin`."""
        with self._store.transaction(write=False) as tx:
            return tx.admin_account()
