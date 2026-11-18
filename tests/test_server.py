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


@pytest.fixture(autouse=True)
def agent_token(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("AGENT_TOKEN", "jeton-api-de-test")


def server_env(tmp_path: Path) -> dict[str, str]:
    return {**TOKENS, "KANBAN_DB": str(tmp_path / "kanban.db"), "DOMAIN": PUBLIC_HOST}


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


@pytest.mark.parametrize(
    ("name", "value", "named"),
    [
        ("KANBAN_TOKEN_TRIAGE", None, "KANBAN_TOKEN_TRIAGE"),
        ("KANBAN_TOKEN_REVIEWER", "", "KANBAN_TOKEN_REVIEWER"),
        ("KANBAN_TOKEN_WORKER", "trop-court", "KANBAN_TOKEN_WORKER"),
        ("KANBAN_TOKEN_TRIAGE", TOKENS["KANBAN_TOKEN_USER"], "KANBAN_TOKEN_TRIAGE"),
    ],
)
def test_invalid_token_configuration_refuses_startup_without_values(
    tmp_path: Path, name: str, value: str | None, named: str
) -> None:
    env = server_env(tmp_path)
    if value is None:
        del env[name]
    else:
        env[name] = value
    try:
        create_app(env)
    except TokenConfigError as exc:
        message = str(exc)
        assert named in message
        for secret in [*env.values(), *TOKENS.values()]:
            if len(secret) >= 8 and secret != PUBLIC_HOST and not secret.startswith("/"):
                assert secret not in message
        return
    raise AssertionError("la configuration invalide aurait dû être refusée")


def test_rotated_token_replaces_the_old_one(tmp_path: Path) -> None:
    old = TOKENS["KANBAN_TOKEN_WORKER"]
    new = "n" * 16 + "-rotated-token-" + "9" * 16
    with TestClient(create_app(server_env(tmp_path))) as client:
        assert rpc(client, token=old).status_code == 200
    rotated = {**server_env(tmp_path), "KANBAN_TOKEN_WORKER": new}
    with TestClient(create_app(rotated)) as client:
        assert rpc(client, token=old).status_code == 401
        assert rpc(client, token=new).status_code == 200


def test_interrupted_run_is_failed_when_the_composed_app_starts(tmp_path: Path) -> None:
    db = tmp_path / "kanban.db"
    board = open_board(db)
    card = board.create_card(
        "user", {"role": "report", "title": "Carte", "description": "D", "params": PARAMS}
    )
    board.start_run("worker", card.id, "work")
    board.close()
    with TestClient(create_app(server_env(tmp_path))):
        pass
    board = open_board(db)
    after = board.get_card("user", card.id)
    board.close()
    assert after.failed is True
    assert after.failure_reason == "interrupted"


def test_public_api_routes_still_answer(tmp_path: Path) -> None:
    with TestClient(create_app(server_env(tmp_path))) as client:
        assert client.get("/").status_code == 200
        assert client.get("/health").json() == {"ok": True}


def test_protected_api_routes_still_require_the_api_token(tmp_path: Path) -> None:
    with TestClient(create_app(server_env(tmp_path))) as client:
        statuses = [
            client.post("/run", json={"prompt": "bonjour"}).status_code,
            client.post("/run/stream", json={"prompt": "bonjour"}).status_code,
            client.get("/jobs/0123456789ab/files/a.txt").status_code,
        ]
    assert statuses == [401, 401, 401]


def test_mcp_token_does_not_open_the_api(tmp_path: Path) -> None:
    headers = {"Authorization": f"Bearer {TOKENS['KANBAN_TOKEN_USER']}"}
    with TestClient(create_app(server_env(tmp_path))) as client:
        assert client.post("/run", json={"prompt": "bonjour"}, headers=headers).status_code == 401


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
