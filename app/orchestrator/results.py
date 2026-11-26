"""Résultats structurés des agents, revalidés par l'orchestrateur.

Module pur. Aucun champ de chemin ; tout champ en trop est refusé. Tout écart (absent, mauvais type,
champ en trop, bornes) mène à un Échec `error`.
"""

from __future__ import annotations

from typing import Annotated, Any, Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator

from app.kanban.model import MAX_RETOUCHES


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
    """Verdict du juge : `needs_fixes` porte 1 à 5 critiques, `satisfied` aucune."""

    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    verdict: Literal["satisfied", "needs_fixes"]
    critiques: list[Critique] = Field(max_length=5)

    @model_validator(mode="after")
    def _critiques_match_verdict(self) -> ReviewResult:
        if self.verdict == "needs_fixes" and not self.critiques:
            raise ValueError("needs_fixes exige de 1 à 5 critiques")
        if self.verdict == "satisfied" and self.critiques:
            raise ValueError("satisfied n'a aucune critique")
        return self


_COMMENT_LIMIT = 10_000  # limite d'un commentaire du tableau


def _clip(line: str, room: int) -> str:
    return line if len(line) <= room else line[: room - 1] + "…"


# Les dix séparateurs de ligne de `str.splitlines`, chacun remplacé par une espace.
_LINE_BREAKS = str.maketrans(
    dict.fromkeys(
        ["\n", "\r", "\v", "\f", "\x1c", "\x1d", "\x1e", "\x85", "\u2028", "\u2029"],
        " ",
    )
)


def _flat(text: str) -> str:
    """Remplace chaque séparateur de ligne par une espace : le juge ne forge ni ligne ni en-tête."""
    return text.translate(_LINE_BREAKS)


def review_comment(result: ReviewResult, *, retouch_count: int) -> str:
    """Commentaire signé `reviewer` : critiques numérotées, ou « Relecture satisfaisante »."""
    if result.verdict == "satisfied":
        return "Relecture satisfaisante : aucune retouche demandée."
    if retouch_count < MAX_RETOUCHES:
        head = f"Relecture : retouche demandée ({retouch_count + 1} sur {MAX_RETOUCHES})."
    else:
        head = (
            f"Relecture : plafond de {MAX_RETOUCHES} retouches atteint ; critiques restantes, "
            "à traiter par l'utilisateur :"
        )
    room = (_COMMENT_LIMIT - len(head) - len(result.critiques)) // max(len(result.critiques), 1)
    lines = [
        _clip(
            f"{n}. [{_flat(c.location)}] {_flat(c.problem)} — Correction attendue : {_flat(c.fix)}",
            room,
        )
        for n, c in enumerate(result.critiques, start=1)
    ]
    return "\n".join([head, *lines])


def output_schema(model: type[BaseModel]) -> dict[str, Any]:
    """Schéma JSON du résultat structuré, passé au SDK."""
    return model.model_json_schema()
