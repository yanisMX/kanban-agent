"""Dossiers de cartes sur disque : satisfait `CardFiles`."""

from __future__ import annotations

import contextlib
import os
import secrets
import shutil
import stat
from pathlib import Path

from app.kanban.model import OutputFormat
from app.orchestrator.charts import expand_charts
from app.orchestrator.conversion import Converter, PageRenderer, convert_report, render_pages
from app.orchestrator.ports import DeliveryError, ReviewMaterial

_MAX_LISTED = 20
_MAX_NAME = 100
_MAX_REVIEW_CHARS = 50_000
_MAX_PAGES = 10
_PAGE_PPI = 100


class LocalCardFiles:
    """Un dossier `root/<card_id>/` par carte, créé en 0700, jamais vidé."""

    def __init__(
        self,
        root: Path,
        *,
        convert: Converter = convert_report,
        render: PageRenderer = render_pages,
        convert_timeout: float = 60.0,
        max_report_bytes: int = 2_000_000,
    ) -> None:
        self._root = root
        self._convert = convert
        self._render = render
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
        for stale in ("rapport.pdf", "rapport.docx", "livrable.md"):
            (folder / stale).unlink(missing_ok=True)
        report = folder / "rapport.md"
        if report.is_symlink() or not report.is_file():
            raise DeliveryError("rapport.md absent ou irrégulier.")
        if report.stat().st_size > self._max_report_bytes:
            raise DeliveryError("rapport.md trop volumineux.")
        if fmt == "md":
            self._write_derived_markdown(folder, report)
            return
        await self._convert(folder, fmt, timeout=self._convert_timeout)

    def _write_derived_markdown(self, folder: Path, report: Path) -> None:
        """`livrable.md` : `rapport.md` avec les graphiques en tableaux ; `rapport.md` reste intact."""
        flags = os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK | os.O_CLOEXEC
        try:
            descriptor = os.open(report, flags)
        except OSError:
            raise DeliveryError("rapport.md absent ou irrégulier.") from None
        with os.fdopen(descriptor, "rb") as source:
            info = os.fstat(source.fileno())
            if not stat.S_ISREG(info.st_mode) or info.st_size > self._max_report_bytes:
                raise DeliveryError("rapport.md absent, irrégulier ou trop volumineux.")
            text = source.read().decode("utf-8", errors="replace")
        derived = expand_charts(text, target="table", nonce=secrets.token_hex(16)).markdown
        # Fichier temporaire au nom aléatoire, créé exclusivement sans suivre de lien, puis remplacé.
        temporary = folder / f".livrable-{secrets.token_hex(16)}.tmp"
        try:
            out = os.open(
                temporary, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW | os.O_CLOEXEC, 0o600
            )
            with os.fdopen(out, "wb") as target:
                target.write(derived.encode("utf-8"))
            os.replace(temporary, folder / "livrable.md")
        except OSError:
            raise DeliveryError("livrable.md impossible à écrire.") from None
        finally:
            with contextlib.suppress(OSError):
                temporary.unlink(missing_ok=True)

    def remove(self, card_id: int) -> None:
        """Efface le dossier de la carte s'il existe ; ne suit aucun lien ; absent : rien."""
        folder = self._root / str(int(card_id))
        if folder.is_symlink() or (folder.exists() and not folder.is_dir()):
            folder.unlink()
        elif folder.is_dir():
            shutil.rmtree(folder)

    def deliverable(self, card_id: int, fmt: OutputFormat) -> Path | None:
        folder = self._root / str(int(card_id))
        if not folder.is_dir():
            return None
        path = folder / ("livrable.md" if fmt == "md" else f"rapport.{fmt}")
        if path.is_symlink() or not path.is_file():
            return None
        if not path.resolve().is_relative_to(folder.resolve()):
            return None
        return path

    async def review_material(self, card_id: int, fmt: OutputFormat) -> ReviewMaterial:
        """Rapport borné, notes de graphiques et pages rendues (aucune pour md)."""
        folder = self.workdir(card_id)
        text = self._read_report(folder / "rapport.md")
        notes = expand_charts(text, target="table", nonce=secrets.token_hex(16)).notes
        if len(text) > _MAX_REVIEW_CHARS:
            text = text[:_MAX_REVIEW_CHARS] + "\n[… rapport tronqué]"
        pages: tuple[bytes, ...] = ()
        if fmt != "md":
            rendered = await self._render(
                folder, timeout=self._convert_timeout, max_pages=_MAX_PAGES, ppi=_PAGE_PPI
            )
            pages = tuple(rendered)
        return ReviewMaterial(report=text, chart_notes=notes, pages=pages)

    def _read_report(self, report: Path) -> str:
        flags = os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK | os.O_CLOEXEC
        try:
            descriptor = os.open(report, flags)
        except OSError:
            raise DeliveryError("rapport.md absent ou irrégulier.") from None
        try:
            info = os.fstat(descriptor)
            if not stat.S_ISREG(info.st_mode) or info.st_size > self._max_report_bytes:
                raise DeliveryError("rapport.md absent, irrégulier ou trop volumineux.")
        except BaseException:
            os.close(descriptor)
            raise
        with os.fdopen(descriptor, "rb") as source:
            return source.read().decode("utf-8", errors="replace")
