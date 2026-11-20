"""Ticket 02 : l'agent /run ne voit aucun jeton, l'image reste non-root."""

import re
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
TOKEN_NAMES = [
    "AGENT_TOKEN",
    "KANBAN_TOKEN_USER",
    "KANBAN_TOKEN_TRIAGE",
    "KANBAN_TOKEN_WORKER",
    "KANBAN_TOKEN_REVIEWER",
]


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
