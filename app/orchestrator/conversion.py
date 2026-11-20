"""Conversion isolée de rapport.md en PDF (pandoc puis Typst) ou en Word (pandoc)."""

from __future__ import annotations

import asyncio
import contextlib
import logging
import os
import tempfile
from pathlib import Path
from typing import Literal, Protocol

from app.orchestrator.ports import DeliveryError


class Converter(Protocol):
    """Convertit `rapport.md` du dossier en `rapport.<fmt>` ; lève `ConversionError`."""

    async def __call__(self, card_dir: Path, fmt: Literal["pdf", "docx"], *, timeout: float) -> None: ...


class ConversionError(DeliveryError):
    """Conversion en échec ou trop longue."""


_LUA_FILTER = Path(__file__).with_name("no_images.lua")
_READ = "markdown"
_LOG_LIMIT = 500
logger = logging.getLogger(__name__)


async def _run(argv: list[str], card_dir: Path, home: Path) -> None:
    # `--data-dir` (pandoc) et XDG_DATA_HOME pointent un dossier vide hors de la carte : pandoc ne lit
    # ni `init.lua` ni gabarit écrits par l'agent. HOME est ce même dossier vide, jamais la carte :
    # `--data-dir` fait ignorer à pandoc les dossiers de données basés sur HOME, et aucun autre
    # outil ne doit lire de configuration dans un dossier que l'agent peut écrire.
    env = {
        "PATH": os.environ.get("PATH", ""),
        "HOME": str(home),
        "XDG_DATA_HOME": str(home),
        "LANG": "C.UTF-8",
    }
    try:
        process = await asyncio.create_subprocess_exec(
            *argv,
            cwd=card_dir,
            env=env,
            stdin=asyncio.subprocess.DEVNULL,
            stdout=asyncio.subprocess.DEVNULL,
            stderr=asyncio.subprocess.PIPE,
        )
    except OSError as error:
        logger.warning("conversion impossible à lancer : %s", str(error)[:_LOG_LIMIT])
        raise ConversionError("Conversion impossible.") from None
    try:
        _, stderr = await process.communicate()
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


async def _convert(card_dir: Path, fmt: Literal["pdf", "docx"]) -> None:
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
        if fmt == "docx":
            await _run([*common, "-t", "docx", "-o", "rapport.docx.tmp", "rapport.md"], card_dir, empty)
            os.replace(card_dir / "rapport.docx.tmp", card_dir / "rapport.docx")
            return
        await _run([*common, "-s", "-t", "typst", "-o", ".rapport.typ", "rapport.md"], card_dir, empty)
        # Cache de paquets vide, hors du dossier de la carte.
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
                "--format",
                "pdf",
                ".rapport.typ",
                "rapport.pdf.tmp",
            ],
            card_dir,
            empty,
        )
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
