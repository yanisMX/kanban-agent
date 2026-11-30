"""Ticket 09 : `build_options` pose la variable de la source choisie et vide les autres."""

from __future__ import annotations

import asyncio
import importlib
from collections.abc import AsyncIterator
from pathlib import Path
from typing import Any

import pytest

from app.orchestrator import sdk_runner

TOKEN = "jeton-abonnement-de-test"
KEY = "cle-api-de-test"
ENV_KEYS = {
    "CLAUDE_CODE_OAUTH_TOKEN",
    "ANTHROPIC_API_KEY",
    "ANTHROPIC_AUTH_TOKEN",
    "KANBAN_TOKEN_USER",
    "ANTHROPIC_BASE_URL",
    "CLAUDE_CODE_USE_BEDROCK",
    "CLAUDE_CODE_USE_VERTEX",
}


def request_for(source: str, tmp_path: Path) -> Any:
    ports = importlib.import_module("app.orchestrator.ports")
    fields: dict[str, Any] = {
        "kind": "work",
        "model": "claude-sonnet-5-5",
        "tools": (),
        "system_prompt": "PROMPT",
        "user_message": "MESSAGE",
        "workdir": tmp_path,
        "max_turns": 3,
        "max_budget_usd": 0.25,
        "adaptive_thinking": False,
        "output_schema": {"type": "object"},
        "billing_source": source,
    }
    try:
        return ports.AgentRequest(**fields)
    except TypeError as error:
        raise AssertionError(f"AgentRequest n'a pas de source : {error}") from error


def credentials(subscription_token: str = TOKEN, api_key: str = KEY) -> Any:
    profiles = importlib.import_module("app.orchestrator.profiles")
    cls = getattr(profiles, "BillingCredentials", None)
    assert cls is not None, "BillingCredentials est absent"
    return cls(subscription_token=subscription_token, api_key=api_key)


def options_env(source: str, tmp_path: Path, **secrets: str) -> dict[str, str]:
    build: Any = sdk_runner.build_options
    try:
        options = build(request_for(source, tmp_path), credentials=credentials(**secrets))
    except TypeError as error:
        raise AssertionError(f"build_options n'accepte pas credentials : {error}") from error
    return dict(options.env)


def test_subscription_sets_the_token_and_empties_the_api_key(tmp_path: Path) -> None:
    env = options_env("subscription", tmp_path)
    assert env["CLAUDE_CODE_OAUTH_TOKEN"] == TOKEN
    assert env["ANTHROPIC_API_KEY"] == ""


def test_api_key_sets_the_key_and_empties_the_token(tmp_path: Path) -> None:
    env = options_env("api_key", tmp_path)
    assert env["ANTHROPIC_API_KEY"] == KEY
    assert env["CLAUDE_CODE_OAUTH_TOKEN"] == ""


@pytest.mark.parametrize("source", ["subscription", "api_key"])
def test_the_auth_token_is_always_emptied(tmp_path: Path, source: str) -> None:
    assert options_env(source, tmp_path)["ANTHROPIC_AUTH_TOKEN"] == ""


@pytest.mark.parametrize("source", ["subscription", "api_key"])
def test_the_four_keys_are_always_present_and_never_both_values(tmp_path: Path, source: str) -> None:
    env = options_env(source, tmp_path)
    assert set(env) == ENV_KEYS
    assert env["KANBAN_TOKEN_USER"] == ""
    assert not (env["CLAUDE_CODE_OAUTH_TOKEN"] and env["ANTHROPIC_API_KEY"])


@pytest.mark.parametrize("source", ["subscription", "api_key"])
def test_the_other_secret_never_reaches_the_environment(tmp_path: Path, source: str) -> None:
    env = options_env(source, tmp_path)
    other = KEY if source == "subscription" else TOKEN
    assert other not in env.values()


@pytest.mark.factory_green_ok(
    reason="MissingCredential est déjà levée ; l'attente est resserrée sur ce type"
)
def test_a_source_without_value_makes_the_runner_crash_before_the_sdk(tmp_path: Path) -> None:
    calls: list[Any] = []

    async def query(**kwargs: Any) -> AsyncIterator[Any]:
        calls.append(kwargs)
        return
        yield

    creds = credentials(api_key="")
    request = request_for("api_key", tmp_path)
    try:
        runner = sdk_runner.SdkRunner(credentials=creds, query=query)
    except TypeError as error:
        raise AssertionError(f"SdkRunner n'accepte pas credentials : {error}") from error
    try:
        asyncio.run(runner.run(request))
    except sdk_runner.MissingCredential:
        assert calls == []
        return
    raise AssertionError("aucun plantage sans valeur pour la source")


@pytest.mark.factory_green_ok(
    reason="le contrôle field(repr=False) existe déjà ; ce test le garde (C26)"
)
def test_the_repr_of_credentials_hides_both_secrets() -> None:
    profiles = importlib.import_module("app.orchestrator.profiles")
    creds = profiles.BillingCredentials(subscription_token=TOKEN, api_key=KEY)
    for text in (repr(creds), str(creds)):
        assert TOKEN not in text
        assert KEY not in text


@pytest.mark.parametrize("source", ["subscription", "api_key"])
@pytest.mark.parametrize(
    "name", ["ANTHROPIC_BASE_URL", "CLAUDE_CODE_USE_BEDROCK", "CLAUDE_CODE_USE_VERTEX"]
)
def test_the_routing_variables_are_always_emptied(tmp_path: Path, source: str, name: str) -> None:
    env = options_env(source, tmp_path)
    assert env.get(name) == ""
