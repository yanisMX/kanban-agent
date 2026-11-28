"""Port d'identité (pur) : `IdentityVerifier` et ses erreurs (ticket 02)."""

from typing import Protocol

from app.kanban.model import VerifiedIdentity


class IdentityError(Exception):
    """Jeton invalide, quelle que soit la vérification qui échoue (401)."""


class IdentityUnavailable(Exception):
    """Clés publiques inaccessibles (503)."""


class IdentityVerifier(Protocol):
    async def verify(self, id_token: str) -> VerifiedIdentity: ...
