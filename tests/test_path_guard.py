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
from app.orchestrator.profiles import BillingCredentials
from app.orchestrator.sdk_runner import build_options

CREDS = BillingCredentials(subscription_token="jeton-test", api_key="cle-test")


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
        billing_source="subscription",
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
    options = build_options(_request(workdir), credentials=CREDS)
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
    options = build_options(_request(root), credentials=CREDS)
    assert options.hooks is not None
    assert options.hooks["PreToolUse"][0].on_failure == "block"
    assert options.hooks["PreToolUse"][0].matcher is None


# --- Ticket 03 : motifs à accolades ou `..` ---


@pytest.mark.parametrize(
    ("tool", "tool_input"),
    [
        ("Glob", {"pattern": "{..,x}/{..,y}/*"}),
        ("Glob", {"pattern": "{a,b}"}),
        ("Glob", {"pattern": "x}"}),
        ("Glob", {"pattern": "a..b"}),
        ("Glob", {"pattern": "*.{md,txt}", "path": "sous"}),
        ("Grep", {"pattern": "x", "glob": "{..,x}/*"}),
        ("Grep", {"pattern": "x", "glob": "*.{md,txt}"}),
        ("Grep", {"pattern": "x", "glob": "a..b"}),
        ("Grep", {"pattern": "x", "glob": "x}"}),
    ],
)
def test_garde_refuse_les_motifs_a_accolades_ou_points_doubles(
    root: Path, tool: str, tool_input: dict[str, Any]
) -> None:
    reason = check_tool_call(tool, tool_input, root)
    assert reason == "Motif hors du dossier de la carte."


@pytest.mark.parametrize(
    ("tool", "tool_input"),
    [
        ("Glob", {"pattern": "**/*.md"}),
        ("Glob", {"pattern": "notes/*.txt"}),
        ("Glob", {"pattern": "[ab]?.md"}),
        ("Grep", {"pattern": "x", "glob": "**/*.md"}),
        ("Grep", {"pattern": "x", "glob": "notes/*.txt"}),
        ("Grep", {"pattern": "x{2}"}),  # le motif de Grep est une regex, seul `glob` est contrôlé
    ],
)
@pytest.mark.factory_green_ok(reason="contrôle : les motifs ordinaires restent permis")
def test_garde_permet_les_motifs_ordinaires(root: Path, tool: str, tool_input: dict[str, Any]) -> None:
    assert check_tool_call(tool, tool_input, root) is None


@pytest.mark.factory_green_ok(reason="existant : `..` seul est déjà refusé par la règle des segments")
def test_garde_refuse_le_motif_point_double_seul(root: Path) -> None:
    assert check_tool_call("Glob", {"pattern": ".."}, root) == "Motif hors du dossier de la carte."


# --- Ticket 03 : URL de WebFetch ---


def _fetch(url: object) -> dict[str, Any]:
    return {"url": url, "prompt": "résume"}


_PRIVATE_HOSTS = [
    "127.0.0.1",
    "10.0.0.5",
    "172.16.0.1",
    "192.168.1.1",
    "169.254.169.254",
    "0.0.0.0",
    "100.64.0.1",
    "[::1]",
    "[fc00::1]",
    "[fe80::1%25eth0]",
    "[::ffff:127.0.0.1]",
    "[::7f00:1]",
    "[64:ff9b::7f00:1]",
    "[2002:7f00:1::]",
    "2130706433",
    "0x7f.0.0.1",
    "0177.0.0.1",
    "127.1",
    "127%2e0%2e0%2e1",
    "127.0.0.%31",
    "127.0.0.1%2e",
    "１２７．０．０．１",
]


@pytest.mark.factory_green_ok(
    reason=(
        "cas ajoutés après la review 03-1, déjà refusés par le code ; "
        "retirer le contrôle d'alphabet de l'hôte (_check_host) "
        "rend 127.0.0.%31 et 127.0.0.1%2e rouges"
    )
)
@pytest.mark.parametrize("host", _PRIVATE_HOSTS)
def test_garde_refuse_webfetch_vers_une_adresse_non_publique(root: Path, host: str) -> None:
    reason = check_tool_call("WebFetch", _fetch(f"https://{host}/"), root)
    assert isinstance(reason, str)
    assert reason != ""
    assert host not in reason
    assert "https://" not in reason


@pytest.mark.factory_green_ok(
    reason=(
        "cas ajouté après la review 03-1, déjà refusé par le code ; "
        "retirer le contrôle de l'antislash dans _check_url "
        "rend https://example.com/a\\b rouge"
    )
)
@pytest.mark.parametrize(
    "url",
    [
        "http://example.com",
        "ftp://example.com/",
        "file:///etc/passwd",
        "https:///x",
        "https://user@example.com/",
        "https://user:pw@example.com/",
        "https://localhost/",
        "https://LOCALHOST/",
        "https://localhost./",
        "https://x.localhost/",
        "https://agent/",
        "https://agent.:8000/",
        "https://caddy/",
        "https://127.0.0.1\\.evil.com/",
        "https://example.com/a\\b",
        "https://example.com/a b",
        "https://example.com/\x07",
        "https://example.com:99999/",
        "",
    ],
)
def test_garde_refuse_webfetch_vers_une_url_invalide_ou_interne(root: Path, url: str) -> None:
    reason = check_tool_call("WebFetch", _fetch(url), root)
    assert isinstance(reason, str)
    assert reason != ""
    assert "example.com" not in reason
    assert "https://" not in reason


@pytest.mark.parametrize("tool_input", [{}, {"prompt": "x"}, {"url": 12}, {"url": None}])
def test_garde_refuse_webfetch_sans_url_valide(root: Path, tool_input: dict[str, Any]) -> None:
    assert isinstance(check_tool_call("WebFetch", tool_input, root), str)


@pytest.mark.parametrize(
    "url",
    [
        "https://example.com/page",
        "HTTPS://Example.com/",
        "https://93.184.215.14/",
        "https://example.com:8443/x",
    ],
)
@pytest.mark.factory_green_ok(reason="contrôle : une URL publique en https reste permise")
def test_garde_permet_webfetch_vers_un_hote_public(root: Path, url: str) -> None:
    assert check_tool_call("WebFetch", _fetch(url), root) is None


# --- Ticket 03 : entrée exposée (hook PreToolUse, F-014) ---


@pytest.mark.parametrize(
    ("tool", "tool_input"),
    [
        ("Glob", {"pattern": "{..,x}/{..,y}/*"}),
        ("Grep", {"pattern": "x", "glob": "*.{md,txt}"}),
        ("WebFetch", _fetch("http://example.com")),
        ("WebFetch", _fetch("https://169.254.169.254/")),
        ("WebFetch", _fetch("https://[::ffff:127.0.0.1]/")),
        ("WebFetch", _fetch("https://0x7f.0.0.1/")),
        ("WebFetch", _fetch("https://user@example.com/")),
        ("WebFetch", _fetch("https://caddy/")),
    ],
)
def test_le_hook_refuse_les_motifs_et_les_urls_interdits(
    root: Path, tool: str, tool_input: dict[str, Any]
) -> None:
    output = _decision(root, tool, tool_input).get("hookSpecificOutput", {})
    assert output.get("permissionDecision") == "deny"
    reason = output.get("permissionDecisionReason")
    assert isinstance(reason, str)
    assert reason
    assert "example.com" not in reason
    assert "169.254" not in reason
