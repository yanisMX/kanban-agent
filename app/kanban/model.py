"""Types du tableau : littéraux du domaine et modèles Pydantic des cartes, commentaires et exécutions.

Module pur : aucune entrée-sortie. Les contraintes de validation vivent dans les modèles ;
les règles (machine à états, verrou, Échec) vivent dans `board`.
"""

from __future__ import annotations

from datetime import datetime
from typing import Literal, TypeAlias

from pydantic import BaseModel, ConfigDict, Field

Actor: TypeAlias = Literal["user", "triage", "worker", "reviewer"]
Role: TypeAlias = Literal["report"]
Status: TypeAlias = Literal["todo", "in_progress", "needs_info", "in_review", "done"]
FailureReason: TypeAlias = Literal[
    "error", "budget_exceeded", "max_turns", "too_many_rejections", "interrupted"
]
RunKind: TypeAlias = Literal["triage", "work", "review"]
RunStatus: TypeAlias = Literal["running", "success", "failed", "budget_exceeded", "max_turns"]
TaskType: TypeAlias = Literal["create_report", "benchmark", "market_study", "case_study"]
Depth: TypeAlias = Literal["summary", "in_depth"]
OutputFormat: TypeAlias = Literal["md", "pdf", "docx"]


class ReportParams(BaseModel):
    """Paramètres du rôle Rapport ; chaque texte fait 1 à 1 000 caractères après retrait des espaces."""

    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    task_type: TaskType
    subject: str = Field(min_length=1, max_length=1_000)
    goal: str = Field(min_length=1, max_length=1_000)
    audience: str = Field(min_length=1, max_length=1_000)
    depth: Depth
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

    Invariant : `failed` est vrai si et seulement si `failure_reason` n'est pas `None`.
    Horodatages UTC avec fuseau.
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
