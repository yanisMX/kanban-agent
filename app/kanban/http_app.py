"""Application ASGI du tableau en MCP HTTP, derrière le gardien."""

from collections.abc import AsyncIterator, Callable, Mapping
from contextlib import asynccontextmanager
from datetime import datetime
from pathlib import Path

from mcp.server.mcpserver import Context
from mcp.server.transport_security import TransportSecuritySettings
from starlette.applications import Starlette
from starlette.responses import JSONResponse
from starlette.routing import Route
from starlette.types import ASGIApp, Receive, Scope, Send

from app.kanban.errors import UnknownActor
from app.kanban.guard import BearerGuard, actor_of, load_tokens
from app.kanban.mcp_server import build_server
from app.kanban.sqlite_store import open_board

_LOCAL_HOST = "127.0.0.1:8000"
_DEFAULT_DB = Path.home() / ".kanban-agent" / "kanban.db"


def _http_actor(ctx: Context) -> str:
    try:
        scope = ctx.request_context.request.scope  # type: ignore[union-attr]
    except (ValueError, AttributeError):
        raise UnknownActor("Acteur absent de la requête.") from None
    actor = actor_of(scope)
    if actor is None:
        raise UnknownActor("Acteur absent de la requête.")
    return actor


def _post_only(app: ASGIApp) -> ASGIApp:
    """Liste blanche : toute requête HTTP autre que POST reçoit 405 sans atteindre l'application."""

    async def wrapper(scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] == "http" and scope["method"] != "POST":
            response = JSONResponse(
                {"detail": "Méthode non autorisée."}, status_code=405, headers={"Allow": "POST"}
            )
            await response(scope, receive, send)
            return
        await app(scope, receive, send)

    return wrapper


def create_kanban_app(env: Mapping[str, str], clock: Callable[[], datetime] | None = None) -> Starlette:
    """Application ASGI du tableau : /mcp gardé, sans état ; lifespan = nettoyage + MCP."""
    tokens = load_tokens(env)
    domain = env.get("DOMAIN") or ""
    hosts = ([domain] if domain else []) + [_LOCAL_HOST]
    origins = ([f"https://{domain}"] if domain else []) + [f"http://{_LOCAL_HOST}"]
    security = TransportSecuritySettings(
        enable_dns_rebinding_protection=True, allowed_hosts=hosts, allowed_origins=origins
    )
    board = open_board(
        env.get("KANBAN_DB") or _DEFAULT_DB, clock=clock, admin_email=env.get("ADMIN_EMAIL") or None
    )
    server = build_server(board, _http_actor, owner=board.accounts.admin().id)
    mcp_app = server.streamable_http_app(
        streamable_http_path="/mcp",
        stateless_http=True,
        json_response=True,
        transport_security=security,
    )

    @asynccontextmanager
    async def lifespan(_app: Starlette) -> AsyncIterator[None]:
        try:
            board.recover_interrupted_runs("user")
            board.accounts.purge_expired_sessions()
            async with server.session_manager.run():
                yield
        finally:
            board.close()

    app = Starlette(
        routes=[Route("/mcp", endpoint=BearerGuard(_post_only(mcp_app), tokens))], lifespan=lifespan
    )
    app.state.board = board  # partagé avec l'orchestrateur et la route du livrable
    return app
