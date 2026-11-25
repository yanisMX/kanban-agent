"""Graphiques du rapport : lecture, validation et réécriture des blocs `chart` (module pur)."""

from dataclasses import dataclass
from typing import Literal

from pydantic import BaseModel


class ChartSpec(BaseModel):
    """Description validée d'un graphique (squelette, rempli au ticket 04)."""


@dataclass(frozen=True)
class ChartImage:
    """Un graphique à dessiner (squelette)."""


@dataclass(frozen=True)
class ChartExpansion:
    """Résultat de `expand_charts` (squelette)."""


def expand_charts(markdown: str, *, target: Literal["image", "table"], nonce: str) -> ChartExpansion:
    """Réécrit les blocs de graphique du Markdown (squelette, rempli au ticket 04)."""
    raise NotImplementedError
