"""Outillage gitleaks (ticket 02 du socle), sur des dossiers temporaires."""

import subprocess
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent


def _fake_secret() -> str:
    # Assemblé à l'exécution pour que ce fichier ne contienne pas de secret.
    return "ghp_" + "aB3dE6gH9jK2mN5pQ8sT1vW4yZ7bC0eF3hJ6"


def _gitleaks(directory: Path) -> int:
    config = ROOT / ".gitleaks.toml"
    result = subprocess.run(
        ["gitleaks", "dir", str(directory), "--no-banner", "--config", str(config)],
        capture_output=True,
        text=True,
        check=False,
    )
    return result.returncode


def _write_secret(path: Path) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(f"GITHUB_TOKEN={_fake_secret()}\n")


def test_gitleaks_detects_a_secret_in_a_file_ending_with_dot_env(tmp_path: Path) -> None:
    _write_secret(tmp_path / "sub" / "prod.env")
    assert _gitleaks(tmp_path) != 0


@pytest.mark.factory_green_ok(reason="le .env racine est déjà ignoré par .gitleaks.toml")
def test_gitleaks_ignores_a_secret_in_a_root_dot_env(tmp_path: Path) -> None:
    _write_secret(tmp_path / ".env")
    assert _gitleaks(tmp_path) == 0


@pytest.mark.factory_green_ok(reason="le .env imbriqué est déjà ignoré par .gitleaks.toml")
def test_gitleaks_ignores_a_secret_in_a_nested_dot_env(tmp_path: Path) -> None:
    _write_secret(tmp_path / "sub" / ".env")
    assert _gitleaks(tmp_path) == 0
