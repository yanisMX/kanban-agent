"""Ticket 11 : `GET /api/schedule` rend dépense, plafond et pause de la source du compte (seam 1).

Comptes et cartes sont préparés sur le fichier de la base avant le démarrage ; les tests passent par la
route HTTP. L'orchestrateur du serveur tourne pour de vrai avec un faux lanceur.
"""

from __future__ import annotations

import sqlite3
import time
from collections.abc import Iterator
from contextlib import contextmanager
from datetime import datetime, timedelta
from pathlib import Path
from typing import Any

import pytest
from api_fakes import (
    ADMIN_EMAIL,
    ADMIN_TOKEN,
    ADMIN_UID,
    MCP_TOKEN,
    ORIGIN,
    Api,
    FakeVerifier,
    running,
    server_env,
)
from orchestrator_fakes import PARAMS, T0, FakeClock, FakeRunner, ready_outcome
from starlette.testclient import TestClient

from app.kanban.model import VerifiedIdentity
from app.kanban.sqlite_store import open_board
from app.orchestrator.ports import AgentOutcome, AgentRequest
from app.server import create_app

PROCHE_EMAIL = "proche@example.org"
PROCHE_SECRET = "secret-du-proche"
RESET = T0 + timedelta(hours=2)


def prepare(
    tmp_path: Path, clock: FakeClock, *, submit: tuple[str, ...] = (), move: bool = True
) -> dict[str, int]:
    """Administrateur et proche ; une carte par nom de `submit`, « En cours » si `move`."""
    board = open_board(tmp_path / "kanban.db", clock=clock, admin_email=ADMIN_EMAIL)
    admin = board.accounts.admin()
    board.accounts.invite(admin.id, PROCHE_EMAIL)
    identity = VerifiedIdentity(uid="uid-proche", email=PROCHE_EMAIL, email_verified=True)
    ids = {"admin": admin.id, "proche": board.accounts.sign_in(identity, PROCHE_SECRET).id}
    for name in submit:
        data = {"role": "report", "title": name, "description": "D", "params": PARAMS}
        card = board.create_card("user", data, owner=ids[name])
        if move:
            board.move_card("user", card.id, "in_progress", owner=ids[name])
        ids[f"card-{name}"] = card.id
    board.close()
    return ids


def add_run(db: Path, card_id: int, status: str, cost: float, budget: float | None = None) -> None:
    connection = sqlite3.connect(db)
    try:
        connection.execute(
            "INSERT INTO runs (card_id, kind, status, cost_usd, duration_ms, started_at, ended_at, "
            "budget_usd) VALUES (?, 'work', ?, ?, 1000, ?, ?, ?)",
            (
                card_id,
                status,
                None if status == "running" else cost,
                T0.isoformat(),
                None if status == "running" else T0.isoformat(),
                budget,
            ),
        )
        connection.commit()
    finally:
        connection.close()


@pytest.fixture
def verifier() -> FakeVerifier:
    fake = FakeVerifier()
    fake.accept(ADMIN_TOKEN, uid=ADMIN_UID, email=ADMIN_EMAIL)
    return fake


@pytest.fixture
def clock() -> FakeClock:
    return FakeClock()


@contextmanager
def limited_app(
    tmp_path: Path, verifier: FakeVerifier, clock: FakeClock, limited_source: str
) -> Iterator[Api]:
    """Serveur dont le lanceur répond « limite d'usage » à la source donnée."""

    def triage(request: AgentRequest) -> AgentOutcome:
        if request.billing_source == limited_source:
            return ready_outcome(
                status="rate_limited", cost_usd=0.03, structured_output=None, resets_at=RESET
            )
        return ready_outcome()

    app = create_app(
        # Une clé API posée : sans elle, la carte d'un proche ne part jamais (ticket 10).
        server_env(tmp_path, ANTHROPIC_API_KEY="cle-test"),
        runner=FakeRunner(triage=triage),
        clock=clock,
        verifier=verifier,
    )
    with TestClient(app, base_url=ORIGIN, raise_server_exceptions=False) as client:
        yield Api(client, tmp_path / "kanban.db")


def schedule(api: Api, secret: str, query: str = "") -> Any:
    return api.call("GET", f"/api/schedule{query}", secret=secret)


def wait_for_pause(api: Api, secret: str) -> dict[str, Any]:
    """Interroge la route jusqu'à voir une pause ; une attente vaine devient une AssertionError."""
    deadline = time.monotonic() + 8.0
    while True:
        response = schedule(api, secret)
        assert response.status_code == 200, f"route absente : {response.status_code}"
        body = dict(response.json())
        if body.get("paused_until") is not None:
            return body
        if time.monotonic() > deadline:
            raise AssertionError("aucune pause visible dans le délai")
        time.sleep(0.05)


def test_the_admin_reads_his_spending_budget_and_source(
    tmp_path: Path, verifier: FakeVerifier, clock: FakeClock
) -> None:
    prepare(tmp_path, clock)
    with running(tmp_path, verifier, clock=clock) as api:
        response = schedule(api, api.login())
    assert response.status_code == 200
    assert response.json() == {
        "spent_usd": 0.0,
        "daily_budget_usd": 3.0,
        "source": "subscription",
        "paused_until": None,
    }


def test_a_proche_reads_his_own_budget_and_the_api_key_source(
    tmp_path: Path, verifier: FakeVerifier, clock: FakeClock
) -> None:
    prepare(tmp_path, clock)
    with running(tmp_path, verifier, clock=clock) as api:
        response = schedule(api, PROCHE_SECRET)
    assert response.status_code == 200
    body = response.json()
    assert (body.get("daily_budget_usd"), body.get("source")) == (1.0, "api_key")
    assert body.get("paused_until") is None


def test_the_spending_is_the_one_of_the_connected_account_only(
    tmp_path: Path, verifier: FakeVerifier, clock: FakeClock
) -> None:
    # Cartes « À faire » : l'orchestrateur réel n'en lance aucune, la dépense reste celle posée.
    ids = prepare(tmp_path, clock, submit=("admin", "proche"), move=False)
    add_run(tmp_path / "kanban.db", ids["card-proche"], "success", 0.4)
    add_run(tmp_path / "kanban.db", ids["card-admin"], "success", 1.25)
    with running(tmp_path, verifier, clock=clock) as api:
        proche = schedule(api, PROCHE_SECRET)
        admin = schedule(api, api.login())
    assert proche.status_code == 200 and admin.status_code == 200
    assert proche.json().get("spent_usd") == pytest.approx(0.4)
    assert admin.json().get("spent_usd") == pytest.approx(1.25)


def test_a_running_run_counts_for_its_budget(
    tmp_path: Path, verifier: FakeVerifier, clock: FakeClock
) -> None:
    ids = prepare(tmp_path, clock, submit=("proche",))
    add_run(tmp_path / "kanban.db", ids["card-proche"], "running", 0.0, budget=0.3)
    with running(tmp_path, verifier, clock=clock) as api:
        response = schedule(api, PROCHE_SECRET)
    assert response.status_code == 200
    assert response.json().get("spent_usd") == pytest.approx(0.3)


def test_a_query_parameter_cannot_pick_another_account(
    tmp_path: Path, verifier: FakeVerifier, clock: FakeClock
) -> None:
    ids = prepare(tmp_path, clock, submit=("admin",))
    add_run(tmp_path / "kanban.db", ids["card-admin"], "success", 1.25)
    with running(tmp_path, verifier, clock=clock) as api:
        response = schedule(
            api, PROCHE_SECRET, f"?account_id={ids['admin']}&owner_id={ids['admin']}&source=subscription"
        )
    assert response.status_code == 200
    body = response.json()
    assert (body.get("spent_usd"), body.get("source")) == (0.0, "api_key")


@pytest.mark.parametrize(
    ("owner", "other", "source"),
    [("admin", "proche", "subscription"), ("proche", "admin", "api_key")],
    ids=["subscription", "api_key"],
)
def test_the_pause_is_shown_to_the_accounts_of_the_limited_source_only(
    tmp_path: Path, verifier: FakeVerifier, clock: FakeClock, owner: str, other: str, source: str
) -> None:
    prepare(tmp_path, clock, submit=(owner,))
    with limited_app(tmp_path, verifier, clock, source) as api:
        secrets = {"admin": api.login(), "proche": PROCHE_SECRET}
        body = wait_for_pause(api, secrets[owner])
        untouched = schedule(api, secrets[other])
    assert body["source"] == source
    assert datetime.fromisoformat(body["paused_until"]) == RESET
    assert untouched.status_code == 200
    assert untouched.json().get("paused_until") is None


@pytest.mark.factory_green_ok(reason="Une route /api sans cookie répond déjà 401 (gardien de session).")
def test_the_schedule_needs_a_session_cookie(
    tmp_path: Path, verifier: FakeVerifier, clock: FakeClock
) -> None:
    prepare(tmp_path, clock)
    with running(tmp_path, verifier, clock=clock) as api:
        without = api.call("GET", "/api/schedule")
        bearer = api.call("GET", "/api/schedule", bearer=MCP_TOKEN)
    assert without.status_code == 401
    assert bearer.status_code == 401
