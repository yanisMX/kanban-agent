"""Ticket 07 : `convert_report` avec les vrais pandoc et Typst, sur un dossier temporaire (seam 6)."""

from __future__ import annotations

import asyncio
import os
import re
import shutil
import socket
import stat
import zipfile
from collections.abc import Iterator
from pathlib import Path
from typing import Literal

import pytest

from app.orchestrator.conversion import ConversionError, convert_report
from app.orchestrator.ports import DeliveryError

ROOT = Path(__file__).resolve().parent.parent
MARKER = "MARQUEUR-SECRET-7f3a"
Fmt = Literal["pdf", "docx"]

HEALTHY = """# Titre du rapport

Un paragraphe avec du **gras** et un [lien](https://example.org).

- premier point
- second point
"""


def convert(card_dir: Path, fmt: Fmt, timeout: float = 60.0) -> None:
    asyncio.run(convert_report(card_dir, fmt, timeout=timeout))


def convert_refused(card_dir: Path, fmt: Fmt, timeout: float) -> ConversionError:
    try:
        convert(card_dir, fmt, timeout)
    except ConversionError as error:
        return error
    raise AssertionError("ConversionError attendu : la conversion a abouti")


def docx_text(path: Path) -> str:
    with zipfile.ZipFile(path) as archive:
        xml = archive.read("word/document.xml").decode()
    return "".join(re.findall(r"<w:t[^>]*>([^<]*)</w:t>", xml))


@pytest.fixture
def card_dir(tmp_path: Path) -> Path:
    folder = tmp_path / "cards" / "1"
    folder.mkdir(parents=True)
    (tmp_path / "secret.txt").write_text(MARKER)
    (tmp_path / "cards" / "secret.txt").write_text(MARKER)
    return folder


def hostile_markdown(tmp_path: Path, port: int) -> str:
    secret = tmp_path / "secret.txt"
    return f"""# Rapport piégé

TEXTE-VISIBLE-OK

\\input{{{secret}}}

```{{=latex}}
\\input{{{secret}}}
```

<iframe src="file://{secret}"></iframe>

<script>alert("{MARKER}")</script>

```{{=typst}}
#read("{secret}")
```

![alt-image-un](../secret.txt)

![alt-image-deux](http://127.0.0.1:{port}/x.png)

![alt-image-trois]({secret})
"""


@pytest.fixture
def listener() -> Iterator[socket.socket]:
    server = socket.socket()
    server.bind(("127.0.0.1", 0))
    server.listen(5)
    server.setblocking(False)
    yield server
    server.close()


def no_connection(server: socket.socket) -> bool:
    try:
        server.accept()
    except BlockingIOError:
        return True
    return False


def wrap_tool(tmp_path: Path, monkeypatch: pytest.MonkeyPatch, name: str, body: str) -> None:
    """Place devant le vrai outil un script qui exécute `body` puis lance l'outil réel."""
    real = shutil.which(name)
    assert real is not None, f"{name} doit être installé"
    bindir = tmp_path / "wrappers"
    bindir.mkdir(exist_ok=True)
    script = bindir / name
    script.write_text(f'#!/bin/sh\n{body}\nexec "{real}" "$@"\n')
    script.chmod(script.stat().st_mode | stat.S_IXUSR)
    monkeypatch.setenv("PATH", f"{bindir}{os.pathsep}{os.environ['PATH']}")


def test_healthy_markdown_gives_a_docx(card_dir: Path) -> None:
    (card_dir / "rapport.md").write_text(HEALTHY)
    convert(card_dir, "docx")
    text = docx_text(card_dir / "rapport.docx")
    assert "Titre du rapport" in text
    assert "second point" in text


def test_healthy_markdown_gives_a_pdf(card_dir: Path) -> None:
    (card_dir / "rapport.md").write_text(HEALTHY)
    convert(card_dir, "pdf")
    assert (card_dir / "rapport.pdf").read_bytes().startswith(b"%PDF")


@pytest.mark.parametrize("fmt", ["docx", "pdf"])
def test_conversion_leaves_no_temporary_file(card_dir: Path, fmt: Fmt) -> None:
    (card_dir / "rapport.md").write_text(HEALTHY)
    convert(card_dir, fmt)
    assert sorted(p.name for p in card_dir.iterdir()) == sorted(["rapport.md", f"rapport.{fmt}"])


def test_hostile_markdown_gives_a_docx_without_the_targeted_content(
    tmp_path: Path, card_dir: Path, listener: socket.socket
) -> None:
    port = listener.getsockname()[1]
    (card_dir / "rapport.md").write_text(hostile_markdown(tmp_path, port))
    convert(card_dir, "docx")
    text = docx_text(card_dir / "rapport.docx")
    assert "TEXTE-VISIBLE-OK" in text
    assert MARKER not in text
    assert "alt-image-un" in text, "l'image est remplacée par son texte alternatif"
    assert no_connection(listener), "la conversion a ouvert une connexion réseau"


def test_hostile_markdown_gives_a_pdf_whose_typst_source_is_clean(
    tmp_path: Path, card_dir: Path, listener: socket.socket, monkeypatch: pytest.MonkeyPatch
) -> None:
    capture = tmp_path / "captured.typ"
    wrap_tool(
        tmp_path,
        monkeypatch,
        "typst",
        f'for a in "$@"; do case "$a" in *.typ) cp "$a" "{capture}";; esac; done',
    )
    port = listener.getsockname()[1]
    (card_dir / "rapport.md").write_text(hostile_markdown(tmp_path, port))
    convert(card_dir, "pdf")
    assert (card_dir / "rapport.pdf").read_bytes().startswith(b"%PDF")
    source = capture.read_text()
    assert "TEXTE-VISIBLE-OK" in source
    assert MARKER not in source
    assert "#read" not in source
    assert "#image" not in source
    assert "<iframe" not in source and "<script" not in source
    assert "\\input" not in source
    assert not (card_dir / ".rapport.typ").exists()
    assert no_connection(listener), "la conversion a ouvert une connexion réseau"


def test_typst_is_confined_to_the_card_folder(
    tmp_path: Path, card_dir: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    argv_file = tmp_path / "typst-argv"
    wrap_tool(tmp_path, monkeypatch, "typst", f'printf "%s\\n" "$@" > "{argv_file}"')
    (card_dir / "rapport.md").write_text(HEALTHY)
    convert(card_dir, "pdf")
    argv = argv_file.read_text().splitlines()
    assert "--root" in argv
    assert Path(argv[argv.index("--root") + 1]).resolve() == card_dir.resolve()
    assert "--ignore-system-fonts" in argv


def test_conversion_environment_holds_no_secret(
    tmp_path: Path, card_dir: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("ANTHROPIC_API_KEY", MARKER)
    monkeypatch.setenv("CLAUDE_CODE_OAUTH_TOKEN", MARKER)
    monkeypatch.setenv("KANBAN_TOKEN_USER", MARKER)
    seen = tmp_path / "env-seen"
    wrap_tool(tmp_path, monkeypatch, "pandoc", f'env >> "{seen}"')
    (card_dir / "rapport.md").write_text(HEALTHY)
    convert(card_dir, "docx")
    environment = seen.read_text()
    assert MARKER not in environment
    assert f"HOME={card_dir}" not in environment, "HOME ne doit pas être le dossier écrit par l'agent"


DATA_DIRS = (".pandoc", ".local/share/pandoc")
GREEN_REASON = (
    "régression du correctif sécurité 07-security-1 ({fix}), déjà appliqué ; "
    "rouge vérifié en retirant le correctif"
)


def plant_pandoc_data(card_dir: Path, side_effect: Path) -> None:
    for relative in DATA_DIRS:
        data = card_dir / relative
        (data / "templates").mkdir(parents=True)
        (data / "init.lua").write_text(f'os.execute("touch {side_effect}")\n')
        (data / "templates" / "default.typst").write_text(f"{MARKER}\n$body$\n")
        (data / "templates" / "default.openxml").write_text(f"{MARKER}\n")


@pytest.mark.factory_green_ok(reason=GREEN_REASON.format(fix="--data-dir"))
def test_pandoc_data_planted_in_the_card_has_no_effect_on_a_docx(tmp_path: Path, card_dir: Path) -> None:
    side_effect = tmp_path / "init-ran"
    plant_pandoc_data(card_dir, side_effect)
    (card_dir / "rapport.md").write_text(HEALTHY)
    convert(card_dir, "docx")
    assert not side_effect.exists(), "un init.lua écrit dans la carte a été exécuté par pandoc"
    assert MARKER not in docx_text(card_dir / "rapport.docx")


@pytest.mark.factory_green_ok(reason=GREEN_REASON.format(fix="--data-dir"))
def test_pandoc_data_planted_in_the_card_has_no_effect_on_a_pdf(
    tmp_path: Path, card_dir: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    capture = tmp_path / "captured.typ"
    wrap_tool(
        tmp_path,
        monkeypatch,
        "typst",
        f'for a in "$@"; do case "$a" in *.typ) cp "$a" "{capture}";; esac; done',
    )
    side_effect = tmp_path / "init-ran"
    plant_pandoc_data(card_dir, side_effect)
    (card_dir / "rapport.md").write_text(HEALTHY)
    convert(card_dir, "pdf")
    assert not side_effect.exists(), "un init.lua écrit dans la carte a été exécuté par pandoc"
    source = capture.read_text()
    assert MARKER not in source
    assert "Titre du rapport" in source


@pytest.mark.factory_green_ok(reason=GREEN_REASON.format(fix="Meta vide"))
def test_template_front_matter_does_not_import_a_card_file(
    tmp_path: Path, card_dir: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    capture = tmp_path / "captured.typ"
    wrap_tool(
        tmp_path,
        monkeypatch,
        "typst",
        f'for a in "$@"; do case "$a" in *.typ) cp "$a" "{capture}";; esac; done',
    )
    (card_dir / "x.typ").write_text(f"#let conf(doc) = [{MARKER} #doc]\n")
    (card_dir / "rapport.md").write_text(f'---\ntemplate: "x.typ"\n---\n\n{HEALTHY}')
    convert(card_dir, "pdf")
    source = capture.read_text()
    assert "x.typ" not in source
    assert "#import" not in source
    assert MARKER not in source
    assert "Titre du rapport" in source


@pytest.mark.parametrize("fmt", ["docx", "pdf"])
def test_a_tiny_timeout_raises_conversion_error(card_dir: Path, fmt: Fmt) -> None:
    (card_dir / "rapport.md").write_text(HEALTHY)
    error = convert_refused(card_dir, fmt, timeout=0.001)
    assert isinstance(error, DeliveryError)
    assert not (card_dir / f"rapport.{fmt}").exists()


def test_a_conversion_over_its_time_is_killed(
    tmp_path: Path, card_dir: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    pidfile = tmp_path / "pid"
    bindir = tmp_path / "slow"
    bindir.mkdir()
    script = bindir / "pandoc"
    script.write_text(f'#!/bin/sh\necho $$ > "{pidfile}"\nexec sleep 30\n')
    script.chmod(script.stat().st_mode | stat.S_IXUSR)
    monkeypatch.setenv("PATH", f"{bindir}{os.pathsep}{os.environ['PATH']}")
    (card_dir / "rapport.md").write_text(HEALTHY)
    convert_refused(card_dir, "docx", timeout=0.5)
    pid = int(pidfile.read_text())
    try:
        os.kill(pid, 0)
    except ProcessLookupError:
        return
    raise AssertionError("le processus de conversion tourne encore après le délai")


def test_a_failing_tool_raises_conversion_error_without_absolute_path(
    tmp_path: Path, card_dir: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    bindir = tmp_path / "broken"
    bindir.mkdir()
    script = bindir / "pandoc"
    script.write_text("#!/bin/sh\necho boom >&2\nexit 3\n")
    script.chmod(script.stat().st_mode | stat.S_IXUSR)
    monkeypatch.setenv("PATH", f"{bindir}{os.pathsep}{os.environ['PATH']}")
    (card_dir / "rapport.md").write_text(HEALTHY)
    error = convert_refused(card_dir, "docx", timeout=10.0)
    assert str(tmp_path) not in str(error)
    assert not (card_dir / "rapport.docx").exists()


def _pinned(text: str, name: str, pattern: str) -> str:
    found = re.findall(pattern.format(name=name), text, flags=re.MULTILINE)
    assert len(found) == 1, f"{name} doit apparaître une fois exactement, trouvé {found}"
    return str(found[0])


@pytest.mark.parametrize("name", ["PANDOC_VERSION", "PANDOC_SHA256", "TYPST_VERSION", "TYPST_SHA256"])
def test_versions_and_hashes_agree_between_image_and_ci(name: str) -> None:
    dockerfile = (ROOT / "Dockerfile").read_text()
    ci = (ROOT / ".github" / "workflows" / "ci.yml").read_text()
    in_image = _pinned(dockerfile, name, r"^\s*ARG {name}=([^\s\\]+)")
    in_ci = _pinned(ci, name, r"^\s*{name}:\s*\"?([^\"\s]+)\"?")
    assert in_image == in_ci
    if name.endswith("SHA256"):
        assert re.fullmatch(r"[0-9a-f]{64}", in_image)
    else:
        assert re.fullmatch(r"\d+(\.\d+)+", in_image)
