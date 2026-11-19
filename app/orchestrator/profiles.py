"""Profils d'agent et limites du serveur.

Module pur. Les profils sont des caractéristiques de conception, rangées dans le code ; les limites
du serveur (variables d'environnement) les plafonnent.
"""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass
from typing import TypedDict

from pydantic import BaseModel
from typing_extensions import ReadOnly

from app.kanban.model import Actor, Stage
from app.orchestrator.results import ReportResult, TriageResult


class AgentProfile(TypedDict):
    """Profil d'un agent : modèle, outils et limites propres.

    `card_budget_applies` : le budget de la carte peut baisser `max_budget_usd`.
    `result_model` : modèle du résultat structuré attendu.
    """

    kind: ReadOnly[Stage]
    actor: ReadOnly[Actor]
    model: ReadOnly[str]
    tools: ReadOnly[tuple[str, ...]]
    max_run_seconds: ReadOnly[float]
    max_turns: ReadOnly[int]
    max_budget_usd: ReadOnly[float]
    card_budget_applies: ReadOnly[bool]
    result_model: ReadOnly[type[BaseModel]]


PROFILES: Mapping[Stage, AgentProfile] = {
    "triage": {
        "kind": "triage",
        "actor": "triage",
        "model": "claude-haiku-5-5",
        "tools": (),
        "max_run_seconds": 60.0,
        "max_turns": 3,
        "max_budget_usd": 0.05,
        "card_budget_applies": False,
        "result_model": TriageResult,
    },
    "work": {
        "kind": "work",
        "actor": "worker",
        "model": "claude-sonnet-5-5",
        "tools": ("Read", "Write", "Edit", "Glob", "Grep", "WebSearch", "WebFetch"),
        "max_run_seconds": 600.0,
        "max_turns": 20,
        "max_budget_usd": 0.50,
        "card_budget_applies": True,
        "result_model": ReportResult,
    },
}


@dataclass(frozen=True)
class ServerLimits:
    """Limites du serveur : `MAX_TURNS` (20), `MAX_BUDGET_USD` (0,50), `DAILY_BUDGET_USD` (3),
    `MAX_CONCURRENT_RUNS` (1)."""

    max_turns: int
    max_budget_usd: float
    daily_budget_usd: float
    max_concurrent_runs: int


class LimitsConfigError(Exception):
    """Variable de limite invalide ; le message donne son nom et la valeur attendue."""


def load_limits(env: Mapping[str, str]) -> ServerLimits:
    """Lit les limites ; variable absente ou vide = défaut ; non finie ou ≤ 0 → `LimitsConfigError`."""
    raise NotImplementedError
