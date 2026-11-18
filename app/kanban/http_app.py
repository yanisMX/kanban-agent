"""Application ASGI du tableau en MCP HTTP, derrière le gardien."""

from collections.abc import Mapping

from starlette.applications import Starlette


def create_kanban_app(env: Mapping[str, str]) -> Starlette:
    """Application ASGI du tableau : /mcp gardé, sans état ; lifespan = nettoyage + MCP."""
    raise NotImplementedError
