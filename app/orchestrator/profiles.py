"""Profils d'agent et limites du serveur.

Module pur. Les profils sont des caractéristiques de conception, rangées dans le code ; les limites
du serveur (variables d'environnement) les plafonnent.
"""

from __future__ import annotations

import math
from collections.abc import Mapping
from dataclasses import dataclass, field
from typing import TypedDict

from pydantic import BaseModel
from typing_extensions import ReadOnly

from app.kanban.model import Actor, Stage
from app.orchestrator.results import ReportResult, ReviewResult, TriageResult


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
    "review": {
        "kind": "review",
        "actor": "reviewer",
        "model": "claude-sonnet-5-5",
        "tools": (),
        "max_run_seconds": 120.0,
        "max_turns": 3,
        "max_budget_usd": 0.15,
        "card_budget_applies": False,
        "result_model": ReviewResult,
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


@dataclass(frozen=True)
class BillingCredentials:
    """Valeurs des deux sources de facturation ; `""` si absente. Aucun `repr` des valeurs."""

    subscription_token: str = field(repr=False)  # CLAUDE_CODE_OAUTH_TOKEN
    api_key: str = field(repr=False)  # ANTHROPIC_API_KEY


def load_credentials(env: Mapping[str, str]) -> BillingCredentials:
    """Lit le jeton d'abonnement et la clé API ; absents ou vides : `""`."""
    return BillingCredentials(
        subscription_token=env.get("CLAUDE_CODE_OAUTH_TOKEN", "").strip(),
        api_key=env.get("ANTHROPIC_API_KEY", "").strip(),
    )


class LimitsConfigError(Exception):
    """Variable de limite invalide ; le message donne son nom et la valeur attendue."""


def load_limits(env: Mapping[str, str]) -> ServerLimits:
    """Lit les limites ; variable absente ou vide = défaut ; non finie ou ≤ 0 → `LimitsConfigError`."""
    return ServerLimits(
        max_turns=_read_int(env, "MAX_TURNS", 20),
        max_budget_usd=_read_amount(env, "MAX_BUDGET_USD", 0.5),
        daily_budget_usd=_read_amount(env, "DAILY_BUDGET_USD", 3.0),
        max_concurrent_runs=_read_int(env, "MAX_CONCURRENT_RUNS", 1),
    )


def _read_amount(env: Mapping[str, str], name: str, default: float) -> float:
    raw = env.get(name, "").strip()
    if not raw:
        return default
    try:
        value = float(raw)
    except ValueError:
        value = math.nan
    if not math.isfinite(value) or value <= 0:
        raise LimitsConfigError(f"{name} : un nombre fini strictement positif est attendu.")
    return value


def _read_int(env: Mapping[str, str], name: str, default: int) -> int:
    raw = env.get(name, "").strip()
    if not raw:
        return default
    try:
        value = int(raw)
    except ValueError:
        value = 0
    if value <= 0:
        raise LimitsConfigError(f"{name} : un entier strictement positif est attendu.")
    return value
