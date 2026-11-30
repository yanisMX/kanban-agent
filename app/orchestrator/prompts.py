"""Prompts versionnés : prompt système par (phase, rôle, type de tâche), message utilisateur échappé.

Module pur : les fichiers sont lus une fois, au chargement.
"""

from __future__ import annotations

from collections.abc import Mapping
from pathlib import Path
from typing import get_args

from app.kanban.model import CardDetail, Role, Stage, TaskType
from app.orchestrator.ports import ReviewMaterial

_DEFAULT_DIRECTORY = Path(__file__).parent / "prompts"
_COMMON = "common.md"
_TRIAGE = "triage.md"
_READY = "report/definition_of_ready.md"
_ROLE = "report/role.md"
_REVIEW = "review.md"
_GRID = "report/review_grid.md"
_CHARTS = "report/charts.md"


def _workflow_name(task_type: str) -> str:
    return f"report/workflows/{task_type}.md"


class PromptsMissing(Exception):
    """Fichier de prompt manquant ou vide ; le message le nomme, relatif au dossier des prompts."""


def _escape(text: str) -> str:
    return text.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")


class Prompts:
    """Prompts chargés en mémoire."""

    def __init__(self, files: Mapping[str, str]) -> None:
        self._files = dict(files)

    def system_prompt(self, kind: Stage, role: Role, task_type: TaskType) -> str:
        """Prompt système, fonction de la phase, du rôle et du type de tâche seulement."""
        if kind == "triage":
            names = [_COMMON, _TRIAGE, _READY]
        elif kind == "review":
            names = [_COMMON, _REVIEW, _GRID]
        else:
            names = [_COMMON, _ROLE, _CHARTS, _workflow_name(task_type)]
        return "\n\n".join(self._files[name] for name in names) + "\n"

    def user_message(self, card: CardDetail) -> str:
        """Carte, paramètres, surcharge et fil, dans une enveloppe `<carte>`, textes échappés."""
        params = "\n".join(
            f"{name}: {_escape(str(value))}"
            for name, value in card.params.model_dump().items()
            if value is not None
        )
        parts = [
            f'<carte id="{card.id}">',
            f"<titre>{_escape(card.title)}</titre>",
            f"<description>{_escape(card.description)}</description>",
            f"<parametres>\n{params}\n</parametres>",
        ]
        if card.workflow_override is not None:
            parts.append(f"<surcharge_workflow>{_escape(card.workflow_override)}</surcharge_workflow>")
        thread = [
            f'<commentaire auteur="{comment.author}" date="{comment.created_at.isoformat()}">'
            f"{_escape(comment.body)}</commentaire>"
            for comment in sorted(card.comments, key=lambda c: c.id)
        ]
        parts.append("<fil>\n" + "\n".join(thread) + "\n</fil>" if thread else "<fil>\n</fil>")
        parts.append("</carte>")
        return "\n".join(parts) + "\n"

    def review_message(self, card: CardDetail, material: ReviewMaterial) -> str:
        """Message du juge : la carte, puis `<rapport>`, `<graphiques>` et `<pages>`, textes échappés."""
        notes = "\n".join(f"<note>{_escape(note)}</note>" for note in material.chart_notes)
        return (
            f"{self.user_message(card)}"
            f"<rapport>\n{_escape(material.report)}\n</rapport>\n"
            f"<graphiques>\n{notes}\n</graphiques>\n"
            f'<pages nombre="{len(material.pages)}"/>\n'
        )


def load_prompts(directory: Path | None = None) -> Prompts:
    """Lit tous les prompts (défaut : `app/orchestrator/prompts/`) ; lève `PromptsMissing`."""
    root = _DEFAULT_DIRECTORY if directory is None else directory
    names = [
        _COMMON,
        _TRIAGE,
        _READY,
        _ROLE,
        _REVIEW,
        _GRID,
        _CHARTS,
        *(_workflow_name(t) for t in get_args(TaskType)),
    ]
    files: dict[str, str] = {}
    for name in names:
        try:
            text = (root / name).read_text(encoding="utf-8").strip()
        except (OSError, UnicodeDecodeError) as error:
            raise PromptsMissing(f"Fichier de prompt manquant ou illisible : {name}") from error
        if not text:
            raise PromptsMissing(f"Fichier de prompt vide : {name}")
        files[name] = text
    return Prompts(files)
