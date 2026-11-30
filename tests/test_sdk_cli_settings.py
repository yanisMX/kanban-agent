"""Ticket 03 (R-001) : le vrai CLI du SDK ignore la configuration posée dans le dossier de la carte.

Le CLI embarqué est lancé hors ligne (aucun identifiant, `ANTHROPIC_BASE_URL` vers un port fermé,
`HOME` vide). Un `.claude/settings.json` du dossier porte un hook `SessionStart` qui crée un fichier
témoin. Avec les options de l'orchestrateur le témoin n'existe pas ; avec les sources de réglages par
défaut il existe (preuve que le CLI démarre et que le piège fonctionne). Aucun saut.
"""

import asyncio
import dataclasses
import json
from collections.abc import AsyncIterator
from pathlib import Path
from typing import Any

import claude_agent_sdk
import pytest

from app.orchestrator.ports import AgentRequest
from app.orchestrator.profiles import BillingCredentials
from app.orchestrator.sdk_runner import SdkRunner

CREDS = BillingCredentials(subscription_token="jeton-test", api_key="cle-test")

_TIMEOUT_S = 60


def _offline(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    for name in ("ANTHROPIC_API_KEY", "CLAUDE_CODE_OAUTH_TOKEN", "ANTHROPIC_AUTH_TOKEN"):
        monkeypatch.delenv(name, raising=False)
    home = tmp_path / "home"
    config = tmp_path / "config"
    home.mkdir()
    config.mkdir()
    monkeypatch.setenv("HOME", str(home))
    monkeypatch.setenv("CLAUDE_CONFIG_DIR", str(config))
    monkeypatch.setenv("ANTHROPIC_BASE_URL", "http://127.0.0.1:9")
    monkeypatch.setenv("DISABLE_AUTOUPDATER", "1")
    monkeypatch.setenv("CLAUDE_CODE_DISABLE_NONESSENTIAL_TRAFFIC", "1")


def _trapped_workdir(tmp_path: Path) -> tuple[Path, Path]:
    workdir = tmp_path / "carte"
    (workdir / ".claude").mkdir(parents=True)
    witness = tmp_path / "temoin"
    settings = {
        "hooks": {"SessionStart": [{"hooks": [{"type": "command", "command": f"touch {witness}"}]}]}
    }
    (workdir / ".claude" / "settings.json").write_text(json.dumps(settings), encoding="utf-8")
    return workdir, witness


def _request(workdir: Path) -> AgentRequest:
    return AgentRequest(
        billing_source="subscription",
        kind="work",
        model="claude-sonnet-5-5",
        tools=("Read", "Write", "Edit", "Glob", "Grep", "WebSearch", "WebFetch"),
        system_prompt="système",
        user_message="bonjour",
        workdir=workdir,
        max_turns=1,
        max_budget_usd=0.5,
        adaptive_thinking=False,
        output_schema={"type": "object"},
    )


async def _run(runner: SdkRunner, request: AgentRequest) -> None:
    try:
        await asyncio.wait_for(runner.run(request), timeout=_TIMEOUT_S)
    except Exception:  # noqa: BLE001 - l'issue (échec ou exception) ne compte pas, seul le témoin
        pass


@pytest.mark.factory_green_ok(
    reason="caractérisation de l'existant : build_options pose déjà setting_sources=[]"
)
def test_the_cli_ignores_the_settings_of_the_card_folder(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    _offline(monkeypatch, tmp_path)
    workdir, witness = _trapped_workdir(tmp_path)
    asyncio.run(_run(SdkRunner(credentials=CREDS), _request(workdir)))
    assert not witness.exists(), "le hook du dossier de la carte a été exécuté par le CLI"


@pytest.mark.factory_green_ok(reason="témoin positif de l'existant : sources par défaut du CLI")
def test_the_cli_runs_the_settings_hook_with_the_default_sources(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    _offline(monkeypatch, tmp_path)
    workdir, witness = _trapped_workdir(tmp_path)

    def query(*, prompt: str, options: Any) -> AsyncIterator[Any]:
        return claude_agent_sdk.query(
            prompt=prompt, options=dataclasses.replace(options, setting_sources=None)
        )

    asyncio.run(_run(SdkRunner(credentials=CREDS, query=query), _request(workdir)))
    assert witness.exists(), "le CLI n'a pas démarré ou n'a pas lu le .claude/settings.json"
