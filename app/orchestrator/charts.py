"""Graphiques du rapport : lecture, validation et réécriture des blocs `chart` (module pur)."""

from typing import Literal


def expand_charts(markdown: str, *, target: Literal["image", "table"], nonce: str) -> str:
    """Réécrit les blocs de graphique du Markdown (squelette, rempli au ticket 04)."""
    raise NotImplementedError
