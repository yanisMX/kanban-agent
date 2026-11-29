"""Types du tableau : littéraux du domaine et modèles Pydantic des cartes, commentaires et exécutions.

Module pur : aucune entrée-sortie. Les contraintes de validation vivent dans les modèles ;
les règles (machine à états, verrou, Échec) vivent dans `board`.
"""

from __future__ import annotations

from datetime import datetime
from typing import Final, Literal, TypeAlias

from pydantic import BaseModel, ConfigDict, Field

Actor: TypeAlias = Literal["user", "triage", "worker", "reviewer"]
Role: TypeAlias = Literal["report"]
Status: TypeAlias = Literal["todo", "in_progress", "needs_info", "in_review", "done"]
FailureReason: TypeAlias = Literal[
    "error", "budget_exceeded", "max_turns", "timeout", "too_many_rejections", "interrupted"
]
RunKind: TypeAlias = Literal["triage", "work", "review"]
RunStatus: TypeAlias = Literal[
    "running",
    "success",
    "failed",
    "budget_exceeded",
    "max_turns",
    "timeout",
    "cancelled",
    "rate_limited",
]
Stage: TypeAlias = Literal["triage", "work", "review"]
RunOutcome: TypeAlias = Literal["ready", "needs_info", "delivered", "satisfied", "needs_fixes"]
TaskType: TypeAlias = Literal["create_report", "benchmark", "market_study", "case_study"]
Depth: TypeAlias = Literal["summary", "in_depth"]
OutputFormat: TypeAlias = Literal["md", "pdf", "docx"]

MAX_RETOUCHES: Final = 2  # retouches demandées par le juge dans un cycle « En cours »


class ReportParams(BaseModel):
    """Paramètres du rôle Rapport ; `subject`, `goal`, `audience` facultatifs (1 à 1 000 car.)."""

    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    task_type: TaskType
    subject: str | None = Field(default=None, min_length=1, max_length=1_000)
    goal: str | None = Field(default=None, min_length=1, max_length=1_000)
    audience: str | None = Field(default=None, min_length=1, max_length=1_000)
    depth: Depth = "summary"
    output_format: OutputFormat


class NewCard(BaseModel):
    """Forme d'entrée de `Board.create_card`, validée par le cœur."""

    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    role: Role
    title: str = Field(min_length=1, max_length=200)
    description: str = Field(min_length=1, max_length=10_000)
    params: ReportParams
    workflow_override: str | None = Field(default=None, min_length=1, max_length=10_000)
    max_budget_usd: float | None = Field(default=None, gt=0, allow_inf_nan=False, strict=True)


class CardDraft(BaseModel):
    """Carte prête à insérer : tous les champs de `Card` sauf `id`.

    Invariants : `failed` est vrai si et seulement si `failure_reason` n'est pas `None` ;
    `stage` (la phase : tri, réalisation ou relecture) n'est pas `None` si et seulement si
    `status == "in_progress"`. `retouch_count` compte les retouches du cycle « En cours », de 0 à
    `MAX_RETOUCHES` ; `revision_count` compte les rejets de l'utilisateur. Horodatages UTC avec fuseau.
    """

    role: Role
    title: str
    description: str
    status: Status
    failed: bool
    failure_reason: FailureReason | None
    revision_count: int
    workflow_override: str | None
    max_budget_usd: float | None
    params: ReportParams
    created_at: datetime
    updated_at: datetime
    stage: Stage | None = None
    retouch_count: int = 0
    owner_id: int = 0  # compte propriétaire ; posé par le tableau (ticket 00 : l'administrateur)
    deleted_at: datetime | None = None  # suppression logique (ticket 07)


AccountRole = Literal["admin", "member"]
AccountStatus = Literal["active", "disabled"]
BillingSource = Literal["subscription", "api_key"]


class Account(BaseModel):
    """Compte : une personne admise sur le service. `uid` reste `None` jusqu'à la première
    connexion de l'administrateur ; `email` est normalisée."""

    id: int
    uid: str | None
    email: str
    role: AccountRole
    status: AccountStatus
    daily_budget_usd: float
    created_at: datetime
    last_login_at: datetime | None


class AccountView(Account):
    """Compte avec sa dépense du jour UTC (vue de l'administration)."""

    spent_today_usd: float


class Invitation(BaseModel):
    """Adresse admise par l'administrateur ; `consumed_at` vide tant qu'elle n'est pas utilisée."""

    id: int
    email: str
    invited_by: int
    created_at: datetime
    consumed_at: datetime | None


class Spending(BaseModel):
    """Dépense du jour d'un compte, son plafond et sa source de facturation."""

    spent_usd: float
    daily_budget_usd: float
    source: BillingSource


class BudgetSettings(BaseModel):
    """Réglages d'administration : plafond quotidien de la clé API."""

    api_key_daily_budget_usd: float


class Card(CardDraft):
    """Carte enregistrée."""

    id: int


class Comment(BaseModel):
    """Commentaire du fil d'une carte ; `author` est l'acteur de la connexion."""

    id: int
    card_id: int
    author: Actor
    body: str
    created_at: datetime


class CardDetail(Card):
    """Carte et son fil de commentaires, par `id` croissant (ordre chronologique)."""

    comments: list[Comment]


class Run(BaseModel):
    """Exécution d'un agent sur une carte.

    `cost_usd`, `duration_ms` et `ended_at` sont renseignés dès que `status != "running"`.
    `started_at` vaut `None` si la date enregistrée est illisible ; une exécution ouverte par le
    serveur a toujours une date.

    `budget_usd` est le budget accordé à l'ouverture, qui sert de coût au pire cas ;
    `cost_estimated` est vrai si `cost_usd` est ce pire cas et non le coût réel ;
    `cancel_requested` est posé par l'annulation, dans la transaction du déplacement.
    """

    id: int
    card_id: int
    kind: RunKind
    status: RunStatus
    cost_usd: float | None
    duration_ms: int | None
    session_id: str | None
    started_at: datetime | None
    ended_at: datetime | None
    budget_usd: float | None = None
    cost_estimated: bool = False
    cancel_requested: bool = False


class CardRuns(BaseModel):
    """Exécutions d'une carte par `id` croissant et somme des coûts des exécutions closes."""

    runs: list[Run]
    total_cost_usd: float


class Candidate(BaseModel):
    """Carte que l'orchestrateur peut lancer, avec les données de son propriétaire."""

    card: Card
    owner_role: AccountRole
    owner_status: AccountStatus
    owner_spent_usd: float  # dépense du jour du propriétaire, cartes supprimées comprises
    owner_daily_budget_usd: float


class Schedule(BaseModel):
    """Vue de la file, lue en une transaction par l'orchestrateur.

    `candidates` : cartes `in_progress`, hors Échec, non supprimées, sans exécution `running`, par
    `id`. `cancelling` : exécutions `running` dont l'annulation est demandée. `running` : toutes les
    exécutions `running`. `spent_usd` : coûts des exécutions closes commencées depuis `since`, plus le
    budget des exécutions `running` commencées depuis `since` (toutes sources). `api_key_spent_usd` :
    la même dépense pour les cartes des comptes `member`.
    """

    candidates: list[Candidate]
    cancelling: list[Run]
    running: list[Run]
    spent_usd: float
    api_key_spent_usd: float
    api_key_daily_budget_usd: float

    @property
    def next_card(self) -> Card | None:
        """Première candidate ; sans règle de comptes."""
        return self.candidates[0].card if self.candidates else None


class VerifiedIdentity(BaseModel):
    """Identité rendue par un `IdentityVerifier` ; l'adresse n'est pas encore normalisée."""

    model_config = ConfigDict(frozen=True)

    uid: str = Field(min_length=1, max_length=128)
    email: str = Field(min_length=1, max_length=320)
    email_verified: bool
