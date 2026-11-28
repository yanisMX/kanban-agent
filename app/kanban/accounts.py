"""Cœur pur des comptes : l'administrateur, puis (tickets suivants) invitations et sessions.

Ticket 00 : la lecture du compte administrateur et la normalisation des adresses.
Interface complète : section « Interfaces » de docs/features/comptes/architecture.md.
"""

from __future__ import annotations

import hashlib
from collections.abc import Callable
from datetime import datetime, timedelta
from typing import TYPE_CHECKING, Final

from app.kanban.errors import AccessDenied, IdentityRefused, InvalidInput
from app.kanban.model import Account, VerifiedIdentity

if TYPE_CHECKING:
    from app.kanban.board import Store

SESSION_IDLE: Final = timedelta(days=7)
SESSION_MAX: Final = timedelta(days=30)
LAST_SEEN_STEP: Final = timedelta(hours=1)
ACCESS_DENIED_MESSAGE: Final = "Accès sur invitation."
_MAX_SECRET = 100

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

    def sign_in(self, identity: VerifiedIdentity, session_secret: str) -> Account:
        """Ouvre une session ; `IdentityRefused` ou `AccessDenied` sans rien écrire.

        Ticket 03 : l'`uid` connu fait foi ; l'administrateur pas encore lié se lie par son adresse.
        Les invitations (création d'un proche) arrivent au ticket 04.
        """
        if not identity.email_verified:
            raise IdentityRefused("Adresse non vérifiée.")
        email = normalize_email(identity.email)
        now = self._clock()
        with self._store.transaction(write=True) as tx:
            account = tx.account_by_uid(identity.uid)
            if account is None:
                account = tx.account_by_email(email)
                if account is None or account.uid is not None:
                    raise AccessDenied(ACCESS_DENIED_MESSAGE)
                account = account.model_copy(update={"uid": identity.uid})
            if account.status != "active":
                raise AccessDenied(ACCESS_DENIED_MESSAGE)
            account = account.model_copy(update={"last_login_at": now})
            tx.save_account(account)
            tx.insert_session(_digest(session_secret), account.id, now)
            return account

    def session_account(self, session_secret: str) -> Account | None:
        """Compte d'une session valide, ou `None` (absente, inconnue, expirée, compte désactivé)."""
        if not session_secret or len(session_secret) > _MAX_SECRET:
            return None
        digest = _digest(session_secret)
        now = self._clock()
        with self._store.transaction(write=False) as tx:
            found = tx.get_session(digest)
        if found is None:
            return None
        account, created_at, last_seen_at = found
        if now - last_seen_at > SESSION_IDLE or now - created_at > SESSION_MAX:
            with self._store.transaction(write=True) as tx:
                tx.delete_session(digest)
            return None
        if account.status != "active":
            return None
        if now - last_seen_at > LAST_SEEN_STEP:
            with self._store.transaction(write=True) as tx:
                tx.touch_session(digest, now)
        return account

    def sign_out(self, session_secret: str) -> None:
        """Supprime la session ; inconnue : rien."""
        with self._store.transaction(write=True) as tx:
            tx.delete_session(_digest(session_secret))

    def purge_expired_sessions(self) -> int:
        """Supprime les sessions expirées ; rend leur nombre."""
        now = self._clock()
        with self._store.transaction(write=True) as tx:
            return tx.delete_expired_sessions(now - SESSION_IDLE, now - SESSION_MAX)


def _digest(session_secret: str) -> str:
    return hashlib.sha256(session_secret.encode()).hexdigest()
