"""Résultats structurés des agents, revalidés par l'orchestrateur.

Module pur. Aucun champ de chemin ; tout champ en trop est refusé. Tout écart (absent, mauvais type,
champ en trop, bornes) mène à un Échec `error`.
"""

from __future__ import annotations

from typing import Annotated, Any, Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator


class TriageResult(BaseModel):
    """Verdict du tri : `needs_info` porte 1 à 5 questions, `ready` aucune (règle posée au ticket 03)."""

    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    verdict: Literal["ready", "needs_info"]
    questions: list[Annotated[str, Field(min_length=1, max_length=500)]] = Field(max_length=5)

    @model_validator(mode="after")
    def _questions_match_verdict(self) -> TriageResult:
        if self.verdict == "needs_info" and not self.questions:
            raise ValueError("needs_info exige de 1 à 5 questions")
        if self.verdict == "ready" and self.questions:
            raise ValueError("ready n'a aucune question")
        return self


class ReportResult(BaseModel):
    """Résumé de l'agent Rapport, publié en commentaire à la livraison."""

    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    summary: str = Field(min_length=1, max_length=2_000)


class Critique(BaseModel):
    """Une critique du juge : endroit (page ou section), problème, correction attendue."""

    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    location: str = Field(min_length=1, max_length=200)
    problem: str = Field(min_length=1, max_length=1_000)
    fix: str = Field(min_length=1, max_length=1_000)


class ReviewResult(BaseModel):
    """Verdict du juge : `needs_fixes` porte 1 à 5 critiques, `satisfied` aucune (règle posée au
    ticket 07)."""

    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    verdict: Literal["satisfied", "needs_fixes"]
    critiques: list[Critique] = Field(max_length=5)


def review_comment(result: ReviewResult, *, retouch_count: int) -> str:
    """Commentaire signé `reviewer` : critiques numérotées, ou « Relecture satisfaisante »."""
    raise NotImplementedError


def output_schema(model: type[BaseModel]) -> dict[str, Any]:
    """Schéma JSON du résultat structuré, passé au SDK."""
    return model.model_json_schema()
