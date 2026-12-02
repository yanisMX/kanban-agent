"""Étape 4, ticket 01 : outillage des graphiques (matplotlib épinglé, contrats d'imports).

Les modules `charts` et `chart_draw` n'existent pas encore dans le dépôt : ils sont créés à
l'étape code du ticket, avec leurs contrats. Ces tests lisent `pyproject.toml`,
`requirements.txt` et `uv.lock` comme du texte, et lancent `lint-imports` sur une copie du
code où les deux modules sont posés avec une importation interdite.
"""

import os
import re
import shutil
import subprocess
import sys
import tomllib
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
DOCSTRING = '"""Module créé par le test."""\n'
CHARTS = "app/orchestrator/charts.py"
CHART_DRAW = "app/orchestrator/chart_draw.py"


def _pyproject() -> dict[str, object]:
    return tomllib.loads((ROOT / "pyproject.toml").read_text())


def _pin(requirements: list[str]) -> str | None:
    for requirement in requirements:
        match = re.fullmatch(r"\s*matplotlib\s*==\s*([0-9][0-9A-Za-z.]*)\s*", requirement)
        if match:
            return match.group(1)
    return None


def _lines(text: str) -> list[str]:
    return [line.split("#", 1)[0].strip() for line in text.splitlines() if line.split("#", 1)[0].strip()]


def _pyproject_pin() -> str | None:
    project = _pyproject()["project"]
    assert isinstance(project, dict)
    return _pin(list(project["dependencies"]))


def test_matplotlib_is_pinned_in_pyproject() -> None:
    assert _pyproject_pin() is not None, "matplotlib== absent de [project].dependencies"


def test_matplotlib_is_pinned_in_requirements() -> None:
    assert _pin(_lines((ROOT / "requirements.txt").read_text())) is not None


def test_pyproject_and_requirements_pin_the_same_matplotlib() -> None:
    from_pyproject = _pyproject_pin()
    from_requirements = _pin(_lines((ROOT / "requirements.txt").read_text()))
    assert from_pyproject is not None
    assert from_pyproject == from_requirements


def test_the_lock_file_holds_the_pinned_matplotlib() -> None:
    lock = tomllib.loads((ROOT / "uv.lock").read_text())
    versions = [p["version"] for p in lock["package"] if p["name"] == "matplotlib"]
    assert versions == [_pyproject_pin()]


# --- Contrats d'imports --------------------------------------------------------------


def _copy_with_chart_modules(destination: Path) -> Path:
    copy = destination / "code"
    shutil.copytree(
        ROOT,
        copy,
        ignore=shutil.ignore_patterns(
            ".git",
            ".venv",
            "__pycache__",
            ".mypy_cache",
            ".ruff_cache",
            ".pytest_cache",
            ".env",
            "node_modules",
            "dist",
        ),
    )
    for relative in (CHARTS, CHART_DRAW):
        (copy / relative).write_text(DOCSTRING)
    return copy


def _lint_imports(copy: Path) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        [str(ROOT / ".venv" / "bin" / "lint-imports")],
        cwd=copy,
        env={**os.environ},
        capture_output=True,
        text=True,
        check=False,
    )


def _broken_with(tmp_path: Path, relative: str, module: str) -> subprocess.CompletedProcess[str]:
    copy = _copy_with_chart_modules(tmp_path)
    with (copy / relative).open("a") as handle:
        handle.write(f"\nimport {module}  # noqa: F401\n")
    return _lint_imports(copy)


def _assert_refused(result: subprocess.CompletedProcess[str], relative: str, module: str) -> None:
    output = result.stdout + result.stderr
    assert result.returncode != 0, f"import de {module} accepté depuis {relative}"
    assert "BROKEN" in output, output


@pytest.mark.factory_green_ok(reason="un contrat existant est bien rapporté cassé par l'aide du test")
def test_the_helper_sees_an_existing_contract_break(tmp_path: Path) -> None:
    result = _broken_with(tmp_path, "app/orchestrator/reconciler.py", "subprocess")
    _assert_refused(result, "app/orchestrator/reconciler.py", "subprocess")


@pytest.mark.factory_green_ok(reason="deux modules sans importation passent déjà lint-imports")
def test_clean_chart_modules_pass_the_contracts(tmp_path: Path) -> None:
    result = _lint_imports(_copy_with_chart_modules(tmp_path))
    assert result.returncode == 0, result.stdout + result.stderr


@pytest.mark.parametrize(
    "forbidden",
    [
        "sqlite3",
        "os",
        "subprocess",
        "socket",
        "matplotlib",
        "claude_agent_sdk",
        "app.orchestrator.chart_draw",
        "app.orchestrator.conversion",
    ],
)
def test_charts_is_pure_and_cannot_import(tmp_path: Path, forbidden: str) -> None:
    _assert_refused(_broken_with(tmp_path, CHARTS, forbidden), CHARTS, forbidden)


@pytest.mark.parametrize(
    "forbidden",
    [
        "app.kanban.model",
        "app.kanban.board",
        "app.orchestrator.ports",
        "app.orchestrator.charts",
        "app.orchestrator.conversion",
        "claude_agent_sdk",
    ],
)
def test_chart_draw_is_standalone_and_cannot_import(tmp_path: Path, forbidden: str) -> None:
    _assert_refused(_broken_with(tmp_path, CHART_DRAW, forbidden), CHART_DRAW, forbidden)


@pytest.mark.parametrize(
    "relative",
    [
        "app/kanban/model.py",
        "app/kanban/board.py",
        "app/kanban/sqlite_store.py",
        "app/orchestrator/conversion.py",
        "app/orchestrator/card_files.py",
        "app/orchestrator/reconciler.py",
        "app/orchestrator/sdk_runner.py",
        "app/orchestrator/charts.py",
    ],
)
def test_only_chart_draw_imports_matplotlib(tmp_path: Path, relative: str) -> None:
    _assert_refused(_broken_with(tmp_path, relative, "matplotlib"), relative, "matplotlib")


def test_the_sdk_contract_coverage_test_passes_with_the_two_new_modules(tmp_path: Path) -> None:
    copy = _copy_with_chart_modules(tmp_path)
    result = subprocess.run(
        [
            sys.executable,
            "-m",
            "pytest",
            "-q",
            "-p",
            "no:cacheprovider",
            "tests/test_kanban_contracts.py::"
            "test_every_orchestrator_module_but_the_sdk_adapter_is_under_the_sdk_contract",
        ],
        cwd=copy,
        capture_output=True,
        text=True,
        check=False,
    )
    assert result.returncode == 0, result.stdout + result.stderr
