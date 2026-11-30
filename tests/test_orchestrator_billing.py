"""Ticket 09 : la source de facturation suit le rôle du propriétaire de la carte."""

from __future__ import annotations

import asyncio
from pathlib import Path
from typing import Any

import pytest
from orchestrator_fakes import MIDNIGHT, PARAMS, Env, FakeRunner, make_env, settle

from app.kanban.model import VerifiedIdentity

PROCHE_EMAIL = "proche@example.org"


def make_proche(env: Env, email: str = PROCHE_EMAIL, uid: str = "uid-proche") -> int:
    admin = env.board.accounts.admin()
    env.board.accounts.invite(admin.id, email)
    identity = VerifiedIdentity(uid=uid, email=email, email_verified=True)
    return env.board.accounts.sign_in(identity, f"secret-{uid}").id


def submit_for(env: Env, owner: int, title: str = "Carte") -> int:
    card = env.board.create_card(
        "user",
        {"role": "report", "title": title, "description": "Description", "params": dict(PARAMS)},
        owner=owner,
    )
    env.board.move_card("user", card.id, "in_progress", owner=owner)
    return card.id


def sources(runner: FakeRunner) -> list[Any]:
    return [getattr(request, "billing_source", None) for request in runner.requests]


def reconcile(env: Env) -> None:
    asyncio.run(settle(env, passes=1))


def test_admin_card_starts_on_the_subscription(tmp_path: Path) -> None:
    env = make_env(tmp_path)
    submit_for(env, env.board.accounts.admin().id)
    reconcile(env)
    assert sources(env.runner) == ["subscription"]


def test_proche_card_starts_on_the_api_key(tmp_path: Path) -> None:
    env = make_env(tmp_path)
    submit_for(env, make_proche(env))
    reconcile(env)
    assert sources(env.runner) == ["api_key"]


def test_every_phase_of_a_proche_card_uses_the_api_key(tmp_path: Path) -> None:
    env = make_env(tmp_path)
    submit_for(env, make_proche(env))
    asyncio.run(settle(env))
    assert [request.kind for request in env.runner.requests] == ["triage", "work", "review"]
    assert sources(env.runner) == ["api_key"] * 3


def test_the_source_depends_on_the_owner_not_on_the_card_order(tmp_path: Path) -> None:
    env = make_env(tmp_path)
    proche = make_proche(env)
    first = submit_for(env, proche, "Du proche")
    second = submit_for(env, env.board.accounts.admin().id, "De l'administrateur")
    reconcile(env)
    assert second > first
    assert sources(env.runner)[0] == "api_key"
    asyncio.run(settle(env))
    assert "subscription" in sources(env.runner)


def test_a_card_of_a_disabled_owner_does_not_start(tmp_path: Path) -> None:
    env = make_env(tmp_path)
    proche = make_proche(env)
    submit_for(env, proche)
    env.board.accounts.update_account(env.board.accounts.admin().id, proche, {"status": "disabled"})
    asyncio.run(settle(env, passes=3))
    assert env.runner.requests == []
    assert env.running_card_ids() == []


def test_a_card_of_a_disabled_owner_gets_no_comment(tmp_path: Path) -> None:
    env = make_env(tmp_path)
    proche = make_proche(env)
    card_id = submit_for(env, proche)
    env.board.accounts.update_account(env.board.accounts.admin().id, proche, {"status": "disabled"})
    asyncio.run(settle(env, passes=3))
    assert env.board.get_card("user", card_id, owner=proche).comments == []
    assert env.board.schedule("worker", since=MIDNIGHT).spent_usd == 0.0


def test_a_disabled_owner_does_not_block_the_next_account(tmp_path: Path) -> None:
    env = make_env(tmp_path)
    proche = make_proche(env)
    submit_for(env, proche, "Bloquée, créée d'abord")
    submit_for(env, env.board.accounts.admin().id, "Éligible")
    env.board.accounts.update_account(env.board.accounts.admin().id, proche, {"status": "disabled"})
    reconcile(env)
    assert sources(env.runner) == ["subscription"]


def test_a_reactivated_owner_card_starts_again(tmp_path: Path) -> None:
    env = make_env(tmp_path)
    admin = env.board.accounts.admin().id
    proche = make_proche(env)
    submit_for(env, proche)
    env.board.accounts.update_account(admin, proche, {"status": "disabled"})
    asyncio.run(settle(env, passes=2))
    env.board.accounts.update_account(admin, proche, {"status": "active"})
    reconcile(env)
    assert sources(env.runner) == ["api_key"]


def test_the_schedule_lists_candidates_by_id_with_their_owner(tmp_path: Path) -> None:
    env = make_env(tmp_path)
    admin = env.board.accounts.admin().id
    proche = make_proche(env)
    first = submit_for(env, proche, "Proche")
    second = submit_for(env, admin, "Admin")
    view = env.board.schedule("worker", since=MIDNIGHT)
    candidates = getattr(view, "candidates", None)
    assert candidates is not None
    assert [c.card.id for c in candidates] == [first, second]
    assert [(c.owner_role, c.owner_status) for c in candidates] == [
        ("member", "active"),
        ("admin", "active"),
    ]


@pytest.mark.parametrize(
    "field", ["api_key_spent_usd", "api_key_daily_budget_usd"], ids=["spent", "budget"]
)
def test_the_schedule_carries_the_api_key_figures(tmp_path: Path, field: str) -> None:
    env = make_env(tmp_path)
    view = env.board.schedule("worker", since=MIDNIGHT)
    assert getattr(view, field, None) == (5.0 if field.endswith("budget_usd") else 0.0)
