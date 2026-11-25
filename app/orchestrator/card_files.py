"""Dossiers de cartes sur disque : satisfait `CardFiles`."""

from __future__ import annotations

import os
from pathlib import Path

from app.kanban.model import OutputFormat
from app.orchestrator.conversion import Converter, convert_report
from app.orchestrator.ports import DeliveryError, ReviewMaterial

_MAX_LISTED = 20
_MAX_NAME = 100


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
        self._root = root
        self._convert = convert
        self._convert_timeout = convert_timeout
        self._max_report_bytes = max_report_bytes

    def workdir(self, card_id: int) -> Path:
        folder = self._root / str(int(card_id))
        folder.mkdir(parents=True, exist_ok=True)
        folder.chmod(0o700)
        return folder

    def listing(self, card_id: int) -> list[str]:
        folder = self._root / str(int(card_id))
        if not folder.is_dir():
            return []
        names: list[str] = []
        for current, _dirs, files in os.walk(folder):
            for name in files:
                path = Path(current) / name
                if path.is_symlink() or not path.is_file():
                    continue
                names.append(path.relative_to(folder).as_posix())
        names.sort()
        shown = [name[:_MAX_NAME] for name in names[:_MAX_LISTED]]
        if len(names) > _MAX_LISTED:
            shown.append(f"… {len(names) - _MAX_LISTED} autres")
        return shown

    async def deliver(self, card_id: int, fmt: OutputFormat) -> None:
        folder = self.workdir(card_id)
        for stale in ("rapport.pdf", "rapport.docx"):
            (folder / stale).unlink(missing_ok=True)
        report = folder / "rapport.md"
        if report.is_symlink() or not report.is_file():
            raise DeliveryError("rapport.md absent ou irrégulier.")
        if report.stat().st_size > self._max_report_bytes:
            raise DeliveryError("rapport.md trop volumineux.")
        if fmt == "md":
            return
        await self._convert(folder, fmt, timeout=self._convert_timeout)

    def deliverable(self, card_id: int, fmt: OutputFormat) -> Path | None:
        folder = self._root / str(int(card_id))
        if not folder.is_dir():
            return None
        path = folder / f"rapport.{fmt}"
        if path.is_symlink() or not path.is_file():
            return None
        if not path.resolve().is_relative_to(folder.resolve()):
            return None
        return path

    async def review_material(self, card_id: int, fmt: OutputFormat) -> ReviewMaterial:
        """Rapport borné, notes de graphiques et pages rendues (aucune pour md) ; ticket 06."""
        raise NotImplementedError
