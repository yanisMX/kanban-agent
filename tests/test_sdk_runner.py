"""Ticket 04 : options de l'agent (seam 4) et traduction des messages du SDK (seam 5).

`build_options` est lue sans lancer l'agent ; `SdkRunner(query=faux)` reçoit de vrais messages du
SDK (`ResultMessage`, `RateLimitEvent`, `AssistantMessage`).
"""

import asyncio
import base64
from collections.abc import AsyncIterator, Callable
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import pytest
from claude_agent_sdk import (
    AssistantMessage,
    ProcessError,
    RateLimitEvent,
    RateLimitInfo,
    ResultError,
    ResultMessage,
)

from app.orchestrator.ports import AgentOutcome, AgentRequest
from app.orchestrator.profiles import PROFILES, BillingCredentials
from app.orchestrator.sdk_runner import SdkRunner, build_options

CREDS = BillingCredentials(subscription_token="jeton-test", api_key="cle-test")

REPORT_TOOLS = ("Read", "Write", "Edit", "Glob", "Grep", "WebSearch", "WebFetch")
RESETS_AT = 1_900_000_000  # secondes Unix


def make_request(
    tmp_path: Path, *, kind: str = "work", adaptive: bool = False, tools: tuple[str, ...] | None = None
) -> AgentRequest:
    return AgentRequest(
        billing_source="subscription",
        kind="triage" if kind == "triage" else "work",
        model="claude-haiku-5-5" if kind == "triage" else "claude-sonnet-5-5",
        tools=() if kind == "triage" else (REPORT_TOOLS if tools is None else tools),
        system_prompt="PROMPT-SYSTEME",
        user_message="MESSAGE-UTILISATEUR",
        workdir=tmp_path,
        max_turns=7,
        max_budget_usd=0.25,
        adaptive_thinking=adaptive,
        output_schema={"type": "object", "properties": {"summary": {"type": "string"}}},
    )


# --- build_options ---


def test_options_du_tri_sans_aucun_outil(tmp_path: Path) -> None:
    options = build_options(make_request(tmp_path, kind="triage"), credentials=CREDS)
    assert options.tools == []
    assert options.allowed_tools == []


def test_options_du_rapport_avec_les_sept_outils_exacts(tmp_path: Path) -> None:
    options = build_options(make_request(tmp_path), credentials=CREDS)
    assert options.tools == list(REPORT_TOOLS)
    assert options.allowed_tools == list(REPORT_TOOLS)
    assert "Bash" not in (options.tools or [])
    assert "Bash" not in options.allowed_tools


def test_options_sans_serveur_mcp_ni_reglage_charge(tmp_path: Path) -> None:
    options = build_options(make_request(tmp_path), credentials=CREDS)
    assert options.mcp_servers == {}
    assert options.strict_mcp_config is True
    assert options.setting_sources == []
    assert options.permission_mode == "dontAsk"


def test_options_masquent_le_jeton_du_tableau(tmp_path: Path) -> None:
    options = build_options(make_request(tmp_path), credentials=CREDS)
    assert options.env.get("KANBAN_TOKEN_USER") == ""
    # Seul le jeton de la source de facturation choisie (ticket 09) garde sa valeur.
    for name, value in options.env.items():
        if "TOKEN" in name and name != "CLAUDE_CODE_OAUTH_TOKEN":
            assert value == ""


def test_options_reprennent_la_requete(tmp_path: Path) -> None:
    request = make_request(tmp_path)
    options = build_options(request, credentials=CREDS)
    assert options.model == "claude-sonnet-5-5"
    assert options.cwd == tmp_path
    assert options.system_prompt == "PROMPT-SYSTEME"  # une chaîne, pas le préréglage claude_code
    assert options.max_turns == 7
    assert options.max_budget_usd == 0.25
    assert options.output_format == {"type": "json_schema", "schema": request.output_schema}


def test_reflexion_adaptative_si_la_requete_le_demande(tmp_path: Path) -> None:
    options = build_options(make_request(tmp_path, adaptive=True), credentials=CREDS)
    assert options.thinking == {"type": "adaptive"}


def test_reflexion_desactivee_sinon(tmp_path: Path) -> None:
    options = build_options(make_request(tmp_path, adaptive=False), credentials=CREDS)
    assert options.thinking == {"type": "disabled"}


# --- SdkRunner : traduction des messages ---


def result(subtype: str = "success", **fields: Any) -> ResultMessage:
    values: dict[str, Any] = {
        "subtype": subtype,
        "duration_ms": 1200,
        "duration_api_ms": 1000,
        "is_error": subtype != "success",
        "num_turns": 3,
        "session_id": "sess-1",
        "total_cost_usd": 0.0123,
    }
    values.update(fields)
    return ResultMessage(**values)


def rate_limit(status: str, resets_at: int | None = RESETS_AT) -> RateLimitEvent:
    info = RateLimitInfo(status=status, resets_at=resets_at, rate_limit_type="five_hour")  # type: ignore[arg-type]
    return RateLimitEvent(rate_limit_info=info, uuid="u1", session_id="sess-1")


def scripted(*messages: Any, then: BaseException | None = None) -> Callable[..., AsyncIterator[Any]]:
    async def query(**_: Any) -> AsyncIterator[Any]:
        for message in messages:
            yield message
        if then is not None:
            raise then

    return query


def run(query: Callable[..., AsyncIterator[Any]], tmp_path: Path) -> AgentOutcome:
    return asyncio.run(SdkRunner(credentials=CREDS, query=query).run(make_request(tmp_path)))


def test_succes_avec_sortie_structuree_cout_et_tours(tmp_path: Path) -> None:
    outcome = run(scripted(result(structured_output={"summary": "ok"})), tmp_path)
    assert outcome.status == "success"
    assert outcome.structured_output == {"summary": "ok"}
    assert outcome.cost_usd == 0.0123
    assert outcome.turns == 3
    assert outcome.session_id == "sess-1"
    assert outcome.resets_at is None


def test_cout_inconnu_reste_none(tmp_path: Path) -> None:
    outcome = run(scripted(result(total_cost_usd=None, structured_output={})), tmp_path)
    assert outcome.status == "success"
    assert outcome.cost_usd is None


def test_la_requete_est_transmise_a_query(tmp_path: Path) -> None:
    seen: dict[str, Any] = {}

    async def query(**kwargs: Any) -> AsyncIterator[Any]:
        seen.update(kwargs)
        yield result(structured_output={})

    asyncio.run(SdkRunner(credentials=CREDS, query=query).run(make_request(tmp_path)))
    assert seen["prompt"] == "MESSAGE-UTILISATEUR"
    assert seen["options"].model == "claude-sonnet-5-5"
    assert seen["options"].cwd == tmp_path


@pytest.mark.parametrize(
    ("subtype", "status"),
    [
        ("error_max_turns", "max_turns"),
        ("error_max_budget_usd", "budget_exceeded"),
        ("error_during_execution", "failed"),
    ],
)
def test_sous_types_d_erreur_traduits(tmp_path: Path, subtype: str, status: str) -> None:
    outcome = run(scripted(result(subtype)), tmp_path)
    assert outcome.status == status
    assert outcome.cost_usd == 0.0123


def test_limite_d_usage_refusee_donne_rate_limited_avec_heure_utc(tmp_path: Path) -> None:
    outcome = run(
        scripted(rate_limit("rejected"), result("error_during_execution", api_error_status=429)),
        tmp_path,
    )
    assert outcome.status == "rate_limited"
    assert outcome.resets_at == datetime.fromtimestamp(RESETS_AT, UTC)
    assert outcome.resets_at is not None
    assert outcome.resets_at.utcoffset() is not None


def test_erreur_assistant_rate_limit_sans_heure(tmp_path: Path) -> None:
    message = AssistantMessage(content=[], model="m", error="rate_limit")
    outcome = run(scripted(message, result("error_during_execution")), tmp_path)
    assert outcome.status == "rate_limited"
    assert outcome.resets_at is None


def test_statut_429_seul_donne_rate_limited(tmp_path: Path) -> None:
    outcome = run(scripted(result("error_during_execution", api_error_status=429)), tmp_path)
    assert outcome.status == "rate_limited"


def test_avertissement_de_limite_ne_bloque_pas(tmp_path: Path) -> None:
    outcome = run(
        scripted(rate_limit("allowed_warning"), result(structured_output={"summary": "ok"})), tmp_path
    )
    assert outcome.status == "success"


def test_flux_sans_resultat_donne_failed(tmp_path: Path) -> None:
    outcome = run(scripted(AssistantMessage(content=[], model="m")), tmp_path)
    assert outcome.status == "failed"


def test_plantage_du_cli_donne_failed_sans_lever(tmp_path: Path) -> None:
    outcome = run(scripted(then=ProcessError("boom", exit_code=1, stderr="SECRET-STDERR")), tmp_path)
    assert outcome.status == "failed"


def test_result_error_max_turns_est_traduite(tmp_path: Path) -> None:
    error = ResultError("limite", data={"subtype": "error_max_turns"})
    outcome = run(scripted(then=error), tmp_path)
    assert outcome.status in ("max_turns", "failed")


def test_plantage_apres_limite_d_usage_donne_rate_limited(tmp_path: Path) -> None:
    outcome = run(scripted(rate_limit("rejected"), then=ProcessError("quota", exit_code=1)), tmp_path)
    assert outcome.status == "rate_limited"
    assert outcome.resets_at == datetime.fromtimestamp(RESETS_AT, UTC)


# --- Annulation ---


def test_annuler_la_tache_ferme_le_generateur_du_sdk(tmp_path: Path) -> None:
    state = {"started": False, "closed": False}

    async def blocked(**_: Any) -> AsyncIterator[Any]:
        try:
            state["started"] = True
            await asyncio.Event().wait()
            yield None
        finally:
            state["closed"] = True

    async def scenario() -> bool:
        task = asyncio.ensure_future(
            SdkRunner(credentials=CREDS, query=blocked).run(make_request(tmp_path))
        )
        while not state["started"]:
            await asyncio.sleep(0)
        task.cancel()
        try:
            await task
        except asyncio.CancelledError:
            return True
        return False

    assert asyncio.run(scenario()) is True
    assert state["closed"] is True


# --- Ticket 08 : images et options du juge ---


JUDGE = PROFILES["review"]


def review_request(tmp_path: Path, images: tuple[bytes, ...] = ()) -> AgentRequest:
    """Requête du juge construite depuis le vrai profil `review`, comme le réconciliateur."""
    return AgentRequest(
        billing_source="subscription",
        kind=JUDGE["kind"],
        model=JUDGE["model"],
        tools=JUDGE["tools"],
        system_prompt="PROMPT-JUGE",
        user_message="MESSAGE-JUGE",
        workdir=tmp_path,
        max_turns=JUDGE["max_turns"],
        max_budget_usd=JUDGE["max_budget_usd"],
        adaptive_thinking=False,
        output_schema={"type": "object"},
        images=images,
    )


async def collect_prompt(prompt: Any) -> list[Any]:
    return [message async for message in prompt]


def captured_prompt(request: AgentRequest) -> Any:
    seen: dict[str, Any] = {}

    async def query(**kwargs: Any) -> AsyncIterator[Any]:
        seen.update(kwargs)
        if not isinstance(kwargs["prompt"], str):
            seen["messages"] = await collect_prompt(kwargs["prompt"])
        yield result(structured_output={})

    asyncio.run(SdkRunner(credentials=CREDS, query=query).run(request))
    return seen


@pytest.mark.factory_green_ok(reason="caractérisation : le profil review du ticket 00 est déjà fixé")
def test_le_profil_du_juge_est_sonnet_sans_outil_a_duree_tours_et_budget_fixes() -> None:
    assert JUDGE["model"] == "claude-sonnet-5-5"
    assert JUDGE["tools"] == ()
    assert JUDGE["max_run_seconds"] == 120.0
    assert JUDGE["max_turns"] == 3
    assert JUDGE["max_budget_usd"] == 0.15
    assert JUDGE["card_budget_applies"] is False


@pytest.mark.factory_green_ok(reason="options construites depuis le vrai profil review, déjà sans outil")
def test_options_du_juge_sans_outil_ni_mcp_ni_reglage(tmp_path: Path) -> None:
    options = build_options(review_request(tmp_path), credentials=CREDS)
    assert options.tools == []
    assert options.allowed_tools == []
    assert options.mcp_servers == {}
    assert options.setting_sources == []
    assert options.max_turns == 3
    assert options.max_budget_usd == 0.15


@pytest.mark.factory_green_ok(reason="F-016 : le vrai profil review n'a déjà aucun outil")
def test_options_du_juge_ne_suivent_pas_les_outils_du_rapport(tmp_path: Path) -> None:
    options = build_options(review_request(tmp_path), credentials=CREDS)
    assert options.tools == []
    assert options.model == "claude-sonnet-5-5"
    assert "Bash" not in options.allowed_tools
    assert "Write" not in options.allowed_tools


@pytest.mark.factory_green_ok(reason="sans image, comportement de l'étape 3 inchangé")
def test_sans_image_le_prompt_reste_la_chaine(tmp_path: Path) -> None:
    seen = captured_prompt(review_request(tmp_path))
    assert seen["prompt"] == "MESSAGE-JUGE"


def test_avec_images_un_seul_message_texte_puis_images_dans_l_ordre(tmp_path: Path) -> None:
    pages = (b"\x89PNG-page-1", b"\x89PNG-page-2")
    seen = captured_prompt(review_request(tmp_path, pages))
    assert not isinstance(seen["prompt"], str)
    assert len(seen["messages"]) == 1
    message = seen["messages"][0]
    assert message["type"] == "user"
    assert message.get("session_id") == ""
    assert message["message"]["role"] == "user"
    content = message["message"]["content"]
    assert content[0] == {"type": "text", "text": "MESSAGE-JUGE"}
    assert [block["type"] for block in content[1:]] == ["image", "image"]
    for block, page in zip(content[1:], pages, strict=True):
        assert block["source"] == {
            "type": "base64",
            "media_type": "image/png",
            "data": base64.b64encode(page).decode("ascii"),
        }


@pytest.mark.factory_green_ok(reason="les options ne changent pas avec les images (étape 3)")
def test_avec_images_les_options_sont_celles_de_la_requete(tmp_path: Path) -> None:
    pages = (b"\x89PNG",)
    with_images = captured_prompt(review_request(tmp_path, pages))["options"]
    without = captured_prompt(review_request(tmp_path))["options"]
    assert with_images.tools == without.tools == []
    assert with_images.mcp_servers == without.mcp_servers == {}
    assert with_images.setting_sources == without.setting_sources == []
    assert with_images.system_prompt == without.system_prompt == "PROMPT-JUGE"
