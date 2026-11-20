"""Garde de chemins de l'agent : liste blanche d'outils, chemins sous le dossier de la carte."""

from __future__ import annotations

from collections.abc import Mapping
from pathlib import Path
from typing import Any

FILE_TOOLS: Mapping[str, tuple[str, ...]] = {
    "Read": ("file_path",),
    "Write": ("file_path",),
    "Edit": ("file_path",),
    "Glob": ("path",),
    "Grep": ("path",),
}
OPEN_TOOLS = frozenset({"WebSearch", "WebFetch", "StructuredOutput"})
_OPTIONAL_PATH_TOOLS = frozenset({"Glob", "Grep"})
_PATTERN_FIELDS: Mapping[str, str] = {"Glob": "pattern", "Grep": "glob"}


def _unsafe_pattern(value: Any) -> bool:
    if not isinstance(value, str) or "\x00" in value:
        return True
    if value.startswith(("/", "\\", "~")):
        return True
    return ".." in value.replace("\\", "/").split("/")


def check_tool_call(tool_name: str, tool_input: Mapping[str, Any], root: Path) -> str | None:
    """`None` si l'appel est permis ; sinon la raison du refus, courte, sans chemin absolu du serveur."""
    if tool_name in OPEN_TOOLS:
        return None
    if tool_name not in FILE_TOOLS:
        return "Outil non autorisé."
    base = root.resolve()
    for field in FILE_TOOLS[tool_name]:
        if field not in tool_input:
            if tool_name in _OPTIONAL_PATH_TOOLS:
                continue
            return "Chemin manquant."
        value = tool_input[field]
        if not isinstance(value, str) or value == "" or "\x00" in value or value.startswith("~"):
            return "Chemin invalide."
        try:
            target = (base / value).resolve()
        except (OSError, RuntimeError, ValueError):
            return "Chemin invalide."
        if target != base and base not in target.parents:
            return "Chemin hors du dossier de la carte."
    pattern_field = _PATTERN_FIELDS.get(tool_name)
    if pattern_field is not None and pattern_field in tool_input:
        if _unsafe_pattern(tool_input[pattern_field]):
            return "Motif hors du dossier de la carte."
    return None
