"""Ticket 03 du pare-feu : le proxy dans les exécutions de l'agent (seam 3, F-014, F-019)."""

from __future__ import annotations

import asyncio
import socket
from collections.abc import AsyncIterator, Iterator
from contextlib import closing, contextmanager
from pathlib import Path
from typing import Any

import pytest
from claude_agent_sdk import ResultMessage
from orchestrator_fakes import (
    FakeRunner,
    make_env,
    ready_outcome,
    report_writer,
    settle,
)

from app.orchestrator import ports
from app.orchestrator.ports import AgentRequest
from app.orchestrator.profiles import BillingCredentials
from app.orchestrator.sdk_runner import SdkRunner, build_options

CREDS = BillingCredentials(subscription_token="jeton-test", api_key="cle-test")
PROXY = "http://proxy:3128"
PROXY_KEYS = ("HTTPS_PROXY", "HTTP_PROXY")
SOURCES = ["subscription", "api_key"]
CAUSE = "sortie réseau indisponible"


def request_for(tmp_path: Path, source: str = "subscription") -> AgentRequest:
    return AgentRequest(
        billing_source=source,  # type: ignore[arg-type]
        kind="work",
        model="claude-sonnet-5-5",
        tools=("Read",),
        system_prompt="PROMPT",
        user_message="MESSAGE",
        workdir=tmp_path,
        max_turns=3,
        max_budget_usd=0.25,
        adaptive_thinking=False,
        output_schema={"type": "object"},
    )


def options_with(tmp_path: Path, source: str, proxy: str) -> Any:
    build: Any = build_options
    try:
        return build(request_for(tmp_path, source), credentials=CREDS, proxy=proxy)
    except TypeError as error:
        raise AssertionError(f"build_options n'accepte pas de proxy : {error}") from error


def runner_with(proxy: str, query: Any) -> Any:
    make: Any = SdkRunner
    try:
        return make(credentials=CREDS, proxy=proxy, query=query)
    except TypeError as error:
        raise AssertionError(f"SdkRunner n'accepte pas de proxy : {error}") from error


def egress_error() -> type[Exception]:
    cls = getattr(ports, "EgressUnavailable", None)
    assert cls is not None, "ports.EgressUnavailable est absent"
    return cls  # type: ignore[no-any-return]


@contextmanager
def listening() -> Iterator[str]:
    with closing(socket.socket()) as server:
        server.bind(("127.0.0.1", 0))
        server.listen(8)
        yield f"http://127.0.0.1:{server.getsockname()[1]}"


def closed_url() -> str:
    with closing(socket.socket()) as probe:
        probe.bind(("127.0.0.1", 0))
        return f"http://127.0.0.1:{probe.getsockname()[1]}"


class Recorder:
    def __init__(self) -> None:
        self.options: list[Any] = []

    async def __call__(self, **kwargs: Any) -> AsyncIterator[Any]:
        self.options.append(kwargs["options"])
        yield ResultMessage(
            subtype="success",
            duration_ms=1,
            duration_api_ms=1,
            is_error=False,
            num_turns=1,
            session_id="s",
            total_cost_usd=0.01,
            structured_output={},
        )


# --- build_options (critère 15) --------------------------------------------------------------------


@pytest.mark.parametrize("source", SOURCES)
def test_options_carry_the_proxy_for_both_billing_sources(tmp_path: Path, source: str) -> None:
    env = options_with(tmp_path, source, PROXY).env
    assert {key: env.get(key) for key in PROXY_KEYS} == {key: PROXY for key in PROXY_KEYS}


@pytest.mark.parametrize("source", SOURCES)
@pytest.mark.factory_green_ok(reason="contrôle : sans proxy, les options n'en portent déjà aucun")
def test_options_without_proxy_carry_no_proxy_key(tmp_path: Path, source: str) -> None:
    env = build_options(request_for(tmp_path, source), credentials=CREDS).env
    assert not [key for key in env if key.upper() in PROXY_KEYS or key.upper() == "ALL_PROXY"]


# --- SdkRunner (critère 13, sans appel au SDK) -------------------------------------------------------


def test_stopped_proxy_raises_before_calling_the_sdk(tmp_path: Path) -> None:
    recorder = Recorder()
    runner = runner_with(closed_url(), recorder)
    try:
        asyncio.run(runner.run(request_for(tmp_path)))
    except egress_error():
        pass
    else:
        raise AssertionError("aucune EgressUnavailable pour un proxy arrêté")
    assert recorder.options == []


def test_answering_proxy_lets_the_run_reach_the_sdk_with_the_proxy_env(tmp_path: Path) -> None:
    recorder = Recorder()
    with listening() as url:
        outcome = asyncio.run(runner_with(url, recorder).run(request_for(tmp_path)))
    assert outcome.status == "success"
    assert [{key: o.env.get(key) for key in PROXY_KEYS} for o in recorder.options] == [
        {key: url for key in PROXY_KEYS}
    ]


@pytest.mark.factory_green_ok(
    reason="contrôle : sans proxy configuré, aucune vérification et le SDK tourne"
)
def test_runner_without_proxy_runs_without_preflight(tmp_path: Path) -> None:
    recorder = Recorder()
    outcome = asyncio.run(SdkRunner(credentials=CREDS, query=recorder).run(request_for(tmp_path)))
    assert outcome.status == "success"
    assert len(recorder.options) == 1


# --- Orchestrateur (critère 13) ----------------------------------------------------------------------


def test_card_fails_with_a_readable_cause_and_the_next_card_is_handled(tmp_path: Path) -> None:
    calls: list[AgentRequest] = []
    failure = egress_error()

    def triage(request: AgentRequest) -> Any:
        calls.append(request)
        if len(calls) == 1:
            raise failure("proxy arrêté")
        return ready_outcome()

    env = make_env(tmp_path, FakeRunner(triage=triage))
    first = env.submit()
    second = env.submit()

    async def scenario() -> None:
        await settle(env, 2)

    asyncio.run(asyncio.wait_for(scenario(), 10))
    card = env.board.get_card("user", first, owner=env.board.accounts.admin().id)
    assert (card.status, card.failed, card.failure_reason) == ("in_progress", True, "error")
    assert any(CAUSE in body for _, body in env.comments(first))
    follower = env.board.get_card("user", second, owner=env.board.accounts.admin().id)
    assert follower.failed is False
    assert len(calls) >= 2


# --- Ticket 07 : quatre variables de proxy, NO_PROXY vide, cause lisible pendant une relecture ---------


@pytest.mark.parametrize("source", SOURCES)
def test_options_carry_the_four_proxy_variables_and_empty_no_proxy(tmp_path: Path, source: str) -> None:
    env = options_with(tmp_path, source, PROXY).env
    names = ("HTTPS_PROXY", "HTTP_PROXY", "https_proxy", "http_proxy")
    assert {key: env.get(key) for key in names} == {key: PROXY for key in names}
    assert {key: env.get(key) for key in ("NO_PROXY", "no_proxy")} == {"NO_PROXY": "", "no_proxy": ""}


def test_a_proxy_down_during_the_review_leaves_a_readable_comment(tmp_path: Path) -> None:
    failure = egress_error()

    def judge(request: AgentRequest) -> Any:
        raise failure("proxy arrêté")

    env = make_env(tmp_path, FakeRunner(work=report_writer(), review=judge))
    card_id = env.submit()
    asyncio.run(asyncio.wait_for(settle(env, 8), 10))
    assert [request.kind for request in env.runner.requests][:3] == ["triage", "work", "review"]
    assert any(CAUSE in body for _, body in env.comments(card_id)), env.comments(card_id)
