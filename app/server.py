"""Racine de composition : l'API existante et le tableau MCP dans une seule application."""

from collections.abc import Mapping

from starlette.applications import Starlette


def create_app(env: Mapping[str, str] | None = None) -> Starlette:
    """L'API existante et le tableau dans une seule application ; env None = os.environ."""
    raise NotImplementedError
