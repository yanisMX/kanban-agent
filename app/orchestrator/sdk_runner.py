"""Adaptateur du SDK Claude Agent : satisfait `AgentRunner`. Seul module qui importe le SDK."""

from __future__ import annotations

from collections.abc import AsyncIterator, Callable
from typing import Any

import claude_agent_sdk
from claude_agent_sdk import ClaudeAgentOptions

from app.orchestrator.ports import AgentOutcome, AgentRequest


def build_options(request: AgentRequest) -> ClaudeAgentOptions:
    """Options du SDK pour une requête : outils exacts, garde de chemins, aucun MCP ni jeton."""
    raise NotImplementedError


class SdkRunner:
    """Lance l'agent par `query` du SDK et traduit ses messages en `AgentOutcome`."""

    def __init__(self, query: Callable[..., AsyncIterator[Any]] = claude_agent_sdk.query) -> None:
        raise NotImplementedError

    async def run(self, request: AgentRequest) -> AgentOutcome:
        """Annulable : l'annulation ferme le flux du SDK, donc son sous-processus."""
        raise NotImplementedError
