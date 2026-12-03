"""Ports de l'orchestrateur : lanceur d'agent, dossiers de cartes, horloge.

Module pur : ni réseau, ni processus, ni SDK. Les adaptateurs (`sdk_runner`, `card_files`)
satisfont ces ports ; les tests leur substituent un faux lanceur et une horloge réglable.
"""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from typing import Any, Literal, Protocol, TypeAlias

from app.kanban.model import BillingSource, OutputFormat, Stage

Clock: TypeAlias = Callable[[], datetime]  # renvoie un datetime UTC avec fuseau

AgentStatus: TypeAlias = Literal["success", "failed", "budget_exceeded", "max_turns", "rate_limited"]


@dataclass(frozen=True)
class AgentRequest:
    """Tout ce qu'un lancement d'agent reçoit.

    `system_prompt` ne dépend que de la phase, du rôle et du type de tâche ; `user_message` porte la
    carte, la surcharge et le fil, échappés (et, pour la relecture, le rapport et les notes de
    graphiques). `workdir` est le dossier de la carte, créé par `CardFiles`. `tools` vaut `()` pour le
    tri et la relecture. `images` : PNG joints au message utilisateur (pages rendues pour le juge) ;
    `()` pour le tri et le Rapport. `billing_source` : source de facturation de la carte, sans défaut.
    """

    kind: Stage
    model: str
    tools: tuple[str, ...]
    system_prompt: str
    user_message: str
    workdir: Path
    max_turns: int
    max_budget_usd: float
    adaptive_thinking: bool
    output_schema: dict[str, Any]
    billing_source: BillingSource
    images: tuple[bytes, ...] = ()


@dataclass(frozen=True)
class AgentOutcome:
    """Issue d'un lancement, vue du lanceur.

    `cost_usd` à `None` : coût inconnu, l'orchestrateur prend le budget comme coût estimé.
    `structured_output` n'est pas fiable : il est revalidé par `results`. `resets_at` accompagne
    `rate_limited`. `timeout` et `cancelled` ne sont pas des statuts du lanceur : l'orchestrateur
    les produit lui-même.
    """

    status: AgentStatus
    cost_usd: float | None
    turns: int | None
    session_id: str | None
    structured_output: Any
    resets_at: datetime | None


class AgentRunner(Protocol):
    """Lance un agent et rend son issue.

    Annulable : l'annulation de la tâche arrête l'agent. Le lanceur ne gère ni la durée maximale
    ni l'annulation (l'orchestrateur coupe par `asyncio.timeout` et `Task.cancel`). Une exception
    est un plantage (Échec `error`).
    """

    async def run(self, request: AgentRequest) -> AgentOutcome: ...


class EgressUnavailable(Exception):
    """Le proxy de sortie ne répond pas : l'agent ne peut pas sortir."""


class DeliveryError(Exception):
    """Livrable impossible : rapport.md absent, trop gros ou non régulier, conversion en échec
    ou trop longue. Message court, sans chemin absolu."""


@dataclass(frozen=True)
class ReviewMaterial:
    """Ce que voit le juge, préparé par le serveur ; tout son contenu vient de l'agent : non fiable.

    `report` : rapport.md, tronqué à 50 000 caractères (mention « [… rapport tronqué] »).
    `chart_notes` : une ligne par bloc de graphique, dessiné ou raison du refus.
    `pages` : PNG des premières pages du rendu Typst, 10 au plus ; `()` pour le format md.
    """

    report: str
    chart_notes: tuple[str, ...]
    pages: tuple[bytes, ...]


class CardFiles(Protocol):
    """Dossiers de travail des cartes et livrables."""

    def workdir(self, card_id: int) -> Path:
        """Dossier de la carte, créé (0700) au besoin."""
        ...

    def listing(self, card_id: int) -> list[str]:
        """Noms relatifs triés des fichiers du dossier, 20 au plus."""
        ...

    async def deliver(self, card_id: int, fmt: OutputFormat) -> None:
        """Produit le livrable depuis rapport.md ; lève `DeliveryError`."""
        ...

    def deliverable(self, card_id: int, fmt: OutputFormat) -> Path | None:
        """Chemin du livrable s'il existe, fichier régulier dans le dossier ; sinon `None`."""
        ...

    def remove(self, card_id: int) -> None:
        """Efface le dossier de la carte s'il existe ; ne suit aucun lien ; absent : rien."""
        ...

    async def review_material(self, card_id: int, fmt: OutputFormat) -> ReviewMaterial:
        """Matière du juge ; lève `DeliveryError` (rapport absent ou irrégulier, rendu en échec)."""
        ...
