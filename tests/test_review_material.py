"""Étape 4, ticket 06 : matière du juge (`LocalCardFiles.review_material`, `render_pages`).

Les vrais pandoc et Typst tournent sur un dossier temporaire (seam 5). Un faux `typst`, placé devant
le vrai dans le `PATH`, sert aux seuls tests qui ont besoin de pages de taille choisie.
"""

from __future__ import annotations

import asyncio
import os
import shutil
import socket
import stat
import struct
import time
from collections.abc import Iterator
from pathlib import Path
from typing import Any

import pytest

from app.orchestrator.card_files import LocalCardFiles
from app.orchestrator.conversion import render_pages
from app.orchestrator.ports import DeliveryError, ReviewMaterial

PNG_SIGNATURE = b"\x89PNG\r\n\x1a\n"
MAX_PAGES = 10
PPI = 100
LETTER_WIDTH_AT_PPI = 850  # pandoc → Typst compose du papier Letter : 8,5 pouces
ROOMY_WIDTH = 860

SHORT = "# Titre du rapport\n\nUn paragraphe.\n"
LONG = "# Rapport long\n\n" + "\n\n".join(f"Ligne numéro {n} du rapport." for n in range(500)) + "\n"
CHART = (
    '{"type": "bar", "title": "Prix", "labels": ["A", "B", "C"], '
    '"series": [{"name": "2026", "values": [5, 7.5, 9]}]}'
)
CHART_REPORT = f"# Rapport\n\nAvant.\n\n```chart\n{CHART}\n```\n\nAprès.\n"


def card(tmp_path: Path, report: str | None = None) -> tuple[LocalCardFiles, Path]:
    files = LocalCardFiles(tmp_path / "cards")
    folder = files.workdir(1)
    if report is not None:
        (folder / "rapport.md").write_text(report, encoding="utf-8")
    return files, folder


def material(files: LocalCardFiles, fmt: Any) -> ReviewMaterial:
    return asyncio.run(files.review_material(1, fmt))


def refused(files: LocalCardFiles, fmt: Any = "md") -> DeliveryError:
    try:
        material(files, fmt)
    except DeliveryError as error:
        return error
    raise AssertionError("DeliveryError attendu : la matière a été préparée")


def png_width(page: bytes) -> int:
    assert page.startswith(PNG_SIGNATURE)
    return int(struct.unpack(">I", page[16:20])[0])


def fake_typst(tmp_path: Path, monkeypatch: pytest.MonkeyPatch, body: str) -> None:
    """Remplace `typst` par un script ; `$last` est le motif de sortie des pages."""
    bindir = tmp_path / "fake-typst"
    bindir.mkdir()
    script = bindir / "typst"
    script.write_text(
        f'#!/bin/sh\nfor last; do :; done\npage() {{ echo "$last" | sed "s/{{[^}}]*}}/$1/"; }}\n{body}\n'
    )
    script.chmod(script.stat().st_mode | stat.S_IXUSR)
    monkeypatch.setenv("PATH", f"{bindir}{os.pathsep}{os.environ['PATH']}")


# --- pages : plafond, format, formats de livrable ---


def test_a_long_pdf_report_gives_at_most_ten_pages(tmp_path: Path) -> None:
    files, _ = card(tmp_path, LONG)
    pages = material(files, "pdf").pages
    assert len(pages) == MAX_PAGES
    assert all(page.startswith(PNG_SIGNATURE) for page in pages)


def test_a_short_pdf_report_gives_its_one_page(tmp_path: Path) -> None:
    files, _ = card(tmp_path, SHORT)
    assert len(material(files, "pdf").pages) == 1


def test_a_docx_report_is_judged_on_its_typst_pages(tmp_path: Path) -> None:
    files, folder = card(tmp_path, LONG)
    pages = material(files, "docx").pages
    assert len(pages) == MAX_PAGES
    assert all(page.startswith(PNG_SIGNATURE) for page in pages)
    assert not (folder / "rapport.docx").exists()  # le Word n'est pas produit pour le juge


def test_pages_are_rendered_at_the_capped_resolution(tmp_path: Path) -> None:
    files, _ = card(tmp_path, SHORT)
    width = png_width(material(files, "pdf").pages[0])
    assert 0 < width <= ROOMY_WIDTH


def test_a_markdown_report_gives_no_page_and_starts_no_renderer(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    launched: list[str] = []
    real_exec = asyncio.create_subprocess_exec

    async def spy(*argv: str, **kwargs: Any) -> asyncio.subprocess.Process:
        launched.append(argv[0])
        return await real_exec(*argv, **kwargs)

    monkeypatch.setattr(asyncio, "create_subprocess_exec", spy)
    files, _ = card(tmp_path, LONG)
    result = material(files, "md")
    assert result.pages == ()
    assert result.report.startswith("# Rapport long")
    assert launched == []


def test_pages_come_in_order_and_a_page_over_three_megabytes_is_left_out(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    fake_typst(
        tmp_path,
        monkeypatch,
        'printf "premiere" > "$(page 1)"\n'
        'head -c 4000000 /dev/zero > "$(page 2)"\n'
        'printf "troisieme" > "$(page 3)"\n'
        'head -c 2900000 /dev/zero > "$(page 4)"',
    )
    files, _ = card(tmp_path, SHORT)
    pages = material(files, "pdf").pages
    assert len(pages) == 3
    assert pages[0] == b"premiere"
    assert pages[1] == b"troisieme"
    assert len(pages[2]) == 2_900_000


def test_the_renderer_takes_its_page_and_resolution_limits_from_the_caller(tmp_path: Path) -> None:
    _, folder = card(tmp_path, LONG)
    pages = asyncio.run(render_pages(folder, timeout=60.0, max_pages=3, ppi=50))
    assert len(pages) == 3
    assert all(0 < png_width(page) <= LETTER_WIDTH_AT_PPI // 2 + 10 for page in pages)


# --- le rapport lu par le juge ---


def test_a_report_over_fifty_thousand_characters_is_cut_and_says_so(tmp_path: Path) -> None:
    text = "a" * 40_000 + "MILIEU" + "b" * 14_000 + "FIN-DU-RAPPORT"
    files, _ = card(tmp_path, text)
    shown = material(files, "md").report
    assert "MILIEU" in shown
    assert "FIN-DU-RAPPORT" not in shown
    assert "tronqué" in shown
    assert len(shown) < 50_000 + 200


def test_a_report_of_exactly_fifty_thousand_characters_is_kept_whole(tmp_path: Path) -> None:
    text = "c" * 50_000
    assert len(text) == 50_000
    files, _ = card(tmp_path, text)
    shown = material(files, "md").report
    assert shown == text


def test_chart_notes_give_one_line_per_chart_block(tmp_path: Path) -> None:
    bad = '{"type": "scatter"}'
    report = f"# R\n\n```chart\n{CHART}\n```\n\n```chart\n{bad}\n```\n"
    files, _ = card(tmp_path, report)
    notes = material(files, "md").chart_notes
    assert len(notes) == 2
    assert notes[0].startswith("Graphique 1")
    assert notes[1].startswith("Graphique 2")
    assert notes[0] != notes[1]


def test_a_report_without_chart_has_no_chart_note(tmp_path: Path) -> None:
    files, _ = card(tmp_path, SHORT)
    assert material(files, "md").chart_notes == ()


def test_a_pdf_report_with_a_chart_gives_pages_and_a_note(tmp_path: Path) -> None:
    files, _ = card(tmp_path, CHART_REPORT)
    result = material(files, "pdf")
    assert len(result.pages) == 1
    assert len(result.chart_notes) == 1
    assert "Avant." in result.report
    assert "```chart" in result.report  # la source de l'agent, non réécrite


# --- refus du rapport ---


def test_a_missing_report_is_refused(tmp_path: Path) -> None:
    files, _ = card(tmp_path)
    refused(files, "md")
    refused(files, "pdf")


def test_a_symbolic_link_report_is_refused(tmp_path: Path) -> None:
    files, folder = card(tmp_path)
    secret = tmp_path / "secret.txt"
    secret.write_text("secret", encoding="utf-8")
    (folder / "rapport.md").symlink_to(secret)
    for fmt in ("md", "pdf", "docx"):
        refused(files, fmt)


def test_a_report_over_the_size_limit_is_refused(tmp_path: Path) -> None:
    files = LocalCardFiles(tmp_path / "cards", max_report_bytes=100)
    (files.workdir(1) / "rapport.md").write_text("x" * 101, encoding="utf-8")
    refused(files, "md")
    refused(files, "pdf")


def test_a_directory_named_report_is_refused(tmp_path: Path) -> None:
    files, folder = card(tmp_path)
    (folder / "rapport.md").mkdir()
    refused(files, "md")
    refused(files, "pdf")


# --- confinement (R-001) et propreté de la carte ---


@pytest.mark.parametrize("fmt", ["pdf", "docx"])
def test_preparing_the_material_writes_nothing_in_the_card_folder(tmp_path: Path, fmt: str) -> None:
    files, folder = card(tmp_path, CHART_REPORT)
    material(files, fmt)
    assert sorted(path.name for path in folder.iterdir()) == ["rapport.md"]


def test_a_markdown_material_writes_nothing_in_the_card_folder(tmp_path: Path) -> None:
    files, folder = card(tmp_path, CHART_REPORT)
    material(files, "md")
    assert sorted(path.name for path in folder.iterdir()) == ["rapport.md"]


def test_pages_are_rendered_outside_the_card_folder_and_removed(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    outputs: list[Path] = []
    real_exec = asyncio.create_subprocess_exec

    async def spy(*argv: str, **kwargs: Any) -> asyncio.subprocess.Process:
        if argv[0] == "typst":
            outputs.append(Path(argv[-1]))
        return await real_exec(*argv, **kwargs)

    monkeypatch.setattr(asyncio, "create_subprocess_exec", spy)
    files, folder = card(tmp_path, SHORT)
    material(files, "pdf")
    assert len(outputs) == 1
    target = outputs[0].parent
    assert not target.resolve().is_relative_to(folder.resolve())
    assert not target.exists()


def test_pandoc_data_planted_in_the_card_has_no_effect_on_the_pages(tmp_path: Path) -> None:
    files, folder = card(tmp_path, SHORT)
    side_effect = tmp_path / "init-ran"
    for relative in (".pandoc", ".local/share/pandoc"):
        data = folder / relative
        (data / "templates").mkdir(parents=True)
        (data / "init.lua").write_text(f'os.execute("touch {side_effect}")\n')
        (data / "templates" / "default.typst").write_text("MARQUEUR-SECRET-7f3a\n$body$\n")
    pages = material(files, "pdf").pages
    assert len(pages) == 1
    assert not side_effect.exists(), "un init.lua écrit dans la carte a été exécuté par pandoc"


def test_the_renderers_run_with_a_home_outside_the_card(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    launches: list[dict[str, Any]] = []
    real_exec = asyncio.create_subprocess_exec

    async def spy(*argv: str, **kwargs: Any) -> asyncio.subprocess.Process:
        launches.append({"tool": argv[0], **kwargs})
        return await real_exec(*argv, **kwargs)

    monkeypatch.setattr(asyncio, "create_subprocess_exec", spy)
    monkeypatch.setenv("KANBAN_TOKEN_USER", "jeton-secret-a-ne-pas-fuir")
    files, folder = card(tmp_path, SHORT)
    material(files, "pdf")
    typst = [launch for launch in launches if launch["tool"] == "typst"]
    assert len(typst) == 1
    env = typst[0]["env"]
    assert not Path(env["HOME"]).resolve().is_relative_to(folder.resolve())
    assert "jeton-secret-a-ne-pas-fuir" not in env.values()


# --- délai ---


def test_a_tiny_timeout_is_refused_as_a_delivery_error(tmp_path: Path) -> None:
    files = LocalCardFiles(tmp_path / "cards", convert_timeout=0.001)
    (files.workdir(1) / "rapport.md").write_text(SHORT, encoding="utf-8")
    refused(files, "pdf")


@pytest.mark.factory_green_ok(reason="test de durée réécrit : le code tue déjà le processus")
def test_a_rendering_over_its_time_is_killed(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """Le PID vient de l'objet `Process` : il ne dépend pas de la vitesse d'un script sous charge."""
    started: list[asyncio.subprocess.Process] = []
    real_exec = asyncio.create_subprocess_exec

    async def spy(*argv: str, **kwargs: Any) -> asyncio.subprocess.Process:
        process = await real_exec(*argv, **kwargs)
        started.append(process)
        return process

    monkeypatch.setattr(asyncio, "create_subprocess_exec", spy)
    bindir = tmp_path / "slow"
    bindir.mkdir()
    script = bindir / "pandoc"
    script.write_text("#!/bin/sh\nexec sleep 30\n")
    script.chmod(script.stat().st_mode | stat.S_IXUSR)
    monkeypatch.setenv("PATH", f"{bindir}{os.pathsep}{os.environ['PATH']}")
    files = LocalCardFiles(tmp_path / "cards", convert_timeout=2.0)
    (files.workdir(1) / "rapport.md").write_text(SHORT, encoding="utf-8")
    begun = time.monotonic()
    refused(files, "pdf")
    assert time.monotonic() - begun < 15, "le processus n'a pas été tué au délai"
    assert started, "aucun processus lancé"
    for process in started:
        assert process.returncode is not None, "le processus de rendu n'est pas terminé après le délai"
        try:
            os.kill(process.pid, 0)
        except ProcessLookupError:
            continue
        raise AssertionError("le processus de rendu tourne encore après le délai")


# --- durcissement 5, ticket 01 : pages bornées en Python, noms inattendus ignorés ---

TWELVE_PAGES = "".join(f'printf "p{n}" > "$(page {n})"\n' for n in range(1, 13))
EXPECTED_TEN = [f"p{n}".encode() for n in range(1, 11)]


def test_twelve_pages_written_by_typst_give_the_first_ten_in_order(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    fake_typst(tmp_path, monkeypatch, TWELVE_PAGES)  # ce faux typst ignore --pages
    _, folder = card(tmp_path, SHORT)
    pages = asyncio.run(render_pages(folder, timeout=60.0, max_pages=10))
    assert pages == EXPECTED_TEN


def test_twelve_pages_written_by_typst_give_the_first_ten_to_the_judge(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    fake_typst(tmp_path, monkeypatch, TWELVE_PAGES)
    files, _ = card(tmp_path, SHORT)
    assert list(material(files, "pdf").pages) == EXPECTED_TEN


@pytest.mark.factory_green_ok(reason="le tri par numéro existe déjà ; le test garde l'ordre numérique")
def test_pages_are_ordered_by_number_not_by_name(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    fake_typst(
        tmp_path,
        monkeypatch,
        'printf "dix" > "$(page 10)"\nprintf "deux" > "$(page 02)"\n'
        'printf "neuf" > "$(page 9)"\nprintf "un" > "$(page 1)"',
    )
    _, folder = card(tmp_path, SHORT)
    pages = asyncio.run(render_pages(folder, timeout=60.0, max_pages=10))
    assert pages == [b"un", b"deux", b"neuf", b"dix"]


def test_files_with_unexpected_names_are_ignored_without_error(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    fake_typst(
        tmp_path,
        monkeypatch,
        'printf "bonne" > "$(page 1)"\nprintf "x" > "$(page x)"\n'
        'printf "ar" > "$(dirname "$(page 1)")/autre.png"\n'
        'printf "arabe" > "$(page ٣)"',
    )
    _, folder = card(tmp_path, SHORT)
    try:
        pages = asyncio.run(render_pages(folder, timeout=60.0, max_pages=10))
    except ValueError as error:
        raise AssertionError("un nom de page inattendu a levé ValueError") from error
    assert pages == [b"bonne"]


def test_a_heavy_page_among_the_first_ten_does_not_let_page_eleven_in(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    heavy = 'head -c 4000000 /dev/zero > "$(page 3)"\n'
    body = "".join(f'printf "p{n}" > "$(page {n})"\n' for n in range(1, 13) if n != 3) + heavy
    fake_typst(tmp_path, monkeypatch, body)
    _, folder = card(tmp_path, SHORT)
    pages = asyncio.run(render_pages(folder, timeout=60.0, max_pages=10))
    assert pages == [b"p1", b"p2"] + [f"p{n}".encode() for n in range(4, 11)]


# --- rapport hostile sur le chemin du rendu des pages ---


@pytest.fixture
def listener() -> Iterator[socket.socket]:
    server = socket.socket()
    server.bind(("127.0.0.1", 0))
    server.listen(5)
    server.setblocking(False)
    yield server
    server.close()


def _tiny_png() -> bytes:
    import zlib

    def chunk(kind: bytes, data: bytes) -> bytes:
        body = kind + data
        return struct.pack(">I", len(data)) + body + struct.pack(">I", zlib.crc32(body))

    rows = b"".join(b"\x00" + b"\xff\x00\x00" * 2 for _ in range(2))
    header = struct.pack(">IIBBBBB", 2, 2, 8, 2, 0, 0, 0)
    return (
        PNG_SIGNATURE
        + chunk(b"IHDR", header)
        + chunk(b"IDAT", zlib.compress(rows))
        + chunk(b"IEND", b"")
    )


@pytest.mark.factory_green_ok(reason="la chaîne pandoc → Typst est partagée avec convert_report")
def test_a_hostile_report_gives_pages_without_planted_images_or_connections(
    tmp_path: Path, listener: socket.socket, monkeypatch: pytest.MonkeyPatch
) -> None:
    files, folder = card(tmp_path)
    png = _tiny_png()
    zeros = "0" * 32
    (folder / "chart.png").write_bytes(png)
    (folder / f".graphiques-{zeros}").mkdir()
    (folder / f".graphiques-{zeros}" / "1.png").write_bytes(png)
    secret = tmp_path / "secret.txt"
    secret.write_text("SECRET")
    port = listener.getsockname()[1]
    report = (
        f'# Rapport piégé\n\nTEXTE-VISIBLE-OK\n\n```{{=typst}}\n#read("{secret}")\n```\n\n'
        f"![alt-un](chart.png)\n\n![alt-deux](.graphiques-{zeros}/1.png)\n\n"
        "![alt-trois](data:image/png;base64,iVBORw0KGgo=)\n\n"
        f"![alt-quatre](http://127.0.0.1:{port}/x.png)\n\n"
        f"```chart\n{CHART}\n```\n"
    )
    (folder / "rapport.md").write_text(report, encoding="utf-8")
    capture = tmp_path / "captured.typ"
    real = shutil.which("typst")
    assert real is not None
    bindir = tmp_path / "wrappers"
    bindir.mkdir()
    script = bindir / "typst"
    script.write_text(
        '#!/bin/sh\nfor a in "$@"; do case "$a" in *.typ) cp "$a" "'
        + str(capture)
        + '";; esac; done\nexec "'
        + real
        + '" "$@"\n'
    )
    script.chmod(script.stat().st_mode | stat.S_IXUSR)
    monkeypatch.setenv("PATH", f"{bindir}{os.pathsep}{os.environ['PATH']}")
    pages = material(files, "pdf").pages
    assert len(pages) >= 1
    source = capture.read_text()
    assert "TEXTE-VISIBLE-OK" in source
    assert source.count("image(") == 1
    assert "chart.png" not in source and zeros not in source
    assert "#read" not in source and "data:" not in source
    try:
        listener.accept()
    except BlockingIOError:
        return
    raise AssertionError("le rendu a ouvert une connexion locale")
