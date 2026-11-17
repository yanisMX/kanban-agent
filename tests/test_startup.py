"""Démarrage de l'API (ticket 02) : TestClient et gitleaks sur des dossiers temporaires."""

import importlib
import subprocess
import sys
from pathlib import Path
from types import ModuleType

import pytest
from fastapi.testclient import TestClient

ROOT = Path(__file__).resolve().parent.parent


def _import_app_main(monkeypatch: pytest.MonkeyPatch) -> tuple[ModuleType | None, str]:
    monkeypatch.setenv("AGENT_TOKEN", "jeton-factice-de-test")
    monkeypatch.delitem(sys.modules, "app.main", raising=False)
    try:
        return importlib.import_module("app.main"), ""
    except Exception as e:  # noqa: BLE001
        return None, f"{type(e).__name__}: {e}"


def _client(monkeypatch: pytest.MonkeyPatch) -> TestClient:
    module, error = _import_app_main(monkeypatch)
    assert module is not None, f"app.main ne s'importe pas : {error}"
    return TestClient(module.app)


def test_app_main_imports_with_only_agent_token(monkeypatch: pytest.MonkeyPatch) -> None:
    module, error = _import_app_main(monkeypatch)
    assert module is not None, f"app.main ne s'importe pas : {error}"


def test_root_answers_200(monkeypatch: pytest.MonkeyPatch) -> None:
    assert _client(monkeypatch).get("/").status_code == 200


def test_health_answers_200(monkeypatch: pytest.MonkeyPatch) -> None:
    assert _client(monkeypatch).get("/health").status_code == 200


def test_run_without_token_answers_401(monkeypatch: pytest.MonkeyPatch) -> None:
    assert _client(monkeypatch).post("/run", json={"prompt": "bonjour"}).status_code == 401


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
