"""Prompts versionnés : prompt système par (phase, rôle, type de tâche), message utilisateur échappé.

Module pur : les fichiers sont lus une fois, au chargement.
"""

from __future__ import annotations

from pathlib import Path

from app.kanban.model import CardDetail, Role, Stage, TaskType


class PromptsMissing(Exception):
    """Fichier de prompt manquant ou vide ; le message le nomme, relatif au dossier des prompts."""


class Prompts:
    """Prompts chargés en mémoire."""

    def system_prompt(self, kind: Stage, role: Role, task_type: TaskType) -> str:
        """Prompt système, fonction de la phase, du rôle et du type de tâche seulement."""
        raise NotImplementedError

    def user_message(self, card: CardDetail) -> str:
        """Carte, paramètres, surcharge et fil, dans une enveloppe `<carte>`, textes échappés."""
        raise NotImplementedError


def load_prompts(directory: Path | None = None) -> Prompts:
    """Lit tous les prompts (défaut : `app/orchestrator/prompts/`) ; lève `PromptsMissing`."""
    raise NotImplementedError
