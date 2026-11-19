"""Résultats structurés des agents, revalidés par l'orchestrateur.

Module pur. Aucun champ de chemin ; tout champ en trop est refusé. Tout écart (absent, mauvais type,
champ en trop, bornes) mène à un Échec `error`.
"""

from __future__ import annotations

from typing import Annotated, Any, Literal

from pydantic import BaseModel, ConfigDict, Field


class TriageResult(BaseModel):
    """Verdict du tri : `needs_info` porte 1 à 5 questions, `ready` aucune (règle posée au ticket 03)."""

    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    verdict: Literal["ready", "needs_info"]
    questions: list[Annotated[str, Field(min_length=1, max_length=500)]] = Field(max_length=5)


class ReportResult(BaseModel):
    """Résumé de l'agent Rapport, publié en commentaire à la livraison."""

    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    summary: str = Field(min_length=1, max_length=2_000)


def output_schema(model: type[BaseModel]) -> dict[str, Any]:
    """Schéma JSON du résultat structuré, passé au SDK."""
    raise NotImplementedError
