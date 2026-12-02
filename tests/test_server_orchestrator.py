"""Ticket 08 : l'orchestrateur démarre avec le serveur composé ; le stdio n'en lance aucun."""

import subprocess
import sys
import time
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import pytest
from orchestrator_fakes import FakeRunner, needs_info_outcome
from starlette.testclient import TestClient

from app.kanban.errors import SchemaVersionError
from app.kanban.sqlite_store import open_board
from app.orchestrator.profiles import LimitsConfigError
from app.orchestrator.prompts import PromptsMissing
from app.server import create_app

ROOT = Path(__file__).resolve().parent.parent
PUBLIC_HOST = "2-29-182-174.sslip.io"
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
    "output_format": "md",
}
USER = {"Authorization": f"Bearer {TOKENS['KANBAN_TOKEN_USER']}", "Host": PUBLIC_HOST}


def server_env(tmp_path: Path, **changes: str) -> dict[str, str]:
    return {
        **TOKENS,
        "KANBAN_DB": str(tmp_path / "kanban.db"),
        "DOMAIN": PUBLIC_HOST,
        "WORK_ROOT": str(tmp_path / "work"),
        "ADMIN_EMAIL": "admin@example.org",
        "FIREBASE_PROJECT_ID": "kanban-test",
        "FIREBASE_API_KEY": "cle-firebase-de-test",
        **changes,
    }


def build_app(env: dict[str, str], runner: FakeRunner | None = None) -> Any:
    options: dict[str, Any] = {"runner": FakeRunner() if runner is None else runner}
    try:
        return create_app(env, **options)
    except TypeError as exc:
        raise AssertionError(f"create_app n'accepte pas encore runner : {exc}") from None


def move_via_mcp(client: TestClient, card_id: int, status: str) -> None:
    body = {
        "jsonrpc": "2.0",
        "id": 1,
        "method": "tools/call",
        "params": {"name": "move_card", "arguments": {"id": card_id, "status": status}},
    }
    response = client.post(
        "/mcp",
        json=body,
        headers={**USER, "Accept": "application/json, text/event-stream"},
    )
    assert response.status_code == 200
    assert response.json()["result"].get("isError") is not True


def wait_for(predicate: Any, timeout: float = 12.0) -> bool:
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        if predicate():
            return True
        time.sleep(0.05)
    return bool(predicate())


@pytest.mark.factory_green_ok(reason="ajout mécanique de owner=, attente inchangée")
def test_a_card_moved_in_progress_through_mcp_is_processed_by_the_server(tmp_path: Path) -> None:
    board = open_board(tmp_path / "kanban.db")
    card = board.create_card(
        "user",
        {"role": "report", "title": "Carte", "description": "D", "params": PARAMS},
        owner=board.accounts.admin().id,
    )
    runner = FakeRunner()
    with TestClient(build_app(server_env(tmp_path), runner)) as client:
        move_via_mcp(client, card.id, "in_progress")
        reached = wait_for(
            lambda: (
                board.get_card("user", card.id, owner=board.accounts.admin().id).status == "in_review"
            )
        )
        served = client.get(f"/cards/{card.id}/deliverable", headers=USER)
    detail = board.get_card("user", card.id, owner=board.accounts.admin().id)
    board.close()
    assert reached, f"statut final : {detail.status}"
    assert [request.kind for request in runner.requests] == ["triage", "work", "review"]
    assert any(author == "worker" for author in (c.author for c in detail.comments))
    assert served.status_code == 200
    assert served.content.startswith(b"# Rapport")


@pytest.mark.factory_green_ok(reason="ajout mécanique de owner=, attente inchangée")
def test_a_triage_that_needs_info_moves_the_card_back_to_the_user(tmp_path: Path) -> None:
    board = open_board(tmp_path / "kanban.db")
    card = board.create_card(
        "user",
        {"role": "report", "title": "Carte", "description": "D", "params": PARAMS},
        owner=board.accounts.admin().id,
    )
    runner = FakeRunner(triage=needs_info_outcome(["Pour quelle date ?"]))
    with TestClient(build_app(server_env(tmp_path), runner)) as client:
        move_via_mcp(client, card.id, "in_progress")
        reached = wait_for(
            lambda: (
                board.get_card("user", card.id, owner=board.accounts.admin().id).status == "needs_info"
            )
        )
    board.close()
    assert reached
    assert [request.kind for request in runner.requests] == ["triage"]


@pytest.mark.parametrize(
    ("name", "value"),
    [("MAX_TURNS", "beaucoup"), ("MAX_BUDGET_USD", "-1"), ("DAILY_BUDGET_USD", "nan")],
)
def test_invalid_limits_refuse_startup_without_secret_values(
    tmp_path: Path, name: str, value: str
) -> None:
    env = server_env(tmp_path, **{name: value})
    try:
        build_app(env)
    except LimitsConfigError as exc:
        message = str(exc)
        assert name in message
        for secret in TOKENS.values():
            assert secret not in message
        return
    raise AssertionError("une limite invalide aurait dû empêcher le démarrage")


@pytest.mark.factory_green_ok(reason="caractérisation : create_app lit déjà les prompts au démarrage")
def test_missing_prompts_refuse_startup_without_secret_values(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    def broken_prompts(*_args: Any, **_kwargs: Any) -> Any:
        raise PromptsMissing("Fichier de prompt manquant ou illisible : triage.md")

    monkeypatch.setattr("app.server.load_prompts", broken_prompts)
    try:
        build_app(server_env(tmp_path))
    except PromptsMissing as exc:
        for secret in TOKENS.values():
            assert secret not in str(exc)
        return
    raise AssertionError("des prompts manquants auraient dû empêcher le démarrage")


@pytest.mark.factory_green_ok(reason="caractérisation : une base d'une version future est déjà refusée")
def test_a_database_from_a_future_schema_refuses_startup(tmp_path: Path) -> None:
    import sqlite3

    connection = sqlite3.connect(tmp_path / "kanban.db")
    connection.execute("PRAGMA user_version = 5")
    connection.close()
    try:
        create_app(server_env(tmp_path))
    except SchemaVersionError as exc:
        for secret in TOKENS.values():
            assert secret not in str(exc)
        return
    raise AssertionError("une base plus récente que le code aurait dû être refusée")


@pytest.mark.factory_green_ok(reason="caractérisation : le stdio n'importe déjà pas l'orchestrateur")
def test_the_stdio_server_does_not_import_the_orchestrator() -> None:
    code = (
        "import sys; import app.kanban.mcp_server; "
        "sys.exit(1 if any(m.startswith('app.orchestrator') for m in sys.modules) else 0)"
    )
    result = subprocess.run(
        [sys.executable, "-c", code],
        capture_output=True,
        text=True,
        check=False,
        env={"PYTHONPATH": str(ROOT)},
    )
    assert result.returncode == 0, result.stderr


@pytest.mark.factory_green_ok(reason="caractérisation : le stdio ne lance aucun agent")
def test_a_card_moved_in_progress_through_stdio_is_not_processed(tmp_path: Path) -> None:
    import asyncio

    from app.kanban.mcp_server import create_server

    board = open_board(tmp_path / "kanban.db")
    card = board.create_card(
        "user",
        {"role": "report", "title": "Carte", "description": "D", "params": PARAMS},
        owner=board.accounts.admin().id,
    )
    server = create_server({"KANBAN_ACTOR": "user", "KANBAN_DB": str(tmp_path / "kanban.db")})

    async def scenario() -> None:
        await server.call_tool("move_card", {"id": card.id, "status": "in_progress"})
        await asyncio.sleep(0.5)

    asyncio.run(scenario())
    detail = board.get_card("user", card.id, owner=board.accounts.admin().id)
    board_runs = board.schedule("worker", since=datetime(2000, 1, 1, tzinfo=UTC)).running
    board.close()
    assert detail.status == "in_progress"
    assert board_runs == []


@pytest.mark.factory_green_ok(
    reason="le nettoyage au démarrage existe depuis l'étape 4 ; caractérisation par l'entrée exposée"
)
def test_a_server_started_on_a_database_with_a_running_review_cleans_it_up(tmp_path: Path) -> None:
    board = open_board(tmp_path / "kanban.db")
    card = board.create_card(
        "user",
        {"role": "report", "title": "Carte", "description": "D", "params": PARAMS},
        owner=board.accounts.admin().id,
    )
    board.move_card("user", card.id, "in_progress", owner=board.accounts.admin().id)
    board.start_run("reviewer", card.id, "review")
    board.close()
    body = {
        "jsonrpc": "2.0",
        "id": 1,
        "method": "tools/call",
        "params": {"name": "get_card", "arguments": {"id": card.id}},
    }
    with TestClient(build_app(server_env(tmp_path))) as client:
        response = client.post(
            "/mcp", json=body, headers={**USER, "Accept": "application/json, text/event-stream"}
        )
    assert response.status_code == 200
    shown = response.json()["result"]["structuredContent"]
    assert shown["status"] == "in_review"
    assert not shown["failed"]
    last = shown["comments"][-1]
    assert last["author"] == "reviewer"
    assert last["body"].startswith("Relecture interrompue")
