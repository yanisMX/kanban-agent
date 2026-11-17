"""Socle : les commandes de contrôle `make lint`, `make test` et `make check`.

Les tests observent les commandes par ce qu'elles lancent (`make -n`, simulation
sans exécution, pour ne pas relancer pytest depuis pytest) et par le code de
sortie de gitleaks sur des dossiers temporaires.
"""

import re
import subprocess
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent


def _dry_run(target: str) -> str:
    result = subprocess.run(
        ["make", "-n", target], cwd=ROOT, capture_output=True, text=True, check=False
    )
    assert result.returncode == 0, result.stderr
    return result.stdout


def _positions(output: str, markers: list[str]) -> list[int]:
    positions = []
    for marker in markers:
        assert marker in output, f"{marker!r} absent de la sortie :\n{output}"
        positions.append(output.index(marker))
    return positions


def _read(relative: str) -> str:
    path = ROOT / relative
    assert path.is_file(), f"{relative} est absent"
    return path.read_text()


LINT_GATES = ["ruff format", "ruff check", "mypy", "lint-imports", "gitleaks"]


def test_lint_runs_the_four_gates_in_order() -> None:
    positions = _positions(_dry_run("lint"), LINT_GATES)
    assert positions == sorted(positions)


def test_mypy_is_strict() -> None:
    assert re.search(r"(?m)^strict\s*=\s*true", _read("pyproject.toml"))


@pytest.mark.factory_green_ok(reason="l'amorce lance déjà pytest")
def test_test_runs_pytest() -> None:
    assert "pytest" in _dry_run("test")


def test_check_runs_lint_then_test() -> None:
    positions = _positions(_dry_run("check"), [*LINT_GATES, "pytest"])
    assert positions == sorted(positions)


@pytest.mark.factory_green_ok(reason="l'amorce n'ignore aucune erreur ; garde-fou contre une régression")
def test_check_stops_at_the_first_red_gate() -> None:
    for line in _read("Makefile").splitlines():
        if line.startswith("\t"):
            recipe = line.strip()
            assert not recipe.startswith("-"), f"erreur ignorée : {line}"
            assert "|| true" not in recipe and "|| :" not in recipe, line
    assert _dry_run("check")


def test_an_import_linter_contract_exists() -> None:
    pyproject = _read("pyproject.toml")
    assert "[tool.importlinter]" in pyproject
    assert "[[tool.importlinter.contracts]]" in pyproject


def _fake_secret() -> str:
    # Assemblé à l'exécution pour que ce fichier ne contienne pas de secret.
    return "ghp_" + "aB3dE6gH9jK2mN5pQ8sT1vW4yZ7bC0eF3hJ6"


def _gitleaks(directory: Path) -> int:
    config = ROOT / ".gitleaks.toml"
    assert config.is_file(), ".gitleaks.toml est absent"
    result = subprocess.run(
        ["gitleaks", "dir", str(directory), "--no-banner", "--config", str(config)],
        capture_output=True,
        text=True,
        check=False,
    )
    return result.returncode


def test_gitleaks_detects_a_fake_secret(tmp_path: Path) -> None:
    (tmp_path / "settings.py").write_text(f'GITHUB_TOKEN = "{_fake_secret()}"\n')
    assert _gitleaks(tmp_path) != 0


def test_gitleaks_accepts_a_clean_folder(tmp_path: Path) -> None:
    (tmp_path / "hello.py").write_text('print("bonjour")\n')
    assert _gitleaks(tmp_path) == 0


def test_ci_runs_make_check_on_push_and_pull_request() -> None:
    workflow = _read(".github/workflows/ci.yml")
    assert re.search(r"(?m)^\s*push:", workflow)
    assert re.search(r"(?m)^\s*pull_request:", workflow)
    assert "make check" in workflow


def test_dev_tools_are_locked() -> None:
    assert (ROOT / "uv.lock").is_file()


def test_no_coverage_threshold() -> None:
    config = _read("pyproject.toml") + _read("Makefile")
    assert not re.search(r"fail[-_]under", config)
