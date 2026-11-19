"""Dossiers de cartes sur disque : satisfait `CardFiles`."""

from __future__ import annotations

from pathlib import Path

from app.kanban.model import OutputFormat
from app.orchestrator.conversion import Converter, convert_report


class LocalCardFiles:
    """Un dossier `root/<card_id>/` par carte, créé en 0700, jamais vidé."""

    def __init__(
        self,
        root: Path,
        *,
        convert: Converter = convert_report,
        convert_timeout: float = 60.0,
        max_report_bytes: int = 2_000_000,
    ) -> None:
        raise NotImplementedError

    def workdir(self, card_id: int) -> Path:
        raise NotImplementedError

    def listing(self, card_id: int) -> list[str]:
        raise NotImplementedError

    async def deliver(self, card_id: int, fmt: OutputFormat) -> None:
        raise NotImplementedError

    def deliverable(self, card_id: int, fmt: OutputFormat) -> Path | None:
        raise NotImplementedError
