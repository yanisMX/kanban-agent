"""Ticket 11 : la pause de limite d'usage est une pause par source (seam 2, critère 23)."""

from __future__ import annotations

import asyncio
from datetime import timedelta
from pathlib import Path
from typing import Any

import pytest
from orchestrator_fakes import (
    PARAMS,
    T0,
    Env,
    FakeRunner,
    make_env,
    ready_outcome,
    settle,
)

from app.kanban.model import VerifiedIdentity
from app.orchestrator.ports import AgentOutcome, AgentRequest

RESET = T0 + timedelta(hours=2)
OTHER_RESET = T0 + timedelta(hours=3)


def make_proche(env: Env) -> int:
    admin = env.board.accounts.admin()
    env.board.accounts.invite(admin.id, "proche@example.org")
    identity = VerifiedIdentity(uid="uid-proche", email="proche@example.org", email_verified=True)
    return env.board.accounts.sign_in(identity, "secret-proche").id


def submit_for(env: Env, owner: int, title: str) -> int:
    card = env.board.create_card(
        "user",
        {"role": "report", "title": title, "description": "D", "params": dict(PARAMS)},
        owner=owner,
    )
    env.board.move_card("user", card.id, "in_progress", owner=owner)
    return card.id


def limited(resets_at: Any = RESET) -> AgentOutcome:
    return ready_outcome(
        status="rate_limited", cost_usd=0.03, structured_output=None, resets_at=resets_at
    )


def limit_on(*limited_sources: str, resets: dict[str, Any] | None = None) -> FakeRunner:
    """Triage : limite d'usage pour les sources données, `ready` pour les autres."""
    reset_of = resets or {}

    def triage(request: AgentRequest) -> AgentOutcome:
        source = request.billing_source
        if source in limited_sources:
            return limited(reset_of.get(source, RESET))
        return ready_outcome()

    return FakeRunner(triage=triage)


def sources(env: Env) -> list[str]:
    return [request.billing_source for request in env.runner.requests]


def passes(env: Env, count: int) -> None:
    asyncio.run(settle(env, passes=count))


def comments(env: Env, card_id: int, owner: int) -> list[str]:
    return [c.body for c in env.board.get_card("user", card_id, owner=owner).comments]


def test_a_subscription_limit_does_not_stop_the_card_of_a_proche(tmp_path: Path) -> None:
    env = make_env(tmp_path, limit_on("subscription"))
    admin = env.board.accounts.admin().id
    submit_for(env, admin, "Admin")
    submit_for(env, make_proche(env), "Proche")
    passes(env, 2)
    assert sources(env) == ["subscription", "api_key"]


@pytest.mark.factory_green_ok(reason="La pause de l'abonnement retient déjà ses propres cartes.")
def test_a_subscription_limit_keeps_the_admin_cards_waiting(tmp_path: Path) -> None:
    env = make_env(tmp_path, limit_on("subscription"))
    admin = env.board.accounts.admin().id
    card_id = submit_for(env, admin, "Admin")
    submit_for(env, make_proche(env), "Proche")
    passes(env, 6)
    assert sources(env).count("subscription") == 1
    notices = [b for b in comments(env, card_id, admin) if "Limite d'usage" in b]
    assert len(notices) == 1
    assert "l'abonnement" in notices[0]
    assert "12:00 UTC" in notices[0]


def test_an_api_key_limit_does_not_stop_the_card_of_the_admin(tmp_path: Path) -> None:
    env = make_env(tmp_path, limit_on("api_key"))
    submit_for(env, make_proche(env), "Proche")
    submit_for(env, env.board.accounts.admin().id, "Admin")
    passes(env, 2)
    assert sources(env) == ["api_key", "subscription"]


def test_an_api_key_limit_keeps_the_proche_cards_waiting(tmp_path: Path) -> None:
    env = make_env(tmp_path, limit_on("api_key"))
    proche = make_proche(env)
    card_id = submit_for(env, proche, "Proche")
    submit_for(env, env.board.accounts.admin().id, "Admin")
    passes(env, 6)
    assert sources(env).count("api_key") == 1
    notices = [b for b in comments(env, card_id, proche) if "Limite d'usage" in b]
    assert len(notices) == 1
    assert "la clé API" in notices[0]
    assert "l'abonnement" not in notices[0]
    assert "12:00 UTC" in notices[0]


def test_each_source_keeps_its_own_resume_time(tmp_path: Path) -> None:
    runner = limit_on("subscription", "api_key", resets={"api_key": OTHER_RESET})
    env = make_env(tmp_path, runner)
    submit_for(env, env.board.accounts.admin().id, "Admin")
    submit_for(env, make_proche(env), "Proche")
    passes(env, 2)
    assert env.orch.pause_until("subscription") == RESET
    assert env.orch.pause_until("api_key") == OTHER_RESET


def test_pause_until_names_only_the_source_that_is_limited(tmp_path: Path) -> None:
    env = make_env(tmp_path, limit_on("subscription"))
    submit_for(env, env.board.accounts.admin().id, "Admin")
    passes(env, 1)
    assert env.orch.pause_until("subscription") == RESET
    assert env.orch.pause_until("api_key") is None


def test_pause_until_is_none_when_nothing_was_limited(tmp_path: Path) -> None:
    env = make_env(tmp_path)
    assert env.orch.pause_until("subscription") is None
    assert env.orch.pause_until("api_key") is None


def test_pause_until_is_none_again_at_the_resume_time(tmp_path: Path) -> None:
    env = make_env(tmp_path, limit_on("api_key"))
    submit_for(env, make_proche(env), "Proche")
    passes(env, 1)
    env.clock.now = RESET - timedelta(seconds=1)
    assert env.orch.pause_until("api_key") == RESET
    env.clock.now = RESET
    assert env.orch.pause_until("api_key") is None


@pytest.mark.factory_green_ok(reason="La reprise à l'heure fixée existe déjà avec la pause globale.")
def test_a_paused_source_starts_again_at_the_resume_time(tmp_path: Path) -> None:
    env = make_env(tmp_path, limit_on("subscription"))
    submit_for(env, env.board.accounts.admin().id, "Admin")
    passes(env, 3)
    assert sources(env) == ["subscription"]
    env.clock.now = RESET
    env.runner.triage = ready_outcome()
    passes(env, 1)
    assert sources(env) == ["subscription", "subscription"]


def test_a_pause_is_capped_at_twenty_four_hours_per_source(tmp_path: Path) -> None:
    runner = limit_on("api_key", resets={"api_key": T0 + timedelta(days=3)})
    env = make_env(tmp_path, runner)
    submit_for(env, make_proche(env), "Proche")
    passes(env, 1)
    assert env.orch.pause_until("api_key") == T0 + timedelta(hours=24)
    assert env.orch.pause_until("subscription") is None


@pytest.mark.factory_green_ok(
    reason="Le cas sans pause existe déjà : une carte part au premier passage."
)
def test_without_any_limit_both_sources_start_cards(tmp_path: Path) -> None:
    env = make_env(tmp_path)
    submit_for(env, env.board.accounts.admin().id, "Admin")
    submit_for(env, make_proche(env), "Proche")
    passes(env, 8)
    assert sorted(set(sources(env))) == ["api_key", "subscription"]
