"""Cœur pur des comptes : l'administrateur, puis (tickets suivants) invitations et sessions.

Squelette du ticket 00 : seule la lecture du compte administrateur existe.
Interface complète : section « Interfaces » de docs/features/comptes/architecture.md.
"""

from __future__ import annotations

from typing import Any


class Accounts:
    """Règles de comptes, sur le même magasin et la même horloge que le tableau."""

    def __init__(self, store: Any, clock: Any) -> None: ...

    def admin(self) -> Any:
        """Rend l'unique compte `admin`."""
        raise NotImplementedError
