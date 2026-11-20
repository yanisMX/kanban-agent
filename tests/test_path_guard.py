"""Ticket 04 : garde de chemins (seam 4, fonction pure) et son branchement en hook PreToolUse.

`check_tool_call` est testée sur un dossier temporaire ; le hook est lu dans `build_options`
(l'entrée exposée au SDK, F-014) sans lancer l'agent.
"""

import asyncio
from pathlib import Path
from typing import Any

import pytest

from app.orchestrator.path_guard import check_tool_call
from app.orchestrator.ports import AgentRequest
from app.orchestrator.sdk_runner import build_options


@pytest.fixture
def root(tmp_path: Path) -> Path:
    carte = tmp_path / "carte"
    (carte / "sous" / "dossier").mkdir(parents=True)
    outside = tmp_path / "dehors"
    outside.mkdir()
    (outside / "secret.txt").write_text("secret", encoding="utf-8")
    (carte / "lien").symlink_to(outside, target_is_directory=True)
    (carte / "lien_fichier").symlink_to(outside / "secret.txt")
    return carte


# --- Permis ---


@pytest.mark.parametrize(
    ("tool", "tool_input"),
    [
        ("Read", {"file_path": "rapport.md"}),
        ("Write", {"file_path": "rapport.md", "content": "x"}),
        ("Edit", {"file_path": "sous/dossier/a.md"}),
        ("Read", {"file_path": "./a"}),
        ("Glob", {"pattern": "*.md"}),
        ("Glob", {"pattern": "**/*.md", "path": "sous"}),
        ("Grep", {"pattern": "/etc/passwd"}),  # le motif est une expression régulière, pas un chemin
        ("Grep", {"pattern": "x", "glob": "*.md"}),
        ("WebSearch", {"query": "marché du vélo"}),
        ("WebFetch", {"url": "https://example.com", "prompt": "résume"}),
        ("StructuredOutput", {"summary": "ok"}),
    ],
)
def test_garde_permet_les_appels_dans_le_dossier(
    root: Path, tool: str, tool_input: dict[str, Any]
) -> None:
    assert check_tool_call(tool, tool_input, root) is None


def test_garde_permet_le_dossier_lui_meme(root: Path) -> None:
    assert check_tool_call("Glob", {"pattern": "*", "path": str(root)}, root) is None
    assert check_tool_call("Grep", {"pattern": "x", "path": "."}, root) is None


def test_garde_permet_un_chemin_absolu_dans_le_dossier(root: Path) -> None:
    assert check_tool_call("Read", {"file_path": str(root / "rapport.md")}, root) is None


# --- Refusés ---


@pytest.mark.parametrize(
    ("tool", "tool_input"),
    [
        ("Read", {"file_path": "../x"}),
        ("Write", {"file_path": "sous/../../x", "content": "x"}),
        ("Edit", {"file_path": "/etc/passwd"}),
        ("Read", {"file_path": "/data/kanban.db"}),
        ("Read", {"file_path": "~/.claude/x"}),
        ("Read", {"file_path": "~"}),
        ("Read", {"file_path": "lien/secret.txt"}),
        ("Read", {"file_path": "lien_fichier"}),
        ("Write", {"file_path": "lien/nouveau.md", "content": "x"}),
        ("Glob", {"pattern": "*", "path": "lien"}),
        ("Glob", {"pattern": "*", "path": "/etc"}),
        ("Grep", {"pattern": "x", "path": "../"}),
        ("Glob", {"pattern": "/data/**"}),
        ("Glob", {"pattern": "../**"}),
        ("Glob", {"pattern": "sous/../../*"}),
        ("Glob", {"pattern": "~/*"}),
        ("Grep", {"pattern": "x", "glob": "../*"}),
        ("Grep", {"pattern": "x", "glob": "/etc/*"}),
        ("Read", {}),
        ("Write", {"content": "x"}),
        ("Edit", {"old_string": "a", "new_string": "b"}),
        ("Read", {"file_path": ""}),
        ("Read", {"file_path": 12}),
        ("Read", {"file_path": "a\x00b"}),
        ("Bash", {"command": "ls"}),
        ("NotebookEdit", {"notebook_path": "a.ipynb"}),
        ("Task", {"prompt": "x"}),
        ("Agent", {"prompt": "x"}),
        ("mcp__x__y", {}),
    ],
)
def test_garde_refuse_ce_qui_sort_du_dossier_ou_hors_liste_blanche(
    root: Path, tool: str, tool_input: dict[str, Any]
) -> None:
    reason = check_tool_call(tool, tool_input, root)
    assert isinstance(reason, str)
    assert reason != ""
    assert str(root.parent) not in reason  # pas de chemin absolu du serveur


# --- Branchement : le hook PreToolUse construit par build_options ---


def _request(workdir: Path) -> AgentRequest:
    return AgentRequest(
        kind="work",
        model="claude-sonnet-5-5",
        tools=("Read", "Write", "Edit", "Glob", "Grep", "WebSearch", "WebFetch"),
        system_prompt="système",
        user_message="message",
        workdir=workdir,
        max_turns=20,
        max_budget_usd=0.5,
        adaptive_thinking=False,
        output_schema={"type": "object"},
    )


def _decision(workdir: Path, tool: str, tool_input: dict[str, Any]) -> dict[str, Any]:
    options = build_options(_request(workdir))
    assert options.hooks is not None
    matchers = options.hooks["PreToolUse"]
    assert len(matchers) == 1
    hook = matchers[0].hooks[0]
    event: Any = {
        "hook_event_name": "PreToolUse",
        "tool_name": tool,
        "tool_input": tool_input,
        "tool_use_id": "t1",
    }
    return dict(asyncio.run(hook(event, "t1", {"signal": None})))  # type: ignore[arg-type]


def test_le_hook_refuse_un_chemin_hors_du_dossier(root: Path) -> None:
    result = _decision(root, "Read", {"file_path": "../../etc/passwd"})
    output = result["hookSpecificOutput"]
    assert output["hookEventName"] == "PreToolUse"
    assert output["permissionDecision"] == "deny"
    assert output["permissionDecisionReason"]


def test_le_hook_refuse_bash(root: Path) -> None:
    result = _decision(root, "Bash", {"command": "cat /data/kanban.db"})
    assert result["hookSpecificOutput"]["permissionDecision"] == "deny"


def test_le_hook_laisse_passer_un_appel_dans_le_dossier(root: Path) -> None:
    result = _decision(root, "Write", {"file_path": "rapport.md", "content": "x"})
    assert result.get("hookSpecificOutput", {}).get("permissionDecision") != "deny"


def test_le_hook_est_en_echec_ferme(root: Path) -> None:
    options = build_options(_request(root))
    assert options.hooks is not None
    assert options.hooks["PreToolUse"][0].on_failure == "block"
    assert options.hooks["PreToolUse"][0].matcher is None
