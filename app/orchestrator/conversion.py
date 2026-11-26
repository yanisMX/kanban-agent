"""Conversion isolée de rapport.md en PDF (pandoc puis Typst) ou en Word (pandoc)."""

from __future__ import annotations

import asyncio
import contextlib
import json
import logging
import os
import re
import secrets
import shutil
import stat
import sys
import tempfile
from collections.abc import Mapping
from pathlib import Path
from typing import Literal, Protocol

from app.orchestrator.charts import ChartImage, expand_charts
from app.orchestrator.ports import DeliveryError


class Converter(Protocol):
    """Convertit `rapport.md` du dossier en `rapport.<fmt>` ; lève `ConversionError`."""

    async def __call__(self, card_dir: Path, fmt: Literal["pdf", "docx"], *, timeout: float) -> None: ...


class PageRenderer(Protocol):
    """Rend les premières pages du livrable en PNG, pour le juge."""

    async def __call__(
        self, card_dir: Path, *, timeout: float, max_pages: int, ppi: int
    ) -> list[bytes]: ...


class ConversionError(DeliveryError):
    """Conversion en échec ou trop longue."""


_LUA_FILTER = Path(__file__).with_name("no_images.lua")
_CHART_DRAW = Path(__file__).with_name("chart_draw.py")
_MAX_REPORT_BYTES = 2_000_000
_READ = "markdown"
_LOG_LIMIT = 500
logger = logging.getLogger(__name__)


async def _run(
    argv: list[str],
    cwd: Path,
    home: Path,
    *,
    extra_env: Mapping[str, str] | None = None,
    stdin_data: bytes | None = None,
) -> None:
    # `--data-dir` (pandoc) et XDG_DATA_HOME pointent un dossier vide hors de la carte : pandoc ne lit
    # ni `init.lua` ni gabarit écrits par l'agent. HOME est ce même dossier vide, jamais la carte :
    # `--data-dir` fait ignorer à pandoc les dossiers de données basés sur HOME, et aucun autre
    # outil ne doit lire de configuration dans un dossier que l'agent peut écrire.
    env = {
        "PATH": os.environ.get("PATH", ""),
        "HOME": str(home),
        "XDG_DATA_HOME": str(home),
        "LANG": "C.UTF-8",
        **(extra_env or {}),
    }
    try:
        process = await asyncio.create_subprocess_exec(
            *argv,
            cwd=cwd,
            env=env,
            stdin=asyncio.subprocess.DEVNULL if stdin_data is None else asyncio.subprocess.PIPE,
            stdout=asyncio.subprocess.DEVNULL,
            stderr=asyncio.subprocess.PIPE,
        )
    except OSError as error:
        logger.warning("conversion impossible à lancer : %s", str(error)[:_LOG_LIMIT])
        raise ConversionError("Conversion impossible.") from None
    try:
        _, stderr = await process.communicate(stdin_data)
    except BaseException:
        # Délai dépassé ou annulation : le processus est tué avant de repartir.
        with contextlib.suppress(ProcessLookupError):
            process.kill()
        await process.wait()
        raise
    if process.returncode != 0:
        logger.warning(
            "%s a échoué (%s) : %s",
            argv[0],
            process.returncode,
            stderr.decode(errors="replace")[:_LOG_LIMIT],
        )
        raise ConversionError("La conversion a échoué.")


def _read_report(card_dir: Path) -> str:
    """Lit `rapport.md` sans suivre de lien : fichier régulier de 2 Mo au plus."""
    descriptor = os.open(
        card_dir / "rapport.md", os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK | os.O_CLOEXEC
    )
    with os.fdopen(descriptor, "rb") as report:
        info = os.fstat(report.fileno())
        if not stat.S_ISREG(info.st_mode) or info.st_size > _MAX_REPORT_BYTES:
            raise ConversionError("rapport.md absent, irrégulier ou trop volumineux.")
        return report.read().decode("utf-8", errors="replace")


async def _draw_charts(images: tuple[ChartImage, ...], folder: Path) -> list[str]:
    """Dessine les graphiques dans un processus isolé ; rend la liste exacte des chemins dessinés."""
    payload = {
        "charts": [
            {"file": Path(image.name).name, "spec": image.spec.model_dump(mode="json")}
            for image in images
        ]
    }
    # Dossier vide, distinct de celui de pandoc : matplotlib y écrit son cache de polices (R-001).
    with tempfile.TemporaryDirectory(prefix="draw-empty-") as empty_name:
        empty = Path(empty_name)
        await _run(
            [sys.executable, "-I", str(_CHART_DRAW), str(folder)],
            empty,
            empty,
            extra_env={"MPLCONFIGDIR": empty_name, "MPLBACKEND": "Agg"},
            stdin_data=json.dumps(payload).encode(),
        )
    drawn: list[str] = []
    for image in images:
        produced = folder / Path(image.name).name
        if produced.is_symlink() or not produced.is_file():
            raise ConversionError("La conversion a échoué.")
        drawn.append(image.name)
    return drawn


async def _convert(
    card_dir: Path,
    fmt: Literal["pdf", "docx"],
    pages: tuple[Path, int, int] | None = None,
) -> None:
    """`pages` = (dossier de sortie, nombre max, ppi) : rend des PNG au lieu du livrable."""
    nonce = secrets.token_hex(16)
    expansion = expand_charts(_read_report(card_dir), target="image", nonce=nonce)
    folder = card_dir / f".graphiques-{nonce}"
    folder.mkdir(mode=0o700)  # exclusif : le nom n'existe pas, l'agent ne peut pas le préparer
    try:
        (folder / "source.md").write_text(expansion.markdown, encoding="utf-8")
        admitted = await _draw_charts(expansion.images, folder) if expansion.images else []
        await _pandoc_and_typst(card_dir, fmt, f".graphiques-{nonce}/source.md", admitted, pages)
    finally:
        shutil.rmtree(folder, ignore_errors=True)


async def _pandoc_and_typst(
    card_dir: Path,
    fmt: Literal["pdf", "docx"],
    source: str,
    admitted: list[str],
    pages: tuple[Path, int, int] | None = None,
) -> None:
    images_env = {"KANBAN_IMAGES": ":".join(admitted)}
    with tempfile.TemporaryDirectory(prefix="conv-empty-") as empty_name:
        empty = Path(empty_name)
        common = [
            "pandoc",
            "--sandbox",
            "--data-dir",
            empty_name,
            "-f",
            _READ,
            "--lua-filter",
            str(_LUA_FILTER),
        ]
        if fmt == "docx" and pages is None:
            await _run(
                [*common, "-t", "docx", "-o", "rapport.docx.tmp", source],
                card_dir,
                empty,
                extra_env=images_env,
            )
            os.replace(card_dir / "rapport.docx.tmp", card_dir / "rapport.docx")
            return
        await _run(
            [*common, "-s", "-t", "typst", "-o", ".rapport.typ", source],
            card_dir,
            empty,
            extra_env=images_env,
        )
        # Cache de paquets vide, hors du dossier de la carte.
        if pages is not None:
            target, max_pages, ppi = pages
            output = ["--ppi", str(ppi), "--pages", f"1-{max_pages}", "--format", "png"]
            destination = str(target / "page-{0p}.png")
        else:
            output = ["--format", "pdf"]
            destination = "rapport.pdf.tmp"
        await _run(
            [
                "typst",
                "compile",
                "--root",
                str(card_dir),
                "--package-path",
                empty_name,
                "--package-cache-path",
                empty_name,
                "--ignore-system-fonts",
                *output,
                ".rapport.typ",
                destination,
            ],
            card_dir,
            empty,
        )
        if pages is None:
            os.replace(card_dir / "rapport.pdf.tmp", card_dir / "rapport.pdf")


async def convert_report(card_dir: Path, fmt: Literal["pdf", "docx"], *, timeout: float) -> None:
    """pandoc `--sandbox` puis Typst `--root` sur le dossier ; durée totale bornée par `timeout`."""
    try:
        async with asyncio.timeout(timeout):
            await _convert(card_dir, fmt)
    except TimeoutError:
        raise ConversionError("La conversion a dépassé sa durée maximale.") from None
    except OSError:
        raise ConversionError("La conversion a échoué.") from None
    finally:
        for leftover in (".rapport.typ", "rapport.docx.tmp", "rapport.pdf.tmp"):
            with contextlib.suppress(OSError):
                (card_dir / leftover).unlink(missing_ok=True)


_MAX_PAGE_BYTES = 3_000_000


async def render_pages(
    card_dir: Path, *, timeout: float, max_pages: int = 10, ppi: int = 100
) -> list[bytes]:
    """PNG des premières pages du rendu Typst, par numéro croissant, rendus hors de la carte."""
    try:
        async with asyncio.timeout(timeout):
            with tempfile.TemporaryDirectory(prefix="pages-") as target_name:
                target = Path(target_name)
                await _convert(card_dir, "pdf", (target, max_pages, ppi))
                rendered: list[bytes] = []
                numbered = [
                    (int(match.group(1)), path)
                    for path in target.iterdir()
                    if (match := re.fullmatch(r"page-([0-9]+)\.png", path.name))
                ]
                numbered.sort(key=lambda item: item[0])
                for _, page in numbered[:max_pages]:
                    if page.is_symlink() or not page.is_file():
                        continue
                    if page.stat().st_size > _MAX_PAGE_BYTES:
                        logger.warning("page de rendu omise : trop volumineuse")
                        continue
                    rendered.append(page.read_bytes())
                return rendered
    except TimeoutError:
        raise ConversionError("Le rendu a dépassé sa durée maximale.") from None
    except OSError:
        raise ConversionError("Le rendu a échoué.") from None
    finally:
        with contextlib.suppress(OSError):
            (card_dir / ".rapport.typ").unlink(missing_ok=True)
