"""Racine de composition : tableau MCP, route du livrable, /health et orchestrateur."""

import asyncio
import contextlib
import os
import re
from collections.abc import AsyncIterator, Mapping
from contextlib import asynccontextmanager
from pathlib import Path

from starlette.applications import Starlette
from starlette.requests import Request
from starlette.responses import JSONResponse
from starlette.routing import Route

from app.identity.firebase import FirebaseVerifier, load_firebase_project_id
from app.identity.ports import IdentityVerifier
from app.kanban.guard import BearerGuard, load_tokens
from app.kanban.http_app import create_kanban_app
from app.orchestrator.card_files import LocalCardFiles
from app.orchestrator.deliverable_http import deliverable_app
from app.orchestrator.ports import AgentRunner, Clock
from app.orchestrator.profiles import load_credentials, load_limits
from app.orchestrator.prompts import load_prompts
from app.orchestrator.reconciler import Orchestrator
from app.orchestrator.sdk_runner import SdkRunner
from app.web.api import create_api
from app.web.session import SessionGuard
from app.web.static import WebConfigError, create_web_app, load_public_config


class ConfigError(Exception):
    """Configuration obligatoire manquante ; le message nomme la variable, jamais une valeur."""


_PROXY_URL = re.compile(r"http://[A-Za-z0-9.-]{1,253}:(?P<port>[0-9]{1,5})")
_REQUIRED = ("ADMIN_EMAIL", "FIREBASE_PROJECT_ID")
_ALL_METHODS = ["GET", "POST", "PUT", "PATCH", "DELETE", "HEAD", "OPTIONS"]


async def _health(_request: Request) -> JSONResponse:
    return JSONResponse({"ok": True})


def create_app(
    env: Mapping[str, str] | None = None,
    *,
    runner: AgentRunner | None = None,
    clock: Clock | None = None,
    verifier: IdentityVerifier | None = None,
) -> Starlette:
    """Application composée ; env None = os.environ, runner None = SDK (production)."""
    values = os.environ if env is None else env
    for name in _REQUIRED:
        if not (values.get(name) or "").strip():
            raise ConfigError(f"{name} est obligatoire.")
    try:
        project_id = load_firebase_project_id(values)
    except ValueError:
        raise ConfigError("FIREBASE_PROJECT_ID est invalide.") from None
    web_dist = values.get("WEB_DIST") or ""
    try:
        web = create_web_app(
            Path(web_dist) if web_dist else None, load_public_config(values, project_id)
        )
    except WebConfigError as exc:
        raise ConfigError(str(exc)) from None
    proxy = (values.get("EGRESS_PROXY_URL") or "").strip() or None
    if proxy is None and values.get("EGRESS_PROXY_REQUIRED") == "1":
        raise ConfigError("EGRESS_PROXY_URL est obligatoire.")
    if proxy is not None and not (
        (found := _PROXY_URL.fullmatch(proxy)) and 1 <= int(found["port"]) <= 65535
    ):
        raise ConfigError("EGRESS_PROXY_URL est invalide.")
    tokens = load_tokens(values)
    limits = load_limits(values)
    prompts = load_prompts()
    kanban = create_kanban_app(values, clock=clock)

    board = kanban.state.board
    identity = FirebaseVerifier(project_id, clock=clock, proxy=proxy) if verifier is None else verifier
    work_root = Path(values.get("WORK_ROOT") or "/work")
    files = LocalCardFiles(work_root / "cards")
    credentials = load_credentials(values)
    orchestrator = Orchestrator(
        board,
        SdkRunner(credentials=credentials, proxy=proxy) if runner is None else runner,
        files,
        prompts=prompts,
        limits=limits,
        clock=clock,
        api_key_available=bool(credentials.api_key),
    )
    api = SessionGuard(
        create_api(board, identity, files, orchestrator.pause_until),
        board.accounts,
        domain=values.get("DOMAIN") or "",
    )

    @asynccontextmanager
    async def lifespan(_app: Starlette) -> AsyncIterator[None]:
        async with kanban.router.lifespan_context(kanban):
            loop = asyncio.create_task(orchestrator.run_forever())
            try:
                yield
            finally:
                loop.cancel()
                with contextlib.suppress(asyncio.CancelledError):
                    await loop
                await orchestrator.shutdown()

    return Starlette(
        routes=[
            Route("/health", endpoint=_health),
            Route("/api/{rest:path}", endpoint=api),
            Route("/mcp", endpoint=kanban),
            Route(
                "/cards/{card_id:int}/deliverable",
                endpoint=BearerGuard(
                    deliverable_app(board, files, owner=board.accounts.admin().id), tokens
                ),
            ),
            Route("/{path:path}", endpoint=web, methods=_ALL_METHODS),
        ],
        lifespan=lifespan,
    )
