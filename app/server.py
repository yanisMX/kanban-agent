"""Racine de composition : l'API existante et le tableau MCP dans une seule application."""

import os
from collections.abc import AsyncIterator, Mapping
from contextlib import asynccontextmanager

from starlette.applications import Starlette
from starlette.routing import Mount, Route

from app.kanban.http_app import create_kanban_app


def create_app(env: Mapping[str, str] | None = None) -> Starlette:
    """L'API existante et le tableau dans une seule application ; env None = os.environ."""
    kanban = create_kanban_app(os.environ if env is None else env)
    from app.main import app as api  # import local : aucun effet de bord à l'import de la racine

    @asynccontextmanager
    async def lifespan(_app: Starlette) -> AsyncIterator[None]:
        async with kanban.router.lifespan_context(kanban):
            yield

    return Starlette(
        routes=[Route("/mcp", endpoint=kanban), Mount("/", app=api)],
        lifespan=lifespan,
    )
