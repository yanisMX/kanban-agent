"""Ticket 09 : retrait de l'ancienne API et des anciens jetons (seam 7), entrée exposée (F-014)."""

import json
from pathlib import Path
from typing import Any

import pytest
from orchestrator_fakes import FakeRunner
from starlette.applications import Starlette
from starlette.testclient import TestClient

from app.kanban.guard import TokenConfigError
from app.server import create_app

PUBLIC_HOST = "2-29-182-174.sslip.io"
USER_TOKEN = "u" * 16 + "-user-token-" + "1" * 16
RETIRED = {
    "KANBAN_TOKEN_TRIAGE": "t" * 16 + "-triage-token-" + "2" * 16,
    "KANBAN_TOKEN_WORKER": "w" * 16 + "-worker-token-" + "3" * 16,
    "KANBAN_TOKEN_REVIEWER": "r" * 16 + "-reviewer-token-" + "4" * 16,
    "AGENT_TOKEN": "a" * 16 + "-api-token-" + "9" * 16,
}
PARAMS = {
    "task_type": "benchmark",
    "subject": "Hébergeurs VPS européens",
    "goal": "Choisir un hébergeur",
    "audience": "Équipe technique",
    "depth": "summary",
    "output_format": "md",
}


@pytest.fixture(autouse=True)
def agent_token(monkeypatch: pytest.MonkeyPatch) -> None:
    # L'ancienne API lit AGENT_TOKEN à l'import : sans lui, ces tests rougiraient à tort.
    monkeypatch.setenv("AGENT_TOKEN", RETIRED["AGENT_TOKEN"])


def env_of(tmp_path: Path, **extra: str) -> dict[str, str]:
    return {
        "KANBAN_TOKEN_USER": USER_TOKEN,
        "KANBAN_DB": str(tmp_path / "kanban.db"),
        "DOMAIN": PUBLIC_HOST,
        "WORK_ROOT": str(tmp_path / "work"),
        **extra,
    }


def build(env: dict[str, str]) -> Starlette:
    """create_app ; une erreur de démarrage devient un test rouge sur assertion."""
    try:
        return create_app(env, runner=FakeRunner())
    except Exception as exc:  # noqa: BLE001
        raise AssertionError(f"le serveur ne démarre pas : {type(exc).__name__}") from None


def rpc(client: TestClient, token: str | None) -> Any:
    headers = {
        "Host": PUBLIC_HOST,
        "Content-Type": "application/json",
        "Accept": "application/json, text/event-stream",
    }
    if token is not None:
        headers["Authorization"] = f"Bearer {token}"
    body = {"jsonrpc": "2.0", "id": 1, "method": "tools/list", "params": {}}
    return client.post("/mcp", content=json.dumps(body), headers=headers)


def seed_card(tmp_path: Path) -> int:
    from app.kanban.sqlite_store import open_board

    board = open_board(tmp_path / "kanban.db")
    card = board.create_card(
        "user", {"role": "report", "title": "Carte", "description": "D", "params": PARAMS}
    )
    board.close()
    return card.id


@pytest.mark.parametrize("token", [None, USER_TOKEN, *RETIRED.values()])
@pytest.mark.parametrize(
    ("method", "path"),
    [
        ("post", "/run"),
        ("post", "/run/stream"),
        ("get", "/jobs/0123456789ab/files/a.txt"),
        ("get", "/"),
    ],
)
def test_the_retired_api_routes_answer_404(
    tmp_path: Path, method: str, path: str, token: str | None
) -> None:
    headers = {"Host": PUBLIC_HOST}
    if token is not None:
        headers["Authorization"] = f"Bearer {token}"
    with TestClient(build(env_of(tmp_path))) as client:
        response = client.request(method, path, headers=headers)
    assert response.status_code == 404


def test_the_server_starts_without_agent_token_and_serves_health(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.delenv("AGENT_TOKEN", raising=False)
    with TestClient(build(env_of(tmp_path))) as client:
        assert client.get("/health").json() == {"ok": True}
        assert rpc(client, USER_TOKEN).status_code == 200


def test_the_server_starts_with_the_user_token_alone(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.delenv("AGENT_TOKEN", raising=False)
    env = env_of(tmp_path)
    assert not any(name in env for name in RETIRED)
    with TestClient(build(env)) as client:
        assert rpc(client, USER_TOKEN).status_code == 200


@pytest.mark.parametrize(
    "name",
    [
        pytest.param(
            name,
            marks=pytest.mark.factory_green_ok(reason="AGENT_TOKEN n'a jamais ouvert /mcp")
            if name == "AGENT_TOKEN"
            else [],
        )
        for name in RETIRED
    ],
)
def test_mcp_refuses_each_retired_token_even_when_it_is_still_in_the_environment(
    tmp_path: Path, name: str
) -> None:
    with TestClient(build(env_of(tmp_path, **RETIRED))) as client:
        response = rpc(client, RETIRED[name])
    assert response.status_code == 401, f"{name} est encore accepté sur /mcp"


@pytest.mark.factory_green_ok(reason="caractérisation : la route refuse déjà tout acteur autre que user")
@pytest.mark.parametrize("name", RETIRED)
def test_deliverable_route_refuses_each_retired_token(tmp_path: Path, name: str) -> None:
    card_id = seed_card(tmp_path)
    folder = tmp_path / "work" / "cards" / str(card_id)
    folder.mkdir(parents=True)
    (folder / "rapport.md").write_text("# Rapport\n")
    headers = {"Authorization": f"Bearer {RETIRED[name]}", "Host": PUBLIC_HOST}
    with TestClient(build(env_of(tmp_path, **RETIRED))) as client:
        response = client.get(f"/cards/{card_id}/deliverable", headers=headers)
    assert response.status_code == 401, f"{name} est encore accepté sur la route du livrable"


def test_the_user_token_still_opens_mcp_and_the_deliverable(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.delenv("AGENT_TOKEN", raising=False)
    card_id = seed_card(tmp_path)
    folder = tmp_path / "work" / "cards" / str(card_id)
    folder.mkdir(parents=True)
    (folder / "rapport.md").write_text("# Rapport\n")
    headers = {"Authorization": f"Bearer {USER_TOKEN}", "Host": PUBLIC_HOST}
    with TestClient(build(env_of(tmp_path))) as client:
        assert rpc(client, USER_TOKEN).status_code == 200
        assert client.get(f"/cards/{card_id}/deliverable", headers=headers).status_code == 200


@pytest.mark.factory_green_ok(reason="caractérisation : le jeton user manque déjà → refus")
@pytest.mark.parametrize("with_retired", [False, True])
def test_the_server_refuses_to_start_without_the_user_token(tmp_path: Path, with_retired: bool) -> None:
    env = env_of(tmp_path, **(RETIRED if with_retired else {}))
    del env["KANBAN_TOKEN_USER"]
    try:
        create_app(env, runner=FakeRunner())
    except TokenConfigError as exc:
        assert "KANBAN_TOKEN_USER" in str(exc)
        return
    raise AssertionError("le serveur aurait dû refuser de démarrer sans KANBAN_TOKEN_USER")
