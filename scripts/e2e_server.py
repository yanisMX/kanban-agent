"""Serveur de bout en bout léger : vrai serveur, faux vérificateur, HTTPS local."""

from collections.abc import Sequence
from pathlib import Path

from starlette.applications import Starlette


def build_app(work: Path, dist: Path) -> Starlette:
    raise NotImplementedError


def main(argv: Sequence[str]) -> int:
    raise NotImplementedError
