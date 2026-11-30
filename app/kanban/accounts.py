"""Cœur pur des comptes : l'administrateur, puis (tickets suivants) invitations et sessions.

Ticket 00 : la lecture du compte administrateur et la normalisation des adresses.
Interface complète : section « Interfaces » de docs/features/comptes/architecture.md.
"""

from __future__ import annotations

import hashlib
import math
from collections.abc import Callable, Mapping
from datetime import UTC, datetime, timedelta
from typing import TYPE_CHECKING, Any, Final

from app.kanban.errors import (
    AccessDenied,
    AccountConflict,
    AccountNotFound,
    AdminOnly,
    IdentityRefused,
    InvalidInput,
    InvitationNotFound,
)
from app.kanban.model import (
    Account,
    AccountRole,
    AccountView,
    BillingSource,
    BudgetSettings,
    Invitation,
    Spending,
    VerifiedIdentity,
)

if TYPE_CHECKING:
    from app.kanban.board import Store, Transaction

SESSION_IDLE: Final = timedelta(days=7)
SESSION_MAX: Final = timedelta(days=30)
LAST_SEEN_STEP: Final = timedelta(hours=1)
ACCESS_DENIED_MESSAGE: Final = "Accès sur invitation."
DEFAULT_MEMBER_BUDGET_USD: Final = 1.0
MAX_BUDGET_USD: Final = 1_000.0
_MAX_SECRET = 100

_FORBIDDEN_CHARS = frozenset('<>,;:"()[]\\')


def normalize_email(value: object) -> str:
    """Adresse normalisée (sans espaces autour, en minuscules) ; `InvalidInput` si elle est invalide.

    Le message ne cite jamais la valeur reçue.
    """
    invalid = InvalidInput("Adresse e-mail invalide.")
    if not isinstance(value, str) or not value.isascii():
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


def billing_source(role: AccountRole) -> BillingSource:
    """Source de facturation d'un rôle : abonnement pour l'administrateur, clé API pour un proche.

    Règle unique ; aucun repli d'une source sur l'autre.
    """
    return "subscription" if role == "admin" else "api_key"


class Accounts:
    """Règles de comptes, sur le même magasin et la même horloge que le tableau."""

    def __init__(self, store: Store, clock: Callable[[], datetime]) -> None:
        self._store = store
        self._clock = clock

    def admin(self) -> Account:
        """Rend l'unique compte `admin`."""
        with self._store.transaction(write=False) as tx:
            return tx.admin_account()

    def spending(self, account_id: int) -> Spending:
        """Dépense du jour UTC du compte (cartes supprimées comprises), son plafond et sa source."""
        with self._store.transaction(write=False) as tx:
            account = tx.get_account(account_id)
            if account is None:
                raise AccountNotFound("Compte inconnu.")
            spent = tx.spent_by_owner(_midnight(self._clock())).get(account.id, 0.0)
            return Spending(
                spent_usd=spent,
                daily_budget_usd=account.daily_budget_usd,
                source=billing_source(account.role),
            )

    def sign_in(self, identity: VerifiedIdentity, session_secret: str) -> Account:
        """Ouvre une session ; `IdentityRefused` ou `AccessDenied` sans rien écrire.

        L'`uid` connu fait foi ; l'administrateur pas encore lié se lie par son adresse ;
        une adresse invitée et vérifiée crée un compte `member` et consomme l'invitation.
        """
        if not identity.email_verified:
            raise IdentityRefused("Adresse non vérifiée.")
        email = normalize_email(identity.email)
        now = self._clock()
        with self._store.transaction(write=True) as tx:
            account = tx.account_by_uid(identity.uid)
            if account is None:
                account = tx.account_by_email(email)
                if account is None:
                    invitation = tx.invitation_by_email(email)
                    if invitation is None or invitation.consumed_at is not None:
                        raise AccessDenied(ACCESS_DENIED_MESSAGE)
                    account = tx.insert_account(email, identity.uid, DEFAULT_MEMBER_BUDGET_USD, now)
                    tx.consume_invitation(invitation.id, now)
                elif account.uid is not None:
                    raise AccessDenied(ACCESS_DENIED_MESSAGE)
                else:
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

    def list_accounts(self, caller: int) -> list[AccountView]:
        with self._store.transaction(write=False) as tx:
            _require_admin(tx, caller)
            spent = tx.spent_by_owner(_midnight(self._clock()))
            return [
                AccountView(**a.model_dump(), spent_today_usd=spent.get(a.id, 0.0))
                for a in tx.list_accounts()
            ]

    def update_account(self, caller: int, account_id: int, changes: Mapping[str, Any]) -> AccountView:
        """Change le statut ou le plafond ; désactiver supprime les sessions dans la même transaction."""
        with self._store.transaction(write=True) as tx:
            _require_admin(tx, caller)
            if not changes:
                raise InvalidInput("Aucune modification demandée.")
            if set(changes) - {"status", "daily_budget_usd"}:
                raise InvalidInput("Champ non modifiable.")
            if "status" in changes and changes["status"] not in ("active", "disabled"):
                raise InvalidInput("Statut invalide : active ou disabled.")
            if "daily_budget_usd" in changes:
                _check_budget(changes["daily_budget_usd"])
            account = tx.get_account(account_id)
            if account is None:
                raise AccountNotFound("Compte inconnu.")
            if changes.get("status") == "disabled" and account.id == caller:
                raise AccountConflict("Un administrateur ne peut pas désactiver son propre compte.")
            update = dict(changes)
            if "daily_budget_usd" in update:
                update["daily_budget_usd"] = float(update["daily_budget_usd"])
            updated = account.model_copy(update=update)
            tx.save_account(updated)
            if updated.status == "disabled":
                tx.delete_sessions_of(account.id)
            spent = tx.spent_by_owner(_midnight(self._clock()))
            return AccountView(**updated.model_dump(), spent_today_usd=spent.get(account.id, 0.0))

    def list_invitations(self, caller: int) -> list[Invitation]:
        with self._store.transaction(write=False) as tx:
            _require_admin(tx, caller)
            return tx.list_invitations()

    def invite(self, caller: int, email: object) -> Invitation:
        address = normalize_email(email)
        with self._store.transaction(write=True) as tx:
            _require_admin(tx, caller)
            if tx.invitation_by_email(address) is not None or tx.account_by_email(address) is not None:
                raise AccountConflict("Cette adresse est déjà invitée ou liée à un compte.")
            return tx.insert_invitation(address, caller, self._clock())

    def revoke_invitation(self, caller: int, invitation_id: int) -> None:
        with self._store.transaction(write=True) as tx:
            _require_admin(tx, caller)
            invitation = tx.get_invitation(invitation_id)
            if invitation is None:
                raise InvitationNotFound("Invitation inconnue.")
            if invitation.consumed_at is not None:
                raise AccountConflict("Cette invitation est déjà utilisée.")
            tx.delete_invitation(invitation.id)

    def settings(self, caller: int) -> BudgetSettings:
        with self._store.transaction(write=False) as tx:
            _require_admin(tx, caller)
            return tx.get_settings()

    def update_settings(self, caller: int, changes: Mapping[str, Any]) -> BudgetSettings:
        with self._store.transaction(write=True) as tx:
            _require_admin(tx, caller)
            if not changes:
                raise InvalidInput("Aucune modification demandée.")
            if set(changes) - {"api_key_daily_budget_usd"}:
                raise InvalidInput("Champ non modifiable.")
            value = changes["api_key_daily_budget_usd"]
            _check_budget(value)
            settings = BudgetSettings(api_key_daily_budget_usd=float(value))
            tx.save_settings(settings)
            return settings

    def purge_expired_sessions(self) -> int:
        """Supprime les sessions expirées ; rend leur nombre."""
        now = self._clock()
        with self._store.transaction(write=True) as tx:
            return tx.delete_expired_sessions(now - SESSION_IDLE, now - SESSION_MAX)


def _digest(session_secret: str) -> str:
    return hashlib.sha256(session_secret.encode()).hexdigest()


def _require_admin(tx: Transaction, caller: int) -> None:
    account = tx.get_account(caller)
    if account is None or account.role != "admin" or account.status != "active":
        raise AdminOnly("Réservé à l'administrateur.")


def _check_budget(value: object) -> None:
    if isinstance(value, bool) or not isinstance(value, int | float):
        raise InvalidInput("Le plafond doit être un nombre.")
    if isinstance(value, float) and not math.isfinite(value):
        raise InvalidInput("Le plafond doit être fini, de 0 à 1 000 $.")
    if not 0 <= value <= MAX_BUDGET_USD:
        raise InvalidInput("Le plafond doit être fini, de 0 à 1 000 $.")


def _midnight(now: datetime) -> datetime:
    return now.astimezone(UTC).replace(hour=0, minute=0, second=0, microsecond=0)
