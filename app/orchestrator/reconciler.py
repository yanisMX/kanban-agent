"""Orchestrateur : boucle de réconciliation qui lance le tri puis la réalisation des cartes « En cours ».

Noyau pur : le lanceur d'agent, les dossiers de cartes et l'horloge sont injectés.
"""

from __future__ import annotations

from collections.abc import Mapping

from app.kanban.board import Board
from app.kanban.model import Stage
from app.orchestrator.ports import AgentRunner, CardFiles, Clock
from app.orchestrator.profiles import PROFILES, AgentProfile, ServerLimits
from app.orchestrator.prompts import Prompts


class Orchestrator:
    """Lance au plus `max_concurrent_runs` exécutions, une carte à la fois par ordre d'`id`."""

    def __init__(
        self,
        board: Board,
        runner: AgentRunner,
        files: CardFiles,
        *,
        prompts: Prompts,
        limits: ServerLimits,
        clock: Clock | None = None,
        profiles: Mapping[Stage, AgentProfile] = PROFILES,
    ) -> None:
        """`clock` absente : `datetime.now(UTC)`."""
        raise NotImplementedError

    async def reconcile_once(self) -> None:
        """Un passage : annulations, pause, concurrence, plafond, puis au plus un lancement en tâche de
        fond. Ne lève pas sur un refus du tableau."""
        raise NotImplementedError

    async def wait_idle(self) -> None:
        """Attend la fin des exécutions lancées."""
        raise NotImplementedError

    async def run_forever(self, interval: float = 2.0) -> None:
        """Boucle de passages ; l'exception d'un passage est journalisée, la boucle continue."""
        raise NotImplementedError

    async def shutdown(self) -> None:
        """Annule les tâches en vol sans rien écrire ; le nettoyage du prochain démarrage les clôt."""
        raise NotImplementedError
