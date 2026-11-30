"""Ticket 10 des comptes : file sans blocage, plafonds, clé API absente.

Seam : `Orchestrator.reconcile_once()` avec l'horloge injectée ; `create_app` pour les plafonds réglés
par `/api/admin` (critère 25). Les plafonds viennent de `Candidate.owner_spent_usd` et de
`Schedule.api_key_spent_usd` : forcer l'une ou l'autre à 0 dans `sqlite_store.py` rend un test rouge.
"""

from __future__ import annotations

import asyncio
import time
from pathlib import Path
from typing import Any

import pytest
from api_fakes import ADMIN_EMAIL, ADMIN_TOKEN, ADMIN_UID, FakeVerifier, server_env
from orchestrator_fakes import (
    PARAMS,
    T0,
    Env,
    FakeClock,
    FakeRunner,
    make_env,
    ready_outcome,
    settle,
)
from starlette.testclient import TestClient

from app.kanban.model import VerifiedIdentity
from app.kanban.sqlite_store import open_board
from app.orchestrator.profiles import ServerLimits
from app.server import create_app

DAY = 14 * 3600 + 1  # de 10:00 UTC à 00:00:01 UTC le lendemain
NO_KEY = "Aucune clé API n'est configurée"
PERSONAL = "Plafond personnel du jour atteint"
API_KEY_CAP = "Plafond du jour de la clé API atteint"
ABSOLUTE = "Budget du jour atteint"


def make_member(env: Env, name: str = "proche") -> int:
    admin = env.board.accounts.admin()
    email = f"{name}@example.org"
    env.board.accounts.invite(admin.id, email)
    identity = VerifiedIdentity(uid=f"uid-{name}", email=email, email_verified=True)
    return env.board.accounts.sign_in(identity, f"secret-{name}").id


def submit_for(env: Env, owner: int, title: str = "Carte") -> int:
    data = {"role": "report", "title": title, "description": "Description", "params": dict(PARAMS)}
    card = env.board.create_card("user", data, owner=owner)
    env.board.move_card("user", card.id, "in_progress", owner=owner)
    return card.id


def set_personal_cap(env: Env, account: int, usd: float) -> None:
    env.board.accounts.update_account(env.board.accounts.admin().id, account, {"daily_budget_usd": usd})


def set_api_key_cap(env: Env, usd: float) -> None:
    env.board.accounts.update_settings(env.board.accounts.admin().id, {"api_key_daily_budget_usd": usd})


def passes(env: Env, count: int) -> None:
    asyncio.run(settle(env, passes=count))


def comments_of(env: Env, card_id: int, owner: int) -> list[str]:
    return [c.body for c in env.board.get_card("user", card_id, owner=owner).comments]


def waiting_notes(env: Env, card_id: int, owner: int) -> list[str]:
    """Les commentaires d'attente (plafond ou clé) de la carte, sans le résumé ni la relecture."""
    markers = (NO_KEY, PERSONAL, API_KEY_CAP, ABSOLUTE)
    return [body for body in comments_of(env, card_id, owner) if any(m in body for m in markers)]


def kinds(env: Env) -> list[str]:
    return [request.kind for request in env.runner.requests]


def sources(env: Env) -> list[Any]:
    return [getattr(request, "billing_source", None) for request in env.runner.requests]


def costly_triage() -> FakeRunner:
    """Le tri coûte 0,25 $ ; la réalisation (budget 0,50 $) dépasse donc un plafond de 0,6 $."""
    return FakeRunner(triage=ready_outcome(cost_usd=0.25))


# --- clé API absente (critère 20) --------------------------------------------------------------


def test_a_member_card_waits_without_an_api_key_and_never_uses_the_subscription(tmp_path: Path) -> None:
    env = make_env(tmp_path, api_key_available=False)
    member = make_member(env)
    card_id = submit_for(env, member)
    passes(env, 4)
    assert env.runner.requests == []
    card = env.board.get_card("user", card_id, owner=member)
    assert (card.status, card.stage, card.failed) == ("in_progress", "triage", False)
    assert env.running_card_ids() == []


def test_a_member_card_without_an_api_key_gets_one_comment_only(tmp_path: Path) -> None:
    env = make_env(tmp_path, api_key_available=False)
    member = make_member(env)
    card_id = submit_for(env, member)
    passes(env, 5)
    bodies = comments_of(env, card_id, member)
    assert len(bodies) == 1
    assert NO_KEY in bodies[0]


@pytest.mark.factory_green_ok(reason="contrôle : la carte de l'administrateur n'a pas besoin de clé API")
def test_an_admin_card_starts_without_an_api_key(tmp_path: Path) -> None:
    env = make_env(tmp_path, api_key_available=False)
    submit_for(env, env.board.accounts.admin().id)
    passes(env, 1)
    assert sources(env) == ["subscription"]


def test_a_member_card_without_a_key_does_not_block_an_admin_card(tmp_path: Path) -> None:
    env = make_env(tmp_path, api_key_available=False)
    member = make_member(env)
    submit_for(env, member, "Du proche, créée d'abord")
    submit_for(env, env.board.accounts.admin().id, "De l'administrateur")
    passes(env, 1)
    assert sources(env) == ["subscription"]


# --- plafond personnel (critère 21) ------------------------------------------------------------


@pytest.mark.parametrize("who", ["admin", "member"])
def test_over_the_personal_cap_one_comment_then_the_card_restarts_after_midnight(
    tmp_path: Path, who: str
) -> None:
    env = make_env(tmp_path, costly_triage())
    owner = env.board.accounts.admin().id if who == "admin" else make_member(env)
    set_personal_cap(env, owner, 0.6)
    card_id = submit_for(env, owner)
    passes(env, 1)
    passes(env, 4)
    assert kinds(env) == ["triage"]
    bodies = comments_of(env, card_id, owner)
    assert len(bodies) == 1
    assert PERSONAL in bodies[0]
    card = env.board.get_card("user", card_id, owner=owner)
    assert (card.status, card.stage, card.failed) == ("in_progress", "work", False)

    env.clock.advance(DAY)
    passes(env, 3)
    assert kinds(env) == ["triage", "work", "review"]
    assert len(waiting_notes(env, card_id, owner)) == 1


@pytest.mark.parametrize(
    "cap",
    [
        pytest.param(
            "personal",
            marks=pytest.mark.factory_green_ok(reason="égalité au plafond personnel : lance déjà"),
        ),
        pytest.param(
            "api_key",
            marks=pytest.mark.factory_green_ok(reason="égalité au plafond de la clé API : lance déjà"),
        ),
    ],
)
def test_exactly_at_a_cap_the_run_starts(tmp_path: Path, cap: str) -> None:
    env = make_env(tmp_path, costly_triage())
    member = make_member(env)
    if cap == "personal":
        set_personal_cap(env, member, 0.75)
    else:
        set_api_key_cap(env, 0.75)
    card_id = submit_for(env, member)
    passes(env, 2)
    assert kinds(env) == ["triage", "work"]
    assert waiting_notes(env, card_id, member) == []


def test_a_personal_cap_raised_by_the_admin_applies_at_the_next_pass(tmp_path: Path) -> None:
    env = make_env(tmp_path, costly_triage())
    member = make_member(env)
    set_personal_cap(env, member, 0.6)
    submit_for(env, member)
    passes(env, 3)
    assert kinds(env) == ["triage"]
    set_personal_cap(env, member, 1.0)
    passes(env, 1)
    assert kinds(env) == ["triage", "work"]


def test_a_personal_cap_lowered_by_the_admin_applies_at_the_next_pass(tmp_path: Path) -> None:
    env = make_env(tmp_path, costly_triage())
    member = make_member(env)
    first = submit_for(env, member)
    passes(env, 1)
    set_personal_cap(env, member, 0.6)
    passes(env, 2)
    assert kinds(env) == ["triage"]
    assert PERSONAL in comments_of(env, first, member)[0]


# --- plafond de la clé API, tous proches confondus (critère 21) ---------------------------------


def test_the_api_key_cap_counts_every_member_and_one_comment_per_blocked_card(tmp_path: Path) -> None:
    env = make_env(tmp_path, costly_triage())
    first_member = make_member(env, "premier")
    second_member = make_member(env, "second")
    first = submit_for(env, first_member, "Dépense 0,25 $")
    passes(env, 1)
    set_api_key_cap(env, 0.28)
    second = submit_for(env, second_member, "Sans dépense propre")
    passes(env, 4)
    assert kinds(env) == ["triage"]
    bodies = comments_of(env, second, second_member)
    assert len(bodies) == 1
    assert API_KEY_CAP in bodies[0]

    env.clock.advance(DAY)
    passes(env, 1)
    assert kinds(env) == ["triage", "triage"]
    assert env.runner.requests[1].workdir.name == str(second)
    assert comments_of(env, first, first_member)[0].startswith(API_KEY_CAP)


@pytest.mark.factory_green_ok(
    reason="le code compte déjà les cartes supprimées ; le test garde ce comportement (C22)"
)
def test_deleting_a_member_card_does_not_reset_the_api_key_cap(tmp_path: Path) -> None:
    env = make_env(tmp_path, costly_triage())
    first_member = make_member(env, "premier")
    second_member = make_member(env, "second")
    first = submit_for(env, first_member, "Dépense 0,25 $")
    passes(env, 1)
    set_api_key_cap(env, 0.28)
    env.board.delete_card("user", first, owner=first_member)
    second = submit_for(env, second_member, "Après la suppression")
    passes(env, 3)
    assert kinds(env) == ["triage"]
    bodies = comments_of(env, second, second_member)
    assert len(bodies) == 1
    assert API_KEY_CAP in bodies[0]


def test_the_api_key_cap_does_not_stop_an_admin_card(tmp_path: Path) -> None:
    env = make_env(tmp_path)
    set_api_key_cap(env, 0.0)
    member = make_member(env)
    submit_for(env, member, "Du proche, créée d'abord")
    admin_card = submit_for(env, env.board.accounts.admin().id, "De l'administrateur")
    passes(env, 1)
    assert sources(env) == ["subscription"]
    assert env.runner.requests[0].workdir.name == str(admin_card)


def test_an_api_key_cap_raised_by_the_admin_applies_at_the_next_pass(tmp_path: Path) -> None:
    env = make_env(tmp_path, costly_triage())
    member = make_member(env)
    set_api_key_cap(env, 0.6)
    submit_for(env, member)
    passes(env, 3)
    assert kinds(env) == ["triage"]
    set_api_key_cap(env, 5.0)
    passes(env, 1)
    assert kinds(env) == ["triage", "work"]


# --- file sans blocage (critère 22) -------------------------------------------------------------


def test_a_card_blocked_by_its_personal_cap_does_not_block_another_account(tmp_path: Path) -> None:
    env = make_env(tmp_path)
    member = make_member(env)
    set_personal_cap(env, member, 0.04)
    blocked = submit_for(env, member, "Bloquée, créée d'abord")
    eligible = submit_for(env, env.board.accounts.admin().id, "Éligible")
    passes(env, 1)
    assert blocked < eligible
    assert sources(env) == ["subscription"]
    assert env.runner.requests[0].workdir.name == str(eligible)
    bodies = comments_of(env, blocked, member)
    assert len(bodies) == 1 and PERSONAL in bodies[0]


def test_a_card_blocked_by_the_api_key_cap_does_not_block_the_next_card(tmp_path: Path) -> None:
    env = make_env(tmp_path)
    set_api_key_cap(env, 0.04)
    blocked = submit_for(env, make_member(env), "Bloquée, créée d'abord")
    eligible = submit_for(env, env.board.accounts.admin().id, "Éligible")
    passes(env, 1)
    assert env.runner.requests[0].workdir.name == str(eligible)
    assert blocked < eligible


def test_the_absolute_cap_tries_the_next_card_instead_of_stopping(tmp_path: Path) -> None:
    limits = ServerLimits(max_turns=20, max_budget_usd=0.5, daily_budget_usd=0.6, max_concurrent_runs=1)
    env = make_env(tmp_path, costly_triage(), limits=limits)
    admin = env.board.accounts.admin().id
    first = submit_for(env, admin, "Réalisation trop chère")
    passes(env, 1)
    second = submit_for(env, admin, "Tri bon marché")
    passes(env, 1)
    assert kinds(env) == ["triage", "triage"]
    assert env.runner.requests[1].workdir.name == str(second)
    bodies = comments_of(env, first, admin)
    assert len(bodies) == 1 and ABSOLUTE in bodies[0]


def test_each_card_blocked_by_the_absolute_cap_gets_its_own_comment(tmp_path: Path) -> None:
    limits = ServerLimits(max_turns=20, max_budget_usd=0.5, daily_budget_usd=0.07, max_concurrent_runs=1)
    env = make_env(tmp_path, limits=limits)
    admin = env.board.accounts.admin().id
    opened = submit_for(env, admin)
    first_waiting = submit_for(env, admin)
    second_waiting = submit_for(env, admin)
    env.board.start_run("triage", opened, "triage", budget_usd=0.05)  # ouverte à la main, jamais close
    passes(env, 3)
    assert env.runner.requests == []
    for waiting in (first_waiting, second_waiting):
        bodies = comments_of(env, waiting, admin)
        assert len(bodies) == 1 and ABSOLUTE in bodies[0]


# --- plafond réglé par /api/admin (critère 25) --------------------------------------------------


def wait_for(predicate: Any, timeout: float = 12.0) -> bool:
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        if predicate():
            return True
        time.sleep(0.05)
    return False


def test_a_cap_changed_through_the_admin_api_applies_without_a_restart(tmp_path: Path) -> None:
    clock = FakeClock(T0)
    database = tmp_path / "kanban.db"
    board = open_board(database, clock=clock, admin_email=ADMIN_EMAIL)
    admin = board.accounts.admin()
    board.accounts.update_account(admin.id, admin.id, {"daily_budget_usd": 0.04})
    data = {"role": "report", "title": "Carte", "description": "D", "params": dict(PARAMS)}
    card_id = board.create_card("user", data, owner=admin.id).id
    board.move_card("user", card_id, "in_progress", owner=admin.id)
    verifier = FakeVerifier()
    verifier.accept(ADMIN_TOKEN, uid=ADMIN_UID, email=ADMIN_EMAIL)
    runner = FakeRunner()
    app = create_app(server_env(tmp_path), runner=runner, clock=clock, verifier=verifier)
    origin = "https://2-29-182-174.sslip.io"
    with TestClient(app, base_url=origin) as client:
        headers = {"Origin": origin}
        response = client.post("/api/session", json={"id_token": ADMIN_TOKEN}, headers=headers)
        assert response.status_code == 200

        def waiting_comment() -> bool:
            card = client.get(f"/api/cards/{card_id}", headers=headers).json()
            return any(PERSONAL in c["body"] for c in card.get("comments", []))

        assert wait_for(waiting_comment), "la carte devait attendre son plafond personnel"
        assert runner.requests == []
        patched = client.patch(
            f"/api/admin/users/{admin.id}", json={"daily_budget_usd": 3.0}, headers=headers
        )
        assert patched.status_code == 200
        assert wait_for(lambda: len(runner.requests) > 0), "le nouveau plafond devait s'appliquer"


@pytest.mark.factory_green_ok(
    reason="le câblage api_key_available existe déjà ; le test garde le critère 20 contre une régression"
)
def test_the_composed_app_holds_a_member_card_when_no_api_key_is_configured(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.delenv("ANTHROPIC_API_KEY", raising=False)
    clock = FakeClock(T0)
    board = open_board(tmp_path / "kanban.db", clock=clock, admin_email=ADMIN_EMAIL)
    admin = board.accounts.admin()
    board.accounts.invite(admin.id, "proche@example.org")
    identity = VerifiedIdentity(uid="uid-proche", email="proche@example.org", email_verified=True)
    member = board.accounts.sign_in(identity, "secret-proche").id
    data = {"role": "report", "title": "Carte", "description": "D", "params": dict(PARAMS)}
    card_id = board.create_card("user", data, owner=member).id
    board.move_card("user", card_id, "in_progress", owner=member)
    runner = FakeRunner()
    env = server_env(tmp_path)
    assert "ANTHROPIC_API_KEY" not in env
    app = create_app(env, runner=runner, clock=clock, verifier=FakeVerifier())
    with TestClient(app):

        def settled() -> bool:
            card = board.get_card("user", card_id, owner=member)
            return bool(runner.requests) or any(NO_KEY in c.body for c in card.comments)

        assert wait_for(settled), "la carte du proche devait recevoir le commentaire d'attente"
        time.sleep(0.5)
        card = board.get_card("user", card_id, owner=member)
    board.close()
    assert runner.requests == []
    assert [c.body for c in card.comments if NO_KEY in c.body] != []
    assert len(card.comments) == 1
    assert (card.status, card.stage, card.failed) == ("in_progress", "triage", False)
