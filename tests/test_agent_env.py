"""Ticket 02 : l'agent /run ne voit aucun jeton, l'image reste non-root."""

import importlib
import re
import sys
from pathlib import Path
from types import ModuleType

import pytest

ROOT = Path(__file__).resolve().parent.parent
TOKEN_NAMES = [
    "AGENT_TOKEN",
    "KANBAN_TOKEN_USER",
    "KANBAN_TOKEN_TRIAGE",
    "KANBAN_TOKEN_WORKER",
    "KANBAN_TOKEN_REVIEWER",
]


def _app_main(monkeypatch: pytest.MonkeyPatch) -> ModuleType:
    monkeypatch.setenv("AGENT_TOKEN", "jeton-api-factice-de-test")
    monkeypatch.setenv("KANBAN_TOKEN_USER", "jeton-user-factice")
    monkeypatch.setenv("KANBAN_TOKEN_TRIAGE", "jeton-triage-factice")
    monkeypatch.setenv("KANBAN_TOKEN_WORKER", "jeton-worker-factice")
    monkeypatch.setenv("KANBAN_TOKEN_REVIEWER", "jeton-reviewer-factice")
    monkeypatch.setenv("ANTHROPIC_API_KEY", "cle-anthropic-factice")
    monkeypatch.delitem(sys.modules, "app.main", raising=False)
    return importlib.import_module("app.main")


def test_agent_options_blank_the_five_token_variables(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    options = _app_main(monkeypatch).agent_options(tmp_path)
    expected = {name: "" for name in TOKEN_NAMES}
    assert options.env == expected, f"env de l'agent : {sorted(options.env)}"


def test_agent_options_do_not_touch_the_process_environment(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    import os

    options = _app_main(monkeypatch).agent_options(tmp_path)
    assert options.env.get("KANBAN_TOKEN_USER") == ""
    assert os.environ["KANBAN_TOKEN_USER"] == "jeton-user-factice"


@pytest.mark.factory_green_ok(reason="caractérisation : la clé d'API n'est pas écrasée")
def test_agent_options_keep_anthropic_api_key(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    options = _app_main(monkeypatch).agent_options(tmp_path)
    assert "ANTHROPIC_API_KEY" not in options.env


@pytest.mark.factory_green_ok(reason="caractérisation : les autres options ne changent pas")
def test_agent_options_other_fields_unchanged(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    module = _app_main(monkeypatch)
    options = module.agent_options(tmp_path, 0.01)
    assert options.allowed_tools == ["Read", "Write", "Edit", "Glob", "Grep", "Bash"]
    assert options.setting_sources == []
    assert options.max_budget_usd == 0.01
    assert options.cwd == str(tmp_path)


def _last_user(text: str) -> str | None:
    last = None
    for line in text.splitlines():
        line = re.sub(r"\s+#.*$", "", line).strip()
        match = re.match(r"^USER\s+(\S.*)$", line, re.IGNORECASE)
        if match:
            last = match.group(1).strip()
    return last


def _runs_as_app(text: str) -> bool:
    return _last_user(text) == "app"


@pytest.mark.factory_green_ok(reason="caractérisation : le Dockerfile finit déjà par USER app")
def test_real_dockerfile_ends_with_user_app() -> None:
    assert _runs_as_app((ROOT / "Dockerfile").read_text()), "dernière USER différente de app"


@pytest.mark.factory_green_ok(reason="caractérisation : le contrôle du parseur")
@pytest.mark.parametrize(
    "text",
    [
        "FROM x\nUSER app\nUSER root\n",
        "FROM x\nUSER 1000\n",
        "FROM x\nUSER app:app\n",
        "FROM x\nRUN true\n",
        "FROM x\nUSER app\n# USER app\nUSER root # tard\n",
    ],
)
def test_dockerfile_check_rejects_other_last_user(text: str) -> None:
    assert not _runs_as_app(text)


@pytest.mark.factory_green_ok(reason="caractérisation : le contrôle du parseur")
def test_dockerfile_check_accepts_user_app_case_insensitive() -> None:
    assert _runs_as_app("FROM x\nuser root\nUser app\n")
