"""Kanban, ticket 01 : contrats d'architecture, dépendances explicites, fichiers de base ignorés.

Les contrats s'observent par `lint-imports`, lancé sur une copie temporaire du code où une
importation interdite a été ajoutée. Chaque test nomme le contrat qui doit casser : un échec
d'une autre porte (mypy, ruff) ne compte pas. `make lint` complet est vérifié une fois.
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


def _lint_with_import(tmp_path: Path, relative: str, module: str) -> subprocess.CompletedProcess[str]:
    copy = tmp_path / "code"
    shutil.copytree(ROOT / "app", copy / "app", ignore=shutil.ignore_patterns("__pycache__"))
    shutil.copy(ROOT / "pyproject.toml", copy)
    with (copy / relative).open("a") as handle:
        handle.write(f"\n\nimport {module}\n")
    # Exécutable du venv : ni synchronisation, ni projet uv dans la copie.
    return subprocess.run(
        [str(Path(sys.executable).with_name("lint-imports")), "--no-cache"],
        cwd=copy,
        capture_output=True,
        text=True,
        check=False,
    )


def _assert_broken(result: subprocess.CompletedProcess[str], contract: str) -> None:
    output = result.stdout + result.stderr
    assert result.returncode != 0, f"aucun contrat cassé (attendu : {contract})\n{output}"
    assert f"{contract} BROKEN" in output, f"contrat attendu non cassé : {contract}\n{output}"


CORE = "Le coeur du Kanban est pur"
ORCHESTRATOR = "Le noyau de l orchestrateur est pur"
SDK = "Seul l adaptateur SDK importe le SDK"
BOARD = "Le tableau ignore l orchestrateur"
SQLITE = "L adaptateur SQLite n importe pas MCP"
GUARD = "Le gardien est un module ASGI pur"
ROOT_ON_TOP = "La racine de composition est au sommet"


@pytest.mark.factory_green_ok(reason="make lint est déjà vert sur le code actuel")
def test_lint_is_green_on_the_current_code(tmp_path: Path) -> None:
    result = _make_lint(_copy_of_the_code(tmp_path))
    assert result.returncode == 0, result.stdout + result.stderr


@pytest.mark.parametrize("forbidden", CORE_FORBIDDEN)
def test_the_core_cannot_import(tmp_path: Path, forbidden: str) -> None:
    result = _lint_with_import(tmp_path, "app/kanban/model.py", forbidden)
    _assert_broken(result, CORE)


@pytest.mark.parametrize("module", ["errors", "board"])
def test_every_core_module_is_covered(tmp_path: Path, module: str) -> None:
    result = _lint_with_import(tmp_path, f"app/kanban/{module}.py", "sqlite3")
    _assert_broken(result, CORE)


def test_the_sqlite_adapter_cannot_import_mcp(tmp_path: Path) -> None:
    result = _lint_with_import(tmp_path, "app/kanban/sqlite_store.py", "mcp")
    _assert_broken(result, SQLITE)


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
    _assert_broken(result, GUARD)


@pytest.mark.factory_green_ok(
    reason="les contrats existants refusent déjà la chaîne indirecte vers app.main"
)
@pytest.mark.parametrize(
    "relative",
    [
        "app/kanban/board.py",
        "app/kanban/http_app.py",
        "app/kanban/guard.py",
        "app/kanban/mcp_server.py",
    ],
)
def test_nobody_imports_the_composition_root(tmp_path: Path, relative: str) -> None:
    result = _lint_with_import(tmp_path, relative, "app.server")
    _assert_broken(result, ROOT_ON_TOP)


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


# --- Ticket 09 : contrats de l'orchestrateur ----------------------------------------

ORCHESTRATOR_CORE = ["reconciler", "ports", "profiles", "results", "prompts"]
ORCHESTRATOR_CORE_FORBIDDEN = [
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
    "app.kanban.http_app",
    "app.orchestrator.sdk_runner",
    "app.orchestrator.card_files",
    "app.orchestrator.conversion",
    "app.orchestrator.deliverable_http",
]


@pytest.mark.parametrize("forbidden", ORCHESTRATOR_CORE_FORBIDDEN)
def test_the_orchestrator_core_cannot_import(tmp_path: Path, forbidden: str) -> None:
    result = _lint_with_import(tmp_path, "app/orchestrator/reconciler.py", forbidden)
    _assert_broken(result, ORCHESTRATOR)


@pytest.mark.parametrize("module", [m for m in ORCHESTRATOR_CORE if m != "reconciler"])
def test_every_orchestrator_core_module_is_covered(tmp_path: Path, module: str) -> None:
    result = _lint_with_import(tmp_path, f"app/orchestrator/{module}.py", "subprocess")
    _assert_broken(result, ORCHESTRATOR)


@pytest.mark.parametrize(
    "relative",
    [
        "app/kanban/guard.py",
        "app/kanban/http_app.py",
        "app/orchestrator/card_files.py",
        "app/orchestrator/conversion.py",
        "app/orchestrator/path_guard.py",
        "app/orchestrator/deliverable_http.py",
    ],
)
def test_only_the_sdk_adapter_imports_the_sdk(tmp_path: Path, relative: str) -> None:
    result = _lint_with_import(tmp_path, relative, "claude_agent_sdk")
    _assert_broken(result, SDK)


@pytest.mark.factory_green_ok(reason="l'adaptateur SDK a le droit d'importer le SDK")
def test_the_sdk_adapter_may_import_the_sdk(tmp_path: Path) -> None:
    result = _lint_with_import(tmp_path, "app/orchestrator/sdk_runner.py", "claude_agent_sdk")
    assert result.returncode == 0, result.stdout + result.stderr


@pytest.mark.parametrize(
    "relative",
    [
        "app/kanban/mcp_server.py",
        "app/kanban/http_app.py",
        "app/kanban/sqlite_store.py",
        "app/kanban/guard.py",
        "app/kanban/board.py",
    ],
)
def test_the_board_cannot_import_the_orchestrator(tmp_path: Path, relative: str) -> None:
    result = _lint_with_import(tmp_path, relative, "app.orchestrator.ports")
    _assert_broken(result, BOARD)


@pytest.mark.parametrize(
    "relative",
    [
        "app/orchestrator/reconciler.py",
        "app/orchestrator/sdk_runner.py",
        "app/orchestrator/card_files.py",
        "app/orchestrator/deliverable_http.py",
    ],
)
def test_the_orchestrator_cannot_import_the_composition_root(tmp_path: Path, relative: str) -> None:
    result = _lint_with_import(tmp_path, relative, "app.server")
    _assert_broken(result, ROOT_ON_TOP)


def test_no_contract_names_the_retired_api() -> None:
    config = tomllib.loads((ROOT / "pyproject.toml").read_text())
    contracts = config["tool"]["importlinter"]["contracts"]
    cited = [
        c["name"]
        for c in contracts
        if "app.main" in c.get("source_modules", []) + c.get("forbidden_modules", [])
    ]
    assert cited == []


@pytest.mark.factory_green_ok(reason="le contrat couvre déjà chaque module")
def test_every_orchestrator_module_but_the_sdk_adapter_is_under_the_sdk_contract() -> None:
    import pkgutil

    import app.orchestrator

    config = tomllib.loads((ROOT / "pyproject.toml").read_text())
    contracts = [
        c
        for c in config["tool"]["importlinter"]["contracts"]
        if c.get("forbidden_modules") == ["claude_agent_sdk"]
    ]
    assert len(contracts) == 1
    sources = set(contracts[0]["source_modules"])
    modules = {f"app.orchestrator.{m.name}" for m in pkgutil.iter_modules(app.orchestrator.__path__)}
    missing = sorted(modules - {"app.orchestrator.sdk_runner"} - sources)
    assert missing == [], f"modules hors du contrat du SDK : {missing}"
