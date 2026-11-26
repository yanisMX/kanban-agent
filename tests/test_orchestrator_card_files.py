"""Ticket 05 : `LocalCardFiles` sur un dossier temporaire (dossier de carte, liste, livrable)."""

from __future__ import annotations

import asyncio
import os
import stat
from pathlib import Path
from typing import Any

import pytest

from app.orchestrator.card_files import LocalCardFiles
from app.orchestrator.ports import DeliveryError


def deliver_refused(files: LocalCardFiles, card_id: int, fmt: Any = "md") -> None:
    try:
        asyncio.run(files.deliver(card_id, fmt))
    except DeliveryError:
        return
    raise AssertionError("DeliveryError attendu : le livrable a été accepté")


def test_workdir_is_created_private_and_kept(tmp_path: Path) -> None:
    files = LocalCardFiles(tmp_path / "cards")
    folder = files.workdir(7)
    assert folder == tmp_path / "cards" / "7"
    assert folder.is_dir()
    assert stat.S_IMODE(os.stat(folder).st_mode) == 0o700
    (folder / "notes.md").write_text("garde-moi", encoding="utf-8")
    assert files.workdir(7) == folder
    assert (folder / "notes.md").read_text(encoding="utf-8") == "garde-moi"


def test_listing_is_sorted_relative_and_recursive(tmp_path: Path) -> None:
    files = LocalCardFiles(tmp_path)
    folder = files.workdir(1)
    (folder / "b.md").write_text("b", encoding="utf-8")
    (folder / "a.md").write_text("a", encoding="utf-8")
    (folder / "sous").mkdir()
    (folder / "sous" / "c.md").write_text("c", encoding="utf-8")
    assert files.listing(1) == ["a.md", "b.md", "sous/c.md"]


def test_listing_is_empty_for_an_empty_folder(tmp_path: Path) -> None:
    assert LocalCardFiles(tmp_path).listing(1) == []


def test_listing_is_bounded_and_names_are_truncated(tmp_path: Path) -> None:
    files = LocalCardFiles(tmp_path)
    folder = files.workdir(1)
    for index in range(25):
        (folder / f"f{index:02d}.md").write_text("x", encoding="utf-8")
    (folder / ("z" * 200)).write_text("x", encoding="utf-8")
    names = files.listing(1)
    assert names[:20] == [f"f{index:02d}.md" for index in range(20)]
    assert len(names) == 21
    assert "6 autres" in names[20]
    assert all(len(name) <= 105 for name in names)


def test_deliver_markdown_needs_a_regular_report(tmp_path: Path) -> None:
    files = LocalCardFiles(tmp_path)
    folder = files.workdir(1)
    deliver_refused(files, 1)
    (folder / "rapport.md").write_text("# Rapport\n", encoding="utf-8")
    asyncio.run(files.deliver(1, "md"))
    assert files.deliverable(1, "md") == folder / "livrable.md"


def test_deliver_refuses_a_symbolic_link_report(tmp_path: Path) -> None:
    files = LocalCardFiles(tmp_path)
    folder = files.workdir(1)
    secret = tmp_path / "secret.txt"
    secret.write_text("secret", encoding="utf-8")
    (folder / "rapport.md").symlink_to(secret)
    deliver_refused(files, 1)
    assert files.deliverable(1, "md") is None


def test_deliver_refuses_a_directory_and_an_oversized_report(tmp_path: Path) -> None:
    files = LocalCardFiles(tmp_path / "a")
    (files.workdir(1) / "rapport.md").mkdir()
    deliver_refused(files, 1)
    small = LocalCardFiles(tmp_path / "b", max_report_bytes=10)
    (small.workdir(1) / "rapport.md").write_text("x" * 11, encoding="utf-8")
    deliver_refused(small, 1)
    (small.workdir(2) / "rapport.md").write_text("x" * 10, encoding="utf-8")
    asyncio.run(small.deliver(2, "md"))


def test_deliver_converts_to_the_requested_format(tmp_path: Path) -> None:
    calls: list[tuple[Path, str, float]] = []

    async def converter(card_dir: Path, fmt: str, *, timeout: float) -> None:
        calls.append((card_dir, fmt, timeout))
        (card_dir / f"rapport.{fmt}").write_bytes(b"binaire")

    files = LocalCardFiles(tmp_path, convert=converter, convert_timeout=12.0)
    folder = files.workdir(3)
    (folder / "rapport.md").write_text("# R\n", encoding="utf-8")
    asyncio.run(files.deliver(3, "docx"))
    assert calls == [(folder, "docx", 12.0)]
    assert files.deliverable(3, "docx") == folder / "rapport.docx"


def test_markdown_delivery_does_not_convert(tmp_path: Path) -> None:
    calls: list[str] = []

    async def converter(card_dir: Path, fmt: str, *, timeout: float) -> None:
        calls.append(fmt)

    files = LocalCardFiles(tmp_path, convert=converter)
    (files.workdir(1) / "rapport.md").write_text("# R\n", encoding="utf-8")
    asyncio.run(files.deliver(1, "md"))
    assert calls == []


def test_a_failed_conversion_leaves_no_stale_deliverable(tmp_path: Path) -> None:
    async def broken(card_dir: Path, fmt: str, *, timeout: float) -> None:
        raise DeliveryError("conversion en échec")

    files = LocalCardFiles(tmp_path, convert=broken)
    folder = files.workdir(1)
    (folder / "rapport.md").write_text("# R\n", encoding="utf-8")
    (folder / "rapport.pdf").write_bytes(b"ancien livrable")
    deliver_refused(files, 1, "pdf")
    assert files.deliverable(1, "pdf") is None
    assert not (folder / "rapport.pdf").exists()


def test_deliverable_is_none_when_absent_or_a_link_out_of_the_folder(tmp_path: Path) -> None:
    files = LocalCardFiles(tmp_path)
    folder = files.workdir(1)
    assert files.deliverable(1, "md") is None
    outside = tmp_path / "dehors.pdf"
    outside.write_bytes(b"x")
    (folder / "rapport.pdf").symlink_to(outside)
    assert files.deliverable(1, "pdf") is None


@pytest.mark.factory_green_ok(reason="lecture sans création déjà produite par le code vert : cas ajouté")
def test_reading_a_deliverable_never_creates_the_card_folder(tmp_path: Path) -> None:
    files = LocalCardFiles(tmp_path / "cards")
    assert files.deliverable(9, "md") is None
    assert files.listing(9) == []
    assert not (tmp_path / "cards" / "9").exists()


# --- étape 4, ticket 05 : `deliver` en md écrit `livrable.md`, dérivé de `rapport.md` ---

CHART_REPORT = """# Rapport

```chart
{"type": "bar", "title": "Prix", "labels": ["A", "B"], "series": [{"name": "2026", "values": [5, 7]}]}
```

Fin.
"""


def test_deliver_markdown_writes_the_chart_as_a_table_and_keeps_the_report(tmp_path: Path) -> None:
    files = LocalCardFiles(tmp_path)
    folder = files.workdir(1)
    (folder / "rapport.md").write_text(CHART_REPORT, encoding="utf-8")
    asyncio.run(files.deliver(1, "md"))
    assert (folder / "livrable.md").is_file()
    derived = (folder / "livrable.md").read_text(encoding="utf-8")
    assert "```chart" not in derived
    assert "**Prix**" in derived
    assert "| 2026 |" in derived
    assert "Fin." in derived
    assert (folder / "rapport.md").read_text(encoding="utf-8") == CHART_REPORT


def test_deliver_markdown_without_chart_gives_a_byte_identical_livrable(tmp_path: Path) -> None:
    files = LocalCardFiles(tmp_path)
    folder = files.workdir(1)
    content = b"# Rapport\n\nTexte avec `code` et\n\n```python\nprint(1)\n```\n"
    (folder / "rapport.md").write_bytes(content)
    asyncio.run(files.deliver(1, "md"))
    assert (folder / "livrable.md").is_file()
    assert (folder / "livrable.md").read_bytes() == content


def test_deliver_markdown_does_not_write_through_a_link_planted_as_livrable(tmp_path: Path) -> None:
    files = LocalCardFiles(tmp_path)
    folder = files.workdir(1)
    (folder / "rapport.md").write_text(CHART_REPORT, encoding="utf-8")
    secret = tmp_path / "secret.txt"
    secret.write_text("intact", encoding="utf-8")
    (folder / "livrable.md").symlink_to(secret)
    asyncio.run(files.deliver(1, "md"))
    assert secret.read_text(encoding="utf-8") == "intact"
    assert not (folder / "livrable.md").is_symlink()
    assert "**Prix**" in (folder / "livrable.md").read_text(encoding="utf-8")


def test_deliver_removes_a_stale_livrable_before_any_production(tmp_path: Path) -> None:
    files = LocalCardFiles(tmp_path)
    folder = files.workdir(1)
    (folder / "livrable.md").write_text("ancien livrable forgé", encoding="utf-8")
    deliver_refused(files, 1, "pdf")  # rapport.md absent
    assert not (folder / "livrable.md").exists()
    assert files.deliverable(1, "md") is None


def test_deliver_markdown_leaves_no_temporary_file(tmp_path: Path) -> None:
    files = LocalCardFiles(tmp_path)
    folder = files.workdir(1)
    (folder / "rapport.md").write_text(CHART_REPORT, encoding="utf-8")
    asyncio.run(files.deliver(1, "md"))
    assert sorted(path.name for path in folder.iterdir()) == ["livrable.md", "rapport.md"]
