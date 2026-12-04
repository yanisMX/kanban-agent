"""Déploiement : les fichiers de l'image et du compose, lus par les tests (seam 5)."""

import json
import re
import subprocess
from pathlib import Path
from typing import Any

import pytest

ROOT = Path(__file__).resolve().parent.parent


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


@pytest.mark.factory_green_ok(
    reason="adapté au jeton user seul : la règle vérifiée existe déjà dans le code actuel"
)
def test_env_example_lists_empty_token() -> None:
    lines = [line.strip() for line in _read(".env.example").splitlines()]
    assert "KANBAN_TOKEN_USER=" in lines


def test_env_example_documents_token_generation_in_a_comment() -> None:
    comments = [line for line in _read(".env.example").splitlines() if line.lstrip().startswith("#")]
    assert any("openssl rand -hex 32" in line for line in comments)
    assert any("KANBAN_TOKEN" in line for line in comments), "commentaire sans lien aux jetons"


def test_compose_pins_the_project_name() -> None:
    # Les volumes de production s'appellent agent-hetzner_* : le nom ne doit pas suivre le dossier.
    assert "name: agent-hetzner" in _code_lines(_read("docker-compose.yml"))


@pytest.mark.parametrize("script", ["deploy-hook.sh", "server-deploy.sh"])
def test_deploy_scripts_are_strict_and_executable(script: str) -> None:
    path = ROOT / "scripts" / script
    assert path.stat().st_mode & 0o111, f"scripts/{script} n'est pas exécutable"
    assert "set -euo pipefail" in _code_lines(_read(f"scripts/{script}"))


def _code(relative: str) -> str:
    return "\n".join(_code_lines(_read(relative)))


def test_there_is_no_manual_deploy_from_a_workstation() -> None:
    # Décision : la prod ne se modifie que par le pipeline (main + CI verte).
    assert not (ROOT / "scripts" / "deploy.sh").exists()
    assert "deploy:" not in _code_lines(_read("Makefile"))


def test_server_entry_point_trusts_nothing_it_receives() -> None:
    code = _code("scripts/deploy-hook.sh")
    assert "^[0-9a-f]{40}$" in code
    assert "git merge-base --is-ancestor" in code
    assert "flock -n" in code
    assert ':.env.example"' in code, "les noms du .env doivent venir de .env.example"
    assert ':scripts/server-deploy.sh" | bash -s' in code


def test_server_entry_point_never_writes_the_github_token() -> None:
    code = _code("scripts/deploy-hook.sh")
    assert "GIT_CONFIG_VALUE_0=" in code
    assert "credential" not in code
    assert "$token" not in code.split("auth=", 1)[1].split("\n", 1)[1]


def test_server_deploy_refuses_a_modified_clone_and_pins_the_commit() -> None:
    code = _code("scripts/server-deploy.sh")
    assert "git status --porcelain" in code
    assert "git checkout --quiet --detach" in code
    # Le point d'entrée hors du clone se met à jour depuis le commit, par renommage atomique.
    assert 'mv "$HOME/bin/kanban-deploy.new" "$HOME/bin/kanban-deploy"' in code
    # Le verrou est pris par le point d'entrée ; le reprendre ici bloquerait le déploiement.
    assert "flock" not in code


def _workflow() -> list[str]:
    return _code_lines(_read(".github/workflows/deploy.yml"))


def test_deploy_workflow_runs_only_after_a_green_ci_on_main() -> None:
    stripped = [line.strip() for line in _workflow()]
    assert "workflow_run:" in stripped
    assert "branches: [main]" in stripped
    code = "\n".join(_workflow())
    assert "github.event.workflow_run.conclusion == 'success'" in code
    assert "github.event.workflow_run.event == 'push'" in code
    assert "StrictHostKeyChecking=yes" in code


def test_deploy_workflow_has_read_only_permissions_and_no_third_party_action() -> None:
    lines = _workflow()
    block = lines[lines.index("permissions:") + 1]
    assert block.strip() == "contents: read"
    assert not any(line.strip().startswith(("uses:", "- uses:")) for line in lines)


def _env_example_names() -> list[str]:
    return re.findall(r"^([A-Z][A-Z0-9_]*)=", _read(".env.example"), flags=re.MULTILINE)


def test_deploy_workflow_sends_exactly_the_env_example_variables() -> None:
    names_line = next(line for line in _workflow() if "ENV_NAMES=" in line)
    sent = names_line.split("ENV_NAMES=", 1)[1].strip().strip('"').split()
    assert sent == _env_example_names()


def _cloud_init_hook() -> str:
    lines = _read("deploy/cloud-init.yml").splitlines(keepends=True)
    start = next(i for i, line in enumerate(lines) if line.strip() == "content: |") + 1
    body: list[str] = []
    for line in lines[start:]:
        if line.strip() and not line.startswith("      "):
            break
        body.append(line[6:] if line.strip() else line)
    return "".join(body).rstrip("\n") + "\n"


def test_cloud_init_embeds_the_exact_entry_point() -> None:
    assert _cloud_init_hook() == _read("scripts/deploy-hook.sh")


def test_cloud_init_only_authorizes_the_restricted_github_key() -> None:
    keys = [line for line in _code_lines(_read("deploy/cloud-init.yml")) if "ssh-ed25519" in line]
    assert len(keys) == 1, "une seule clé autorisée : celle de GitHub Actions"
    assert keys[0].strip().startswith('- restrict,command="/home/deploy/bin/kanban-deploy" ')
    assert "PRIVATE KEY" not in _read("deploy/cloud-init.yml")


def test_server_entry_point_has_only_three_fixed_commands() -> None:
    code = _code("scripts/deploy-hook.sh")
    assert "  backup)" in code and "  logs)" in code
    assert ".backup /tmp/kanban-backup.db" in code
    assert "docker compose logs --tail 300" in code


def _jobs_lines(workflow: str) -> list[str]:
    return _code_lines(_read(f".github/workflows/{workflow}"))


def test_backup_workflow_encrypts_before_upload_with_a_pinned_official_action() -> None:
    lines = _jobs_lines("backup.yml")
    code = "\n".join(lines)
    assert "permissions: {}" in lines
    assert "vars.BACKUP_AGE_RECIPIENT" in code
    assert '"SQLite format 3"' in code, "la copie doit être vérifiée avant chiffrement"
    assert code.index('age -r "$AGE_RECIPIENT"') < code.index("actions/upload-artifact@")
    uses = [line.strip() for line in lines if "uses:" in line]
    assert len(uses) == 1, "une seule action : upload-artifact"
    assert re.fullmatch(r"- uses: actions/upload-artifact@[0-9a-f]{40}", uses[0])


def test_logs_workflow_is_manual_without_permissions_or_action() -> None:
    lines = _jobs_lines("logs.yml")
    stripped = [line.strip() for line in lines]
    assert "workflow_dispatch:" in stripped
    assert "schedule:" not in stripped and "push:" not in stripped
    assert "permissions: {}" in lines
    assert not any("uses:" in line for line in lines)


def test_an_older_commit_than_production_is_never_redeployed() -> None:
    # Deux CI peuvent finir dans le désordre : la prod ne doit jamais reculer sans erreur.
    hook = _code("scripts/deploy-hook.sh")
    assert '"$HOME/.kanban-deployed"' in hook
    assert 'git merge-base --is-ancestor "$sha" "$deployed"' in hook
    assert hook.index('"$deployed" != "$sha"') < hook.index("printf '%s\\n' \"$env_content\"")
    server = _code("scripts/server-deploy.sh")
    assert 'mv "$HOME/.kanban-deployed.new" "$HOME/.kanban-deployed"' in server


RETIRED_NAMES = [
    "AGENT_TOKEN",
    "MODEL",
    "KANBAN_TOKEN_TRIAGE",
    "KANBAN_TOKEN_WORKER",
    "KANBAN_TOKEN_REVIEWER",
]


def test_env_example_has_the_daily_budget_with_its_default() -> None:
    assert "DAILY_BUDGET_USD=8" in [line.strip() for line in _read(".env.example").splitlines()]


@pytest.mark.parametrize("name", RETIRED_NAMES)
def test_env_example_no_longer_lists_the_retired_variable(name: str) -> None:
    assert name not in _env_example_names()


def _workflow_env_names() -> list[str]:
    lines = _workflow()
    start = lines.index("        env:") + 1
    names: list[str] = []
    for line in lines[start:]:
        match = re.match(r"^          ([A-Z][A-Z0-9_]*): ", line)
        if not match:
            break
        names.append(match.group(1))
    return names


def test_deploy_workflow_reads_the_daily_budget_from_a_github_variable() -> None:
    assert "          DAILY_BUDGET_USD: ${{ vars.DAILY_BUDGET_USD }}" in _workflow()


@pytest.mark.parametrize("name", RETIRED_NAMES)
def test_deploy_workflow_no_longer_sends_the_retired_variable(name: str) -> None:
    code = "\n".join(_workflow())
    assert name not in _workflow_env_names()
    assert not re.search(rf"\b{name}\b", code), f"{name} subsiste dans deploy.yml"


@pytest.mark.factory_green_ok(reason="caractérisation : l'env: du workflow couvre déjà ENV_NAMES")
def test_deploy_workflow_env_block_matches_the_names_it_sends() -> None:
    names_line = next(line for line in _workflow() if "ENV_NAMES=" in line)
    sent = names_line.split("ENV_NAMES=", 1)[1].strip().strip('"').split()
    assert set(sent) <= set(_workflow_env_names())


@pytest.mark.factory_green_ok(reason="caractérisation : cloud-init ne porte aucune liste de noms")
@pytest.mark.parametrize("name", RETIRED_NAMES)
def test_cloud_init_names_no_retired_variable(name: str) -> None:
    assert not re.search(rf"\b{name}\b", _read("deploy/cloud-init.yml"))


def test_the_retired_api_and_its_page_are_gone() -> None:
    assert not (ROOT / "app" / "main.py").exists()
    assert not (ROOT / "app" / "static").exists()


def _pyproject() -> dict[str, Any]:
    import tomllib

    return tomllib.loads(_read("pyproject.toml"))


def _names(requirements: list[str]) -> list[str]:
    return [re.split(r"[\s<>=!~\[;]", r.strip(), maxsplit=1)[0].lower() for r in requirements]


def test_fastapi_is_not_in_requirements_txt() -> None:
    assert "fastapi" not in _names(_code_lines(_read("requirements.txt")))


def test_fastapi_is_not_a_project_dependency() -> None:
    data = _pyproject()
    dependencies = data["project"]["dependencies"] + data["dependency-groups"]["dev"]
    assert "fastapi" not in _names([str(d) for d in dependencies])


def test_pypdf_is_a_dev_dependency() -> None:
    assert "pypdf" in _names([str(d) for d in _pyproject()["dependency-groups"]["dev"]])


def test_caddyfile_comments_do_not_describe_the_retired_api() -> None:
    comments = [line.strip().lower() for line in _read("Caddyfile").splitlines() if "#" in line]
    assert comments, "le read_timeout garde un commentaire"
    assert not any("tâches d'agent" in c or "/run" in c for c in comments)


@pytest.mark.factory_green_ok(reason="la valeur du read_timeout ne change pas")
def test_caddyfile_read_timeout_value_is_unchanged() -> None:
    assert "read_timeout 15m" in _read("Caddyfile")


@pytest.mark.factory_green_ok(reason="les fixtures sont retirées dans le même commit")
def test_no_test_sets_agent_token_in_the_process_environment() -> None:
    needle = "setenv(" + '"AGENT_TOKEN"'
    root = Path(__file__).resolve().parent
    offenders = [p.name for p in sorted(root.glob("*.py")) if needle in p.read_text()]
    assert offenders == []


def _uv_constraints() -> list[str]:
    import tomllib

    data = tomllib.loads(_read("pyproject.toml"))
    return list(data["tool"]["uv"]["constraint-dependencies"])


def _normalize(requirement: str) -> str:
    return re.sub(r"\s+", "", requirement).lower()


def test_requirements_repeat_every_uv_constraint_of_pyproject() -> None:
    constraints = _uv_constraints()
    assert constraints, "pyproject.toml ne déclare aucune contrainte uv"
    lines = {_normalize(line) for line in _code_lines(_read("requirements.txt"))}
    missing = [c for c in constraints if _normalize(c) not in lines]
    assert not missing, f"requirements.txt n'a pas ces contraintes de pyproject.toml : {missing}"


# --- Comptes, ticket 01 : variables des comptes et des deux sources de facturation ---


@pytest.mark.parametrize("name", ["ADMIN_EMAIL", "FIREBASE_PROJECT_ID"])
def test_env_example_lists_the_account_variable_empty(name: str) -> None:
    lines = [line.strip() for line in _read(".env.example").splitlines()]
    assert f"{name}=" in lines


def test_env_example_comments_describe_both_billing_sources() -> None:
    comments = [line for line in _read(".env.example").splitlines() if line.lstrip().startswith("#")]
    assert not any("n'en remplis qu'un des deux" in line for line in comments)
    assert any("abonnement" in line.lower() and "clé api" in line.lower() for line in comments)


def _sent_names() -> list[str]:
    names_line = next(line for line in _workflow() if "ENV_NAMES=" in line)
    return names_line.split("ENV_NAMES=", 1)[1].strip().strip('"').split()


@pytest.mark.parametrize("name", ["ADMIN_EMAIL", "FIREBASE_PROJECT_ID"])
def test_deploy_workflow_sends_the_account_variable(name: str) -> None:
    assert name in _sent_names()


@pytest.mark.parametrize("name", ["ADMIN_EMAIL", "FIREBASE_PROJECT_ID"])
def test_deploy_workflow_reads_the_account_variable_from_a_github_variable(name: str) -> None:
    assert f"          {name}: ${{{{ vars.{name} }}}}" in _workflow()


def _dependency(requirements: list[str], name: str) -> str | None:
    for line in requirements:
        compact = re.sub(r"\s+", "", line)
        if re.match(rf"{re.escape(name)}([<>=!~\[]|$)", compact, flags=re.IGNORECASE):
            return compact
    return None


@pytest.mark.parametrize(
    ("name", "expected"),
    [("pyjwt", "pyjwt[crypto]>=2.10.1,<3"), ("httpx", "httpx>=0.28,<1")],
)
def test_pyproject_declares_the_identity_dependencies(name: str, expected: str) -> None:
    declared = [str(d) for d in _pyproject()["project"]["dependencies"]]
    assert _dependency(declared, name) == expected


@pytest.mark.parametrize(
    ("name", "expected"),
    [("pyjwt", "pyjwt[crypto]>=2.10.1,<3"), ("httpx", "httpx>=0.28,<1")],
)
def test_requirements_declare_the_identity_dependencies(name: str, expected: str) -> None:
    assert _requirement(name) == expected


def _version_tuple(version: str) -> tuple[int, ...]:
    return tuple(int(part) for part in version.split(".")[:3])


@pytest.mark.parametrize(
    ("name", "low", "high"),
    [("pyjwt", (2, 10), (3,)), ("httpx", (0, 28), (1,))],
)
def test_the_lock_keeps_the_identity_dependencies_inside_their_bounds(
    name: str, low: tuple[int, ...], high: tuple[int, ...]
) -> None:
    import tomllib

    lock = tomllib.loads(_read("uv.lock"))
    packages = {p["name"]: p for p in lock["package"]}
    project = packages["kanban-agent"]
    direct = [d["name"] for d in project["metadata"]["requires-dist"]]
    assert name in direct, f"{name} n'est pas une dépendance directe dans uv.lock"
    version = _version_tuple(packages[name]["version"])
    assert low <= version < high


# --- Topologie Compose du pare-feu de sortie (seam 4) ---


def _compose() -> dict[str, Any]:
    import yaml

    data = yaml.safe_load(_read("docker-compose.yml"))
    assert isinstance(data, dict)
    return data


def _service(name: str) -> dict[str, Any]:
    services = _compose().get("services", {})
    assert name in services, f"service {name} absent de docker-compose.yml"
    return dict(services[name])


def _networks_of(name: str) -> set[str]:
    networks = _service(name).get("networks")
    assert networks, f"service {name} sans réseau déclaré"
    return set(networks)


def test_proxy_image_is_pinned_by_digest() -> None:
    image = _service("proxy").get("image", "")
    assert re.fullmatch(r"python:3\.12-slim@sha256:[0-9a-f]{64}", image), image


def test_proxy_restarts_unless_stopped() -> None:
    assert _service("proxy").get("restart") == "unless-stopped"


def test_proxy_publishes_no_port() -> None:
    assert "ports" not in _service("proxy")
    assert "proxy" in _compose()["services"]


def test_proxy_runs_as_a_non_root_user() -> None:
    user = str(_service("proxy").get("user", "root"))
    uid = user.split(":")[0]
    assert uid.isdigit() and int(uid) != 0, f"utilisateur du proxy : {user}"


def test_proxy_filesystem_is_read_only() -> None:
    assert _service("proxy").get("read_only") is True


def test_proxy_drops_all_capabilities() -> None:
    assert _service("proxy").get("cap_drop") == ["ALL"]


def test_proxy_forbids_new_privileges() -> None:
    options = _service("proxy").get("security_opt", [])
    assert "no-new-privileges:true" in options


def test_proxy_mounts_only_its_script_read_only() -> None:
    volumes = _service("proxy").get("volumes", [])
    assert volumes == ["./app/egress/proxy.py:/opt/egress/proxy.py:ro"]


def test_proxy_runs_the_mounted_script_in_isolated_mode() -> None:
    assert _service("proxy").get("command") == ["python", "-I", "/opt/egress/proxy.py"]


def test_proxy_memory_is_bounded() -> None:
    assert _service("proxy").get("mem_limit") == "128m"


def test_proxy_has_a_healthcheck() -> None:
    check = _service("proxy").get("healthcheck", {})
    assert check.get("test"), "contrôle de santé du proxy absent"
    assert "3128" in str(check["test"])


def test_agent_is_attached_to_the_internal_network_only() -> None:
    assert _networks_of("agent") == {"interne"}


def test_caddy_and_proxy_are_attached_to_both_networks() -> None:
    assert _networks_of("caddy") == {"interne", "default"}
    assert _networks_of("proxy") == {"interne", "default"}


def test_internal_network_is_internal_with_an_isolated_gateway() -> None:
    networks = _compose().get("networks") or {}
    assert "interne" in networks, "réseau interne non déclaré"
    interne = networks["interne"]
    assert interne.get("internal") is True
    options = interne.get("driver_opts", {})
    assert options.get("com.docker.network.bridge.gateway_mode_ipv4") == "isolated"


def test_agent_depends_on_the_proxy() -> None:
    depends = _service("agent").get("depends_on")
    assert depends and "proxy" in depends


def test_agent_egress_proxy_url_targets_the_proxy_service_and_port() -> None:
    environment = _service("agent").get("environment", {})
    url = environment.get("EGRESS_PROXY_URL") if isinstance(environment, dict) else None
    assert url, "EGRESS_PROXY_URL absent du service agent"
    match = re.fullmatch(r"http://([A-Za-z0-9.-]+):([0-9]+)", url)
    assert match, url
    assert match.group(1) in _compose()["services"]
    assert match.group(1) == "proxy"
    assert match.group(2) == "3128"
    assert "3128" in str(_service("proxy").get("healthcheck", {}).get("test", ""))


def test_dockerfile_sets_the_egress_proxy_marker() -> None:
    text = _dockerfile_text()
    assert re.search(r"(?m)^ENV\s+(?:\S+\s+)*?EGRESS_PROXY_REQUIRED=1(?:\s|$)", text)


@pytest.mark.factory_green_ok(reason="caractérisation : le nom du projet existe déjà")
def test_compose_keeps_the_project_name_and_the_volume_names() -> None:
    compose = _compose()
    assert compose["name"] == "agent-hetzner"
    assert set(compose["volumes"]) == {
        "agent-work",
        "claude-state",
        "kanban-data",
        "caddy-data",
        "caddy-config",
    }


@pytest.mark.factory_green_ok(reason="caractérisation : cloud-init ne parle déjà pas du pare-feu")
def test_cloud_init_needs_no_firewall_step() -> None:
    text = _read("deploy/cloud-init.yml").lower()
    assert "proxy" not in text and "egress" not in text and "interne" not in text


# --- ticket 04 : les sondes lancées par server-deploy.sh ----------------------------------------

PROBE_JSON = {
    "sortie": {"ok": True, "detail": "ok"},
    "metadonnees": {"ok": True, "detail": "ok"},
    "dns": {"ok": True, "detail": "ok"},
}


def _run_server_deploy(
    tmp_path: Path, probes: dict[str, Any] | None, exec_code: int
) -> tuple[subprocess.CompletedProcess[str], Path]:
    """Lance le vrai server-deploy.sh avec de faux git, docker, curl et sleep."""
    home = tmp_path / "home"
    (home / "kanban-agent" / "scripts").mkdir(parents=True)
    (home / "bin").mkdir()
    (home / "kanban-agent" / ".env").write_text("DOMAIN=exemple.test\n")
    (home / "kanban-agent" / "scripts" / "deploy-hook.sh").write_text("#!/bin/sh\n")
    (home / "kanban-agent" / "scripts" / "egress_probe.py").write_text(_read("scripts/egress_probe.py"))
    fakes = tmp_path / "fakes"
    fakes.mkdir()
    log = tmp_path / "calls.log"
    stdin_copy = tmp_path / "exec.stdin"
    (tmp_path / "probes.json").write_text(json.dumps(probes) if probes is not None else "")
    scripts = {
        "git": 'echo "git $*" >> "$LOG"\n[ "$1" = rev-parse ] && echo abcdef1234567\nexit 0\n',
        "curl": 'echo "curl" >> "$LOG"\nexit 0\n',
        "sleep": "exit 0\n",
        "timeout": 'echo "timeout $*" >> "$LOG"\nshift\nexec "$@"\n',
        "docker": (
            'echo "docker $*" >> "$LOG"\n'
            'if [ "$2" = exec ]; then\n'
            '  cat > "$STDIN_COPY"\n'
            '  cat "$PROBES"\n'
            '  exit "$EXEC_CODE"\n'
            "fi\n"
            "exit 0\n"
        ),
    }
    for name, body in scripts.items():
        path = fakes / name
        path.write_text("#!/bin/sh\n" + body)
        path.chmod(0o755)
    env = {
        "PATH": f"{fakes}:/usr/bin:/bin",
        "HOME": str(home),
        "LOG": str(log),
        "STDIN_COPY": str(stdin_copy),
        "PROBES": str(tmp_path / "probes.json"),
        "EXEC_CODE": str(exec_code),
    }
    done = subprocess.run(
        ["bash", str(ROOT / "scripts/server-deploy.sh"), "abcdef1234567890"],
        env=env,
        capture_output=True,
        text=True,
        timeout=60,
    )
    return done, tmp_path


def test_server_deploy_runs_the_deploy_probes_in_the_agent_after_health(tmp_path: Path) -> None:
    done, base = _run_server_deploy(tmp_path, PROBE_JSON, 0)
    assert done.returncode == 0, done.stderr
    calls = (base / "calls.log").read_text().splitlines()
    exec_calls = [c for c in calls if c.startswith("docker compose exec")]
    assert len(exec_calls) == 1
    words = exec_calls[0].split()
    assert "-T" in words and "agent" in words and words[-1] == "deploy"
    assert words.index("-I") < words.index("-") < words.index("deploy")
    assert calls.index("curl") < calls.index(exec_calls[0])
    assert any(c.startswith("docker compose up") for c in calls[: calls.index(exec_calls[0])])


def test_server_deploy_feeds_the_probe_script_on_stdin(tmp_path: Path) -> None:
    _, base = _run_server_deploy(tmp_path, PROBE_JSON, 0)
    assert (base / "exec.stdin").is_file(), "aucune sonde lancée"
    assert (base / "exec.stdin").read_text() == _read("scripts/egress_probe.py")


@pytest.mark.factory_green_ok(reason="caractérisation : le succès enregistre déjà le commit")
def test_server_deploy_records_the_deployed_commit_only_after_the_probes(tmp_path: Path) -> None:
    done, base = _run_server_deploy(tmp_path, PROBE_JSON, 0)
    assert done.returncode == 0
    assert (base / "home" / ".kanban-deployed").read_text().strip() == "abcdef1234567890"
    assert (base / "home" / "bin" / "kanban-deploy").is_file()


@pytest.mark.parametrize("probe", ["sortie", "metadonnees", "dns"])
def test_server_deploy_fails_and_names_the_failing_probe(tmp_path: Path, probe: str) -> None:
    report = {name: dict(value) for name, value in PROBE_JSON.items()}
    report[probe] = {"ok": False, "detail": "echec simule"}
    done, base = _run_server_deploy(tmp_path, report, 1)
    assert done.returncode != 0
    assert probe in done.stderr
    others = [name for name in PROBE_JSON if name != probe]
    assert not any(name in done.stderr for name in others)
    assert not (base / "home" / ".kanban-deployed").exists()
    assert not (base / "home" / "bin" / "kanban-deploy").exists()


def test_server_deploy_fails_with_a_message_when_the_probes_cannot_run(tmp_path: Path) -> None:
    done, base = _run_server_deploy(tmp_path, None, 1)
    assert done.returncode != 0
    assert "sonde" in done.stderr.lower()
    assert not (base / "home" / ".kanban-deployed").exists()


def test_server_deploy_trusts_the_probe_exit_code_even_if_the_json_looks_fine(
    tmp_path: Path,
) -> None:
    done, base = _run_server_deploy(tmp_path, PROBE_JSON, 1)
    assert done.returncode != 0
    assert not (base / "home" / ".kanban-deployed").exists()


# --- ticket 07 : démarrage sain, limites du proxy, sondes bornées --------------------------------------


def test_agent_waits_for_a_healthy_proxy() -> None:
    depends = _service("agent").get("depends_on")
    assert isinstance(depends, dict), "depends_on doit nommer la condition du proxy"
    assert depends.get("proxy") == {"condition": "service_healthy"}


def test_proxy_has_a_process_limit_and_a_cpu_limit() -> None:
    proxy = _service("proxy")
    assert proxy.get("pids_limit") == 64
    assert str(proxy.get("cpus")) == "0.5"


def test_internal_network_isolates_the_ipv6_gateway_too() -> None:
    options = (_compose().get("networks") or {}).get("interne", {}).get("driver_opts", {})
    assert options.get("com.docker.network.bridge.gateway_mode_ipv6") == "isolated"


def test_server_deploy_bounds_the_probes_to_60_seconds(tmp_path: Path) -> None:
    done, base = _run_server_deploy(tmp_path, PROBE_JSON, 0)
    assert done.returncode == 0, done.stderr
    calls = (base / "calls.log").read_text().splitlines()
    assert any(c.startswith("timeout 60 docker compose exec") for c in calls), calls
