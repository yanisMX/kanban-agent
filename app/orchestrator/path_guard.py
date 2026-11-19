"""Garde de chemins de l'agent : liste blanche d'outils, chemins sous le dossier de la carte."""

from __future__ import annotations

from collections.abc import Mapping
from pathlib import Path
from typing import Any


def check_tool_call(tool_name: str, tool_input: Mapping[str, Any], root: Path) -> str | None:
    """`None` si l'appel est permis ; sinon la raison du refus, courte, sans chemin absolu du serveur."""
    raise NotImplementedError
