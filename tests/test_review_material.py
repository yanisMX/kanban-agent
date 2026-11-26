"""Étape 4, ticket 06 : matière du juge (`LocalCardFiles.review_material`, `render_pages`).

Les vrais pandoc et Typst tournent sur un dossier temporaire (seam 5). Un faux `typst`, placé devant
le vrai dans le `PATH`, sert aux seuls tests qui ont besoin de pages de taille choisie.
"""

from __future__ import annotations

import asyncio
import os
import stat
import struct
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


def test_a_rendering_over_its_time_is_killed(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    pidfile = tmp_path / "pid"
    bindir = tmp_path / "slow"
    bindir.mkdir()
    script = bindir / "pandoc"
    script.write_text(f'#!/bin/sh\necho $$ > "{pidfile}"\nexec sleep 30\n')
    script.chmod(script.stat().st_mode | stat.S_IXUSR)
    monkeypatch.setenv("PATH", f"{bindir}{os.pathsep}{os.environ['PATH']}")
    files = LocalCardFiles(tmp_path / "cards", convert_timeout=0.5)
    (files.workdir(1) / "rapport.md").write_text(SHORT, encoding="utf-8")
    refused(files, "pdf")
    pid = int(pidfile.read_text())
    try:
        os.kill(pid, 0)
    except ProcessLookupError:
        return
    raise AssertionError("le processus de rendu tourne encore après le délai")
