"""Déploiement : les fichiers de l'image et du compose, lus par les tests (seam 5)."""

import re
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
TOKENS = ["USER", "TRIAGE", "WORKER", "REVIEWER"]


def _read(relative: str) -> str:
    path = ROOT / relative
    assert path.is_file(), f"{relative} est absent"
    return path.read_text()


def _code_lines(text: str) -> list[str]:
    """Lignes sans commentaires ni lignes vides, espaces de fin retirés."""
    lines = [re.sub(r"\s+#.*$", "", line).rstrip() for line in text.splitlines()]
    return [line for line in lines if line.strip() and not line.lstrip().startswith("#")]


def _agent_service() -> list[str]:
    lines = _code_lines(_read("docker-compose.yml"))
    block: list[str] = []
    inside = False
    for line in lines:
        if re.match(r"^  agent:\s*$", line):
            inside = True
            continue
        if inside and re.match(r"^  \S", line):
            break
        if inside:
            block.append(line.strip())
    assert block, "service agent introuvable"
    return block


def _top_level_volumes() -> list[str]:
    lines = _code_lines(_read("docker-compose.yml"))
    names: list[str] = []
    inside = False
    for line in lines:
        if re.match(r"^volumes:\s*$", line):
            inside = True
            continue
        if inside and re.match(r"^\S", line):
            break
        if inside:
            names.append(line.strip().rstrip(":"))
    return names


def _dockerfile_text() -> str:
    # Joint les continuations de ligne pour lire chaque instruction d'un bloc.
    return "\n".join(_code_lines(_read("Dockerfile"))).replace("\\\n", " ")


def test_service_mounts_kanban_data_on_data() -> None:
    assert "- kanban-data:/data" in _agent_service()


def test_kanban_data_volume_is_declared() -> None:
    assert "kanban-data" in _top_level_volumes()


def test_database_volume_is_distinct_from_work() -> None:
    mounts = [line[2:] for line in _agent_service() if line.startswith("- ") and ":" in line]
    targets = {m.split(":")[1] for m in mounts}
    assert "/data" in targets and "/work" in targets
    assert not any(m.startswith("kanban-data:") and m.split(":")[1] == "/work" for m in mounts)
    assert not any(m.startswith("agent-work:") and m.split(":")[1] == "/data" for m in mounts)


def test_service_sets_kanban_db_in_data() -> None:
    block = _agent_service()
    assert "environment:" in block
    assert any(re.fullmatch(r"KANBAN_DB:\s*[\"']?/data/kanban\.db[\"']?", line) for line in block)


def test_service_publishes_no_port() -> None:
    block = _agent_service()
    assert "- kanban-data:/data" in block, "service agent sans volume de données"
    assert not any(line.startswith("ports:") for line in block)


def test_image_creates_data_owned_by_app() -> None:
    text = _dockerfile_text()
    mkdir = re.search(r"mkdir -p ([^&\n]*)", text)
    chown = re.search(r"chown -R app:app ([^&\n]*)", text)
    assert mkdir and "/data" in mkdir.group(1).split()
    assert chown and "/data" in chown.group(1).split()


def test_image_installs_sqlite3() -> None:
    install = re.search(r"apt-get install([^&\n]*)", _dockerfile_text())
    assert install and "sqlite3" in install.group(1).split()


def test_image_runs_the_composition_root_as_factory_on_port_8000() -> None:
    cmd = re.search(r"(?m)^CMD (\[.*\])\s*$", _dockerfile_text())
    assert cmd, "CMD absent"
    args = re.findall(r'"([^"]*)"', cmd.group(1))
    assert args[:2] == ["uvicorn", "app.server:create_app"]
    assert "--factory" in args
    assert args[args.index("--port") + 1] == "8000"


def _requirement(name: str) -> str | None:
    for line in _code_lines(_read("requirements.txt")):
        if re.match(rf"{re.escape(name)}\s*([<>=!~\[]|$)", line.strip()):
            return re.sub(r"\s+", "", line.strip())
    return None


def test_requirements_bound_mcp() -> None:
    assert _requirement("mcp") == "mcp>=2.3,<3"


def test_requirements_bound_pydantic() -> None:
    assert _requirement("pydantic") == "pydantic>=2"


@pytest.mark.parametrize("actor", TOKENS)
def test_env_example_lists_empty_token(actor: str) -> None:
    lines = [line.strip() for line in _read(".env.example").splitlines()]
    assert f"KANBAN_TOKEN_{actor}=" in lines


def test_env_example_documents_token_generation_in_a_comment() -> None:
    comments = [line for line in _read(".env.example").splitlines() if line.lstrip().startswith("#")]
    assert any("openssl rand -hex 32" in line for line in comments)
    assert any("KANBAN_TOKEN" in line for line in comments), "commentaire sans lien aux jetons"


def test_compose_pins_the_project_name() -> None:
    # Les volumes de production s'appellent agent-hetzner_* : le nom ne doit pas suivre le dossier.
    assert "name: agent-hetzner" in _code_lines(_read("docker-compose.yml"))


@pytest.mark.parametrize("script", ["deploy.sh", "deploy-hook.sh", "server-deploy.sh"])
def test_deploy_scripts_are_strict_and_executable(script: str) -> None:
    path = ROOT / "scripts" / script
    assert path.stat().st_mode & 0o111, f"scripts/{script} n'est pas exécutable"
    assert "set -euo pipefail" in _code_lines(_read(f"scripts/{script}"))


def _code(relative: str) -> str:
    return "\n".join(_code_lines(_read(relative)))


def test_manual_deploy_keeps_its_two_gates() -> None:
    # Porte 1 : un commit de main seulement. Porte 2 : CI verte sur ce commit.
    code = _code("scripts/deploy.sh")
    assert "git merge-base --is-ancestor" in code
    assert "gh run list --commit" in code


def test_server_entry_point_trusts_nothing_it_receives() -> None:
    # La clé de GitHub Actions n'atteint que ce script : SHA complet et commit de main exigés.
    code = _code("scripts/deploy-hook.sh")
    assert "^[0-9a-f]{40}$" in code
    assert "git merge-base --is-ancestor" in code
    assert ':scripts/server-deploy.sh" | bash -s' in code


def test_server_deploy_locks_refuses_a_modified_clone_and_pins_the_commit() -> None:
    code = _code("scripts/server-deploy.sh")
    assert "flock -n" in code
    assert "git status --porcelain" in code
    assert "git checkout --quiet --detach" in code


def test_deploy_workflow_runs_after_a_green_ci_on_main_without_permissions() -> None:
    lines = _code_lines(_read(".github/workflows/deploy.yml"))
    assert "workflow_run:" in [line.strip() for line in lines]
    assert "branches: [main]" in [line.strip() for line in lines]
    assert "permissions: {}" in lines
    code = "\n".join(lines)
    assert "github.event.workflow_run.conclusion == 'success'" in code
    assert "StrictHostKeyChecking=yes" in code
    # Aucune action tierce ne doit s'exécuter à côté de la clé SSH de production.
    assert not any(line.strip().startswith(("uses:", "- uses:")) for line in lines)
