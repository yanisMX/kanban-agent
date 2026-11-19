"""Conversion isolée de rapport.md en PDF (pandoc puis Typst) ou en Word (pandoc)."""

from __future__ import annotations

from pathlib import Path
from typing import Literal, Protocol

from app.orchestrator.ports import DeliveryError


class Converter(Protocol):
    """Convertit `rapport.md` du dossier en `rapport.<fmt>` ; lève `ConversionError`."""

    async def __call__(self, card_dir: Path, fmt: Literal["pdf", "docx"], *, timeout: float) -> None: ...


class ConversionError(DeliveryError):
    """Conversion en échec ou trop longue."""


async def convert_report(card_dir: Path, fmt: Literal["pdf", "docx"], *, timeout: float) -> None:
    """pandoc `--sandbox` puis Typst `--root` sur le dossier ; durée totale bornée par `timeout`."""
    raise NotImplementedError
