"""Service des fichiers construits du front, CSP et configuration publique (ticket 01)."""

from collections.abc import Mapping
from pathlib import Path

from starlette.types import ASGIApp


class WebConfigError(ValueError):
    """Configuration du front invalide ; le message nomme la variable, jamais la valeur."""


def load_public_config(env: Mapping[str, str], project_id: str) -> dict[str, str]:
    """{"apiKey", "authDomain", "projectId"} ; WebConfigError si une valeur manque ou est invalide."""
    raise NotImplementedError


def create_web_app(dist: Path | None, public_config: Mapping[str, str]) -> ASGIApp:
    """Application de la dernière route ; WebConfigError si dist est inutilisable."""
    raise NotImplementedError
