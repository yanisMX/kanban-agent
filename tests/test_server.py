"""Ticket 03 : l'application composée (seam 3), entrée exposée des refus (F-014)."""

import json
import subprocess
import sys
from pathlib import Path
from typing import Any

import pytest
from starlette.testclient import TestClient

from app.kanban.guard import TokenConfigError
from app.kanban.sqlite_store import open_board
from app.server import create_app

ROOT = Path(__file__).resolve().parent.parent
PUBLIC_HOST = "2-29-182-174.sslip.io"
LOCAL_HOST = "127.0.0.1:8000"
TOKENS = {
    "KANBAN_TOKEN_USER": "u" * 16 + "-user-token-" + "1" * 16,
    "KANBAN_TOKEN_TRIAGE": "t" * 16 + "-triage-token-" + "2" * 16,
    "KANBAN_TOKEN_WORKER": "w" * 16 + "-worker-token-" + "3" * 16,
    "KANBAN_TOKEN_REVIEWER": "r" * 16 + "-reviewer-token-" + "4" * 16,
}
PARAMS = {
    "task_type": "benchmark",
    "subject": "Hébergeurs VPS européens",
    "goal": "Choisir un hébergeur",
    "audience": "Équipe technique",
    "depth": "summary",
    "output_format": "pdf",
}


def server_env(tmp_path: Path) -> dict[str, str]:
    return {
        **TOKENS,
        "KANBAN_DB": str(tmp_path / "kanban.db"),
        "DOMAIN": PUBLIC_HOST,
        "ADMIN_EMAIL": "admin@example.org",
        "FIREBASE_PROJECT_ID": "kanban-test",
        "FIREBASE_API_KEY": "cle-firebase-de-test",
    }


def rpc(
    client: TestClient,
    path: str = "/mcp",
    *,
    token: str | None = TOKENS["KANBAN_TOKEN_USER"],
    host: str = PUBLIC_HOST,
) -> Any:
    headers = {
        "Host": host,
        "Content-Type": "application/json",
        "Accept": "application/json, text/event-stream",
    }
    if token is not None:
        headers["Authorization"] = f"Bearer {token}"
    body = {"jsonrpc": "2.0", "id": 1, "method": "tools/list", "params": {}}
    return client.post(path, content=json.dumps(body), headers=headers)


def test_mcp_without_token_is_refused(tmp_path: Path) -> None:
    with TestClient(create_app(server_env(tmp_path))) as client:
        assert rpc(client, token=None).status_code == 401


def test_mcp_with_unknown_token_is_refused(tmp_path: Path) -> None:
    with TestClient(create_app(server_env(tmp_path))) as client:
        assert rpc(client, token="x" * 40).status_code == 401


def test_mcp_without_valid_token_is_refused_from_localhost(tmp_path: Path) -> None:
    with TestClient(create_app(server_env(tmp_path)), client=("127.0.0.1", 50000)) as client:
        statuses = [
            rpc(client, token=None).status_code,
            rpc(client, token="x" * 40).status_code,
            rpc(client, token=None, host=LOCAL_HOST).status_code,
        ]
    assert statuses == [401, 401, 401]


def test_mcp_with_valid_token_is_served(tmp_path: Path) -> None:
    with TestClient(create_app(server_env(tmp_path))) as client:
        response = rpc(client)
    assert response.status_code == 200
    assert len(response.json()["result"]["tools"]) == 6


def test_mcp_with_unauthorised_host_is_refused(tmp_path: Path) -> None:
    with TestClient(create_app(server_env(tmp_path))) as client:
        assert rpc(client, host="evil.example").status_code == 421


@pytest.mark.factory_green_ok(
    reason="adapté au jeton user seul : la règle vérifiée existe déjà dans le code actuel"
)
@pytest.mark.parametrize("value", [None, "", "trop-court"])
def test_invalid_token_configuration_refuses_startup_without_values(
    tmp_path: Path, value: str | None
) -> None:
    env = server_env(tmp_path)
    if value is None:
        del env["KANBAN_TOKEN_USER"]
    else:
        env["KANBAN_TOKEN_USER"] = value
    try:
        create_app(env)
    except TokenConfigError as exc:
        message = str(exc)
        assert "KANBAN_TOKEN_USER" in message
        for secret in [*env.values(), *TOKENS.values()]:
            if len(secret) >= 8 and secret != PUBLIC_HOST and not secret.startswith("/"):
                assert secret not in message
        return
    raise AssertionError("la configuration invalide aurait dû être refusée")


@pytest.mark.factory_green_ok(
    reason="adapté au jeton user seul : la règle vérifiée existe déjà dans le code actuel"
)
def test_rotated_token_replaces_the_old_one(tmp_path: Path) -> None:
    old = TOKENS["KANBAN_TOKEN_USER"]
    new = "n" * 16 + "-rotated-token-" + "9" * 16
    with TestClient(create_app(server_env(tmp_path))) as client:
        assert rpc(client, token=old).status_code == 200
    rotated = {**server_env(tmp_path), "KANBAN_TOKEN_USER": new}
    with TestClient(create_app(rotated)) as client:
        assert rpc(client, token=old).status_code == 401
        assert rpc(client, token=new).status_code == 200


@pytest.mark.factory_green_ok(reason="ajout mécanique de owner=, attente inchangée")
def test_interrupted_run_is_failed_when_the_composed_app_starts(tmp_path: Path) -> None:
    db = tmp_path / "kanban.db"
    board = open_board(db)
    card = board.create_card(
        "user",
        {"role": "report", "title": "Carte", "description": "D", "params": PARAMS},
        owner=board.accounts.admin().id,
    )
    board.start_run("worker", card.id, "work")
    board.close()
    with TestClient(create_app(server_env(tmp_path))):
        pass
    board = open_board(db)
    after = board.get_card("user", card.id, owner=board.accounts.admin().id)
    board.close()
    assert after.failed is True
    assert after.failure_reason == "interrupted"


@pytest.mark.factory_green_ok(
    reason="adapté au jeton user seul : la règle vérifiée existe déjà dans le code actuel"
)
def test_health_still_answers(tmp_path: Path) -> None:
    with TestClient(create_app(server_env(tmp_path))) as client:
        assert client.get("/health").json() == {"ok": True}


def test_mcp_with_trailing_slash_does_not_reach_the_board(tmp_path: Path) -> None:
    with TestClient(create_app(server_env(tmp_path))) as client:
        response = rpc(client, "/mcp/")
    assert response.status_code == 404
    assert "tools" not in response.text


@pytest.mark.factory_green_ok(
    reason="le squelette n'importe rien : l'absence d'effet de bord est déjà vraie"
)
def test_importing_the_root_has_no_side_effect_and_reads_no_variable() -> None:
    code = "import sys; import app.server; sys.exit(1 if 'app.main' in sys.modules else 0)"
    result = subprocess.run(
        [sys.executable, "-c", code],
        capture_output=True,
        text=True,
        check=False,
        env={"PYTHONPATH": str(ROOT)},
    )
    assert result.returncode == 0, result.stderr


# --- Configuration des comptes (ticket 00 des comptes, critère 34) -----------------------------


@pytest.mark.parametrize("missing", ["ADMIN_EMAIL", "FIREBASE_PROJECT_ID"])
@pytest.mark.parametrize("blank", [False, True])
def test_the_server_refuses_to_start_without_admin_email_or_firebase_project_id(
    tmp_path: Path, missing: str, blank: bool
) -> None:
    env = {
        **server_env(tmp_path),
        "ADMIN_EMAIL": "sentinelle-admin@example.org",
        "FIREBASE_PROJECT_ID": "projet-sentinelle",
    }
    if blank:
        env[missing] = ""
    else:
        del env[missing]
    try:
        create_app(env)
    except Exception as exc:  # noqa: BLE001
        message = str(exc)
    else:
        raise AssertionError(f"le serveur a démarré sans {missing}")
    assert missing in message
    for value in ("sentinelle-admin@example.org", "projet-sentinelle", TOKENS["KANBAN_TOKEN_USER"]):
        assert value not in message


@pytest.mark.factory_green_ok(reason="caractérisation : ANTHROPIC_API_KEY est déjà facultative")
def test_the_server_starts_without_an_anthropic_api_key(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.delenv("ANTHROPIC_API_KEY", raising=False)
    env = server_env(tmp_path)
    assert "ANTHROPIC_API_KEY" not in env

    with TestClient(create_app(env)) as client:
        assert client.get("/health").json() == {"ok": True}
