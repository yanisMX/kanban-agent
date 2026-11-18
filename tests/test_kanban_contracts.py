"""Kanban, ticket 01 : contrats d'architecture, dépendances explicites, fichiers de base ignorés.

Les contrats s'observent par le code de sortie de `make lint`, lancé sur une copie
temporaire du code où une importation interdite a été ajoutée.
"""

import os
import re
import shutil
import subprocess
import tomllib
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent

CORE_MODULES = ["model", "errors", "board"]
CORE_FORBIDDEN = [
    "sqlite3",
    "os",
    "subprocess",
    "socket",
    "mcp",
    "fastapi",
    "starlette",
    "claude_agent_sdk",
    "app.kanban.sqlite_store",
    "app.kanban.mcp_server",
    "app.main",
]


def _copy_of_the_code(destination: Path) -> Path:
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
        ),
    )
    return copy


def _make_lint(copy: Path) -> subprocess.CompletedProcess[str]:
    env = {**os.environ, "UV_PROJECT_ENVIRONMENT": str(ROOT / ".venv")}
    return subprocess.run(
        ["make", "lint"], cwd=copy, env=env, capture_output=True, text=True, check=False
    )


def _lint_with_import(
    tmp_path: Path, relative: str, module: str, statement: str | None = None
) -> subprocess.CompletedProcess[str]:
    copy = _copy_of_the_code(tmp_path)
    # On veut que seul le contrat d'imports échoue, pas ruff.
    line = f"\n\n{statement or f'import {module}'}  # noqa: E402, F401, I001\n"
    with (copy / relative).open("a") as handle:
        handle.write(line)
    return _make_lint(copy)


@pytest.mark.factory_green_ok(reason="make lint est déjà vert sur le code actuel")
def test_lint_is_green_on_the_current_code(tmp_path: Path) -> None:
    result = _make_lint(_copy_of_the_code(tmp_path))
    assert result.returncode == 0, result.stdout + result.stderr


@pytest.mark.parametrize("forbidden", CORE_FORBIDDEN)
def test_the_core_cannot_import(tmp_path: Path, forbidden: str) -> None:
    result = _lint_with_import(tmp_path, "app/kanban/model.py", forbidden)
    assert result.returncode != 0, f"import de {forbidden} accepté depuis le cœur"


@pytest.mark.parametrize("module", ["errors", "board"])
def test_every_core_module_is_covered(tmp_path: Path, module: str) -> None:
    result = _lint_with_import(tmp_path, f"app/kanban/{module}.py", "sqlite3")
    assert result.returncode != 0, f"import de sqlite3 accepté depuis {module}"


def test_the_existing_api_cannot_import_the_kanban(tmp_path: Path) -> None:
    result = _lint_with_import(
        tmp_path, "app/main.py", "app.kanban.model", "from app.kanban import model as _model"
    )
    assert result.returncode != 0


def test_the_kanban_cannot_import_the_existing_api(tmp_path: Path) -> None:
    result = _lint_with_import(tmp_path, "app/kanban/mcp_server.py", "app.main")
    assert result.returncode != 0


def test_the_sqlite_adapter_cannot_import_mcp(tmp_path: Path) -> None:
    result = _lint_with_import(tmp_path, "app/kanban/sqlite_store.py", "mcp")
    assert result.returncode != 0


GUARD_FORBIDDEN = [
    "mcp",
    "fastapi",
    "app.kanban.mcp_server",
    "app.kanban.http_app",
    "app.kanban.sqlite_store",
]


@pytest.mark.parametrize("forbidden", GUARD_FORBIDDEN)
def test_the_guard_cannot_import(tmp_path: Path, forbidden: str) -> None:
    result = _lint_with_import(tmp_path, "app/kanban/guard.py", forbidden)
    assert result.returncode != 0, f"import de {forbidden} accepté depuis le gardien"


@pytest.mark.factory_green_ok(reason="le contrat « le Kanban ignore l'API » couvre déjà le gardien")
def test_the_guard_cannot_import_the_existing_api(tmp_path: Path) -> None:
    result = _lint_with_import(tmp_path, "app/kanban/guard.py", "app.main")
    assert result.returncode != 0


@pytest.mark.factory_green_ok(
    reason="les contrats existants refusent déjà la chaîne indirecte vers app.main"
)
@pytest.mark.parametrize(
    "relative",
    [
        "app/main.py",
        "app/kanban/board.py",
        "app/kanban/http_app.py",
        "app/kanban/guard.py",
        "app/kanban/mcp_server.py",
    ],
)
def test_nobody_imports_the_composition_root(tmp_path: Path, relative: str) -> None:
    result = _lint_with_import(tmp_path, relative, "app.server")
    assert result.returncode != 0, f"import de la racine accepté depuis {relative}"


def _dependencies() -> list[str]:
    data = tomllib.loads((ROOT / "pyproject.toml").read_text())
    return [str(dependency) for dependency in data["project"]["dependencies"]]


def _requirement(name: str) -> str:
    for dependency in _dependencies():
        if re.match(rf"{name}\s*(?![\w-])", dependency):
            return dependency.replace(" ", "")
    raise AssertionError(f"{name} n'est pas une dépendance directe : {_dependencies()}")


def test_the_mcp_sdk_is_a_direct_dependency_from_2_3_to_3() -> None:
    requirement = _requirement("mcp")
    assert ">=2.3" in requirement
    assert "<3" in requirement


def test_pydantic_2_is_a_direct_dependency() -> None:
    assert ">=2" in _requirement("pydantic")


def test_starlette_is_a_direct_dependency() -> None:
    assert _requirement("starlette")


@pytest.mark.factory_green_ok(reason="le verrou est cohérent avec les dépendances actuelles")
def test_the_lock_file_matches_the_dependencies() -> None:
    result = subprocess.run(
        ["uv", "sync", "--locked", "--dry-run"], cwd=ROOT, capture_output=True, text=True, check=False
    )
    assert result.returncode == 0, result.stderr


@pytest.mark.parametrize("name", ["kanban.db", "data/kanban.db", "kanban.db-wal", "kanban.db-shm"])
def test_sqlite_database_files_are_ignored_by_git(name: str) -> None:
    result = subprocess.run(
        ["git", "check-ignore", "-q", name], cwd=ROOT, capture_output=True, text=True, check=False
    )
    assert result.returncode == 0, f"{name} n'est pas ignoré par Git"
