"""Adaptateur du SDK Claude Agent : satisfait `AgentRunner`. Seul module qui importe le SDK."""

from __future__ import annotations

import asyncio
import base64
import contextlib
import logging
from collections.abc import AsyncIterator, Callable
from contextlib import aclosing
from datetime import UTC, datetime
from pathlib import Path
from typing import Any
from urllib.parse import urlsplit

import claude_agent_sdk
from claude_agent_sdk import (
    AssistantMessage,
    ClaudeAgentOptions,
    HookMatcher,
    ProcessError,
    RateLimitEvent,
    ResultError,
    ResultMessage,
)

from app.kanban.model import BillingSource
from app.orchestrator.path_guard import check_tool_call
from app.orchestrator.ports import AgentOutcome, AgentRequest, AgentStatus, EgressUnavailable
from app.orchestrator.profiles import BillingCredentials

logger = logging.getLogger(__name__)


def _guard(root: Path) -> Callable[[Any, str | None, Any], Any]:
    async def hook(input_data: Any, tool_use_id: str | None, context: Any) -> dict[str, Any]:
        reason = check_tool_call(
            str(input_data.get("tool_name", "")), input_data.get("tool_input") or {}, root
        )
        if reason is None:
            return {}
        return {
            "hookSpecificOutput": {
                "hookEventName": "PreToolUse",
                "permissionDecision": "deny",
                "permissionDecisionReason": reason,
            }
        }

    return hook


class MissingCredential(Exception):
    """La source de facturation choisie n'a aucune valeur."""


def _billing_env(source: BillingSource, credentials: BillingCredentials) -> dict[str, str]:
    """Une seule source reçoit sa valeur ; l'autre et `ANTHROPIC_AUTH_TOKEN` sont vidées."""
    subscription = source == "subscription"
    return {
        "CLAUDE_CODE_OAUTH_TOKEN": credentials.subscription_token if subscription else "",
        "ANTHROPIC_API_KEY": "" if subscription else credentials.api_key,
        "ANTHROPIC_AUTH_TOKEN": "",
        "ANTHROPIC_BASE_URL": "",
        "CLAUDE_CODE_USE_BEDROCK": "",
        "CLAUDE_CODE_USE_VERTEX": "",
        "KANBAN_TOKEN_USER": "",
    }


def build_options(
    request: AgentRequest, *, credentials: BillingCredentials, proxy: str | None = None
) -> ClaudeAgentOptions:
    """Options du SDK pour une requête : outils exacts, garde de chemins, aucun MCP, une seule source."""
    thinking: Any = {"type": "adaptive"} if request.adaptive_thinking else {"type": "disabled"}
    return ClaudeAgentOptions(
        model=request.model,
        cwd=request.workdir,
        system_prompt=request.system_prompt,
        tools=list(request.tools),
        allowed_tools=list(request.tools),
        permission_mode="dontAsk",
        setting_sources=[],
        mcp_servers={},
        strict_mcp_config=True,
        max_turns=request.max_turns,
        max_budget_usd=request.max_budget_usd,
        output_format={"type": "json_schema", "schema": request.output_schema},
        thinking=thinking,
        hooks={
            "PreToolUse": [
                HookMatcher(matcher=None, hooks=[_guard(request.workdir)], on_failure="block")
            ]
        },
        env={
            **_billing_env(request.billing_source, credentials),
            **(
                {name: proxy for name in ("HTTPS_PROXY", "HTTP_PROXY", "https_proxy", "http_proxy")}
                | {"NO_PROXY": "", "no_proxy": ""}
                if proxy
                else {}
            ),
        },
    )


def _prompt(request: AgentRequest) -> str | AsyncIterator[dict[str, Any]]:
    """Chaîne sans image ; sinon flux d'un seul message : texte puis blocs `image` en base64."""
    if not request.images:
        return request.user_message
    content: list[dict[str, Any]] = [{"type": "text", "text": request.user_message}]
    for image in request.images:
        data = base64.b64encode(image).decode("ascii")
        content.append(
            {"type": "image", "source": {"type": "base64", "media_type": "image/png", "data": data}}
        )
    message = {
        "type": "user",
        "message": {"role": "user", "content": content},
        "parent_tool_use_id": None,
        "session_id": "",
    }

    async def stream() -> AsyncIterator[dict[str, Any]]:
        yield message

    return stream()


def _status_of(subtype: str | None) -> AgentStatus:
    if subtype == "error_max_turns":
        return "max_turns"
    if subtype is not None and "budget" in subtype:
        return "budget_exceeded"
    return "failed"


async def _check_proxy(proxy: str) -> None:
    """Connexion TCP au proxy (2 s), aussitôt fermée ; sinon `EgressUnavailable`."""
    url = urlsplit(proxy)
    try:
        _, writer = await asyncio.wait_for(asyncio.open_connection(url.hostname, url.port), 2.0)
    except (OSError, TimeoutError):
        raise EgressUnavailable("Proxy de sortie injoignable.") from None
    writer.close()
    with contextlib.suppress(OSError):
        await writer.wait_closed()


class SdkRunner:
    """Lance l'agent par `query` du SDK et traduit ses messages en `AgentOutcome`."""

    def __init__(
        self,
        *,
        credentials: BillingCredentials,
        proxy: str | None = None,
        query: Callable[..., AsyncIterator[Any]] = claude_agent_sdk.query,
    ) -> None:
        self._credentials = credentials
        self._proxy = proxy
        self._query = query

    async def run(self, request: AgentRequest) -> AgentOutcome:
        """Annulable : l'annulation ferme le flux du SDK, donc son sous-processus."""
        env = _billing_env(request.billing_source, self._credentials)
        if not (env["CLAUDE_CODE_OAUTH_TOKEN"] or env["ANTHROPIC_API_KEY"]):
            raise MissingCredential("Aucune valeur pour la source de facturation choisie.")
        if self._proxy:
            await _check_proxy(self._proxy)
        limited = False
        resets_at: datetime | None = None
        final: ResultMessage | None = None
        failure: AgentStatus | None = None
        try:
            stream: Any = self._query(
                prompt=_prompt(request),
                options=build_options(request, credentials=self._credentials, proxy=self._proxy),
            )
            async with aclosing(stream):
                async for message in stream:
                    if isinstance(message, RateLimitEvent):
                        info = message.rate_limit_info
                        if info.status == "rejected":
                            limited = True
                            if info.resets_at is not None:
                                resets_at = datetime.fromtimestamp(info.resets_at, UTC)
                    elif isinstance(message, AssistantMessage):
                        if message.error == "rate_limit":
                            limited = True
                    elif isinstance(message, ResultMessage):
                        final = message
        except ProcessError as error:
            logger.warning("Plantage du SDK : %s", str(error)[:300])
            subtype = (
                error.data.get("subtype") if isinstance(error, ResultError) and error.data else None
            )
            failure = _status_of(subtype if isinstance(subtype, str) else None)
        if final is not None and final.api_error_status == 429:
            limited = True
        if final is not None and final.is_error:
            logger.warning("Fin en erreur du SDK : %s", final.subtype)
        succeeded = final is not None and final.subtype == "success" and not final.is_error
        if limited and not succeeded:
            status: AgentStatus = "rate_limited"
        elif final is None:
            status = failure or "failed"
        elif succeeded:
            status = "success"
        else:
            status = _status_of(final.subtype)
        return AgentOutcome(
            status=status,
            cost_usd=final.total_cost_usd if final is not None else None,
            turns=final.num_turns if final is not None else None,
            session_id=final.session_id if final is not None else None,
            structured_output=final.structured_output if succeeded and final is not None else None,
            resets_at=resets_at if status == "rate_limited" else None,
        )
