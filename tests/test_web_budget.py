"""Budget du paquet principal : `scripts/web_budget.py <dist> <limite>` (seam 7).

Le script lit `dist/.vite/manifest.json`, additionne la taille gzip (niveau 9) de l'entrée
`index.html` et de ses imports statiques, jamais des imports dynamiques.
"""

import gzip
import json
import os
from pathlib import Path

import pytest

from scripts.web_budget import main

LIMIT = 200_000


def _chunk(dist: Path, name: str, size: int) -> int:
    """Écrit un fichier incompressible ; rend sa taille gzip (niveau 9)."""
    data = os.urandom(size)
    path = dist / name
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(data)
    return len(gzip.compress(data, 9))


def _manifest(dist: Path, manifest: dict[str, object]) -> None:
    target = dist / ".vite" / "manifest.json"
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(json.dumps(manifest))


def _run(dist: Path, capsys: pytest.CaptureFixture[str]) -> tuple[int, str]:
    code = main([str(dist), str(LIMIT)])
    captured = capsys.readouterr()
    return code, captured.out + captured.err


def test_a_bundle_above_the_limit_fails_and_prints_its_size(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    size = _chunk(tmp_path, "assets/index-a1.js", 250_000)
    _manifest(tmp_path, {"index.html": {"file": "assets/index-a1.js", "isEntry": True}})
    code, output = _run(tmp_path, capsys)
    assert code == 1
    assert str(size) in output


def test_a_bundle_below_the_limit_passes_and_prints_its_size(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    size = _chunk(tmp_path, "assets/index-a1.js", 100_000)
    _manifest(tmp_path, {"index.html": {"file": "assets/index-a1.js", "isEntry": True}})
    code, output = _run(tmp_path, capsys)
    assert code == 0
    assert str(size) in output


def test_a_dynamic_import_is_not_counted(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    main_size = _chunk(tmp_path, "assets/index-a1.js", 50_000)
    _chunk(tmp_path, "assets/firebase-b2.js", 300_000)
    _manifest(
        tmp_path,
        {
            "index.html": {
                "file": "assets/index-a1.js",
                "isEntry": True,
                "dynamicImports": ["src/identity/firebase.ts"],
            },
            "src/identity/firebase.ts": {"file": "assets/firebase-b2.js", "isDynamicEntry": True},
        },
    )
    code, output = _run(tmp_path, capsys)
    assert code == 0
    assert str(main_size) in output


def test_a_static_import_is_counted(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    _chunk(tmp_path, "assets/index-a1.js", 50_000)
    _chunk(tmp_path, "assets/vendor-c3.js", 150_000)
    _chunk(tmp_path, "assets/deep-d4.js", 100_000)
    _manifest(
        tmp_path,
        {
            "index.html": {"file": "assets/index-a1.js", "isEntry": True, "imports": ["_vendor.js"]},
            "_vendor.js": {"file": "assets/vendor-c3.js", "imports": ["_deep.js"]},
            "_deep.js": {"file": "assets/deep-d4.js"},
        },
    )
    code, _ = _run(tmp_path, capsys)
    assert code == 1


def test_a_missing_manifest_exits_with_code_2(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    code, _ = _run(tmp_path, capsys)
    assert code == 2
