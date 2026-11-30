"""Outillage du front (ticket 00, seam 7) : Makefile, ESLint, versions, Dockerfile, gitleaks, CI."""

import json
import re
import subprocess
import tomllib
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
WEB = ROOT / "web"


def _read(relative: str) -> str:
    path = ROOT / relative
    assert path.is_file(), f"{relative} est absent"
    return path.read_text()


def _dry_run(target: str) -> str:
    result = subprocess.run(
        ["make", "-n", target], cwd=ROOT, capture_output=True, text=True, check=False
    )
    assert result.returncode == 0, result.stderr
    return result.stdout


# --- Makefile -------------------------------------------------------------------------------------

CHECK_ORDER = [
    r"ruff format",
    r"ruff check",
    r"mypy",
    r"lint-imports",
    r"npm\b.*\brun typecheck",
    r"npm\b.*\brun lint",
    r"gitleaks",
    r"pytest",
    r"npm\b.*\brun test",
    r"npm\b.*\brun build",
    r"web_budget\.py",
]


def test_check_runs_python_gates_then_front_gates_then_tests_build_and_budget() -> None:
    output = _dry_run("check")
    positions = []
    for pattern in CHECK_ORDER:
        match = re.search(pattern, output)
        assert match, f"{pattern!r} absent de `make -n check` :\n{output}"
        positions.append(match.start())
    assert positions == sorted(positions), output


def test_check_runs_the_budget_with_the_200000_byte_limit() -> None:
    line = next((x for x in _dry_run("check").splitlines() if "web_budget.py" in x), "")
    assert "web/dist" in line and "200000" in line, line


def test_makefile_declares_the_front_targets_and_ignores_no_error() -> None:
    makefile = _read("Makefile")
    assert re.search(r"(?m)^check:\s*lint test build\s*$", makefile)
    for target in ("web-deps", "lint", "test", "build"):
        assert re.search(rf"(?m)^{target}:", makefile), f"cible {target} absente"
    for line in makefile.splitlines():
        if line.startswith("\t"):
            recipe = line.strip()
            assert not recipe.startswith("-"), f"erreur ignorée : {line}"
            assert "|| true" not in recipe and "|| :" not in recipe, line


def test_web_deps_installs_with_npm_ci() -> None:
    assert re.search(r"(?m)^web-deps:.*node_modules/\.package-lock\.json", _read("Makefile"))
    assert re.search(r"npm\b.*\bci\b", _read("Makefile"))


def test_mypy_covers_the_scripts_folder() -> None:
    config = tomllib.loads(_read("pyproject.toml"))
    assert "scripts" in config["tool"]["mypy"]["files"]


# --- ESLint ---------------------------------------------------------------------------------------

FORBIDDEN = [
    pytest.param(
        "export const A = () => <div dangerouslySetInnerHTML={{ __html: 'x' }} />;\n",
        "src/x.tsx",
        "dangerouslySetInnerHTML",
        id="dangerouslySetInnerHTML",
    ),
    pytest.param(
        "export function f(e: HTMLElement) { e.innerHTML = 'x'; }\n",
        "src/x.ts",
        "innerHTML",
        id="innerHTML",
    ),
    pytest.param(
        "export function f(e: HTMLElement) { e.outerHTML = 'x'; }\n",
        "src/x.ts",
        "outerHTML",
        id="outerHTML",
    ),
    pytest.param(
        "export function f(e: HTMLElement) { e.insertAdjacentHTML('beforeend', 'x'); }\n",
        "src/x.ts",
        "insertAdjacentHTML",
        id="insertAdjacentHTML",
    ),
    pytest.param(
        "export function f() { document.write('x'); }\n",
        "src/x.ts",
        "document.write",
        id="document.write",
    ),
    pytest.param("export function f(s: string) { return eval(s); }\n", "src/x.ts", "no-eval", id="eval"),
    pytest.param(
        "export const f = new Function('return 1');\n", "src/x.ts", "no-new-func", id="new Function"
    ),
    pytest.param(
        "export function f() { setTimeout('x()', 1); }\n",
        "src/x.ts",
        "no-implied-eval",
        id="no-implied-eval",
    ),
    pytest.param(
        "export function f() { return localStorage.getItem('a'); }\n",
        "src/x.ts",
        "localStorage",
        id="localStorage",
    ),
    pytest.param(
        "export function f() { return indexedDB.open('a'); }\n", "src/x.ts", "indexedDB", id="indexedDB"
    ),
    pytest.param(
        "export function f() { return document.cookie; }\n", "src/x.ts", "cookie", id="document.cookie"
    ),
    pytest.param(
        "export function f() { return sessionStorage.getItem('a'); }\n",
        "src/x.ts",
        "sessionStorage",
        id="sessionStorage hors pendingEmail",
    ),
    pytest.param(
        "import { initializeApp } from 'firebase/app';\nexport const a = initializeApp;\n",
        "src/x.ts",
        "firebase",
        id="import statique de firebase",
    ),
]


def _eslint(source: str, filename: str) -> tuple[int, str]:
    """Lint `source` comme s'il était le fichier `filename` du dossier web (par l'entrée standard)."""
    assert (WEB / "eslint.config.js").is_file(), "web/eslint.config.js est absent"
    assert (WEB / "node_modules" / ".package-lock.json").is_file(), (
        "web/node_modules absent : make web-deps"
    )
    result = subprocess.run(
        ["npx", "--no-install", "eslint", "--max-warnings=0", "--stdin", "--stdin-filename", filename],
        cwd=WEB,
        input=source,
        capture_output=True,
        text=True,
        check=False,
        timeout=120,
    )
    return result.returncode, result.stdout + result.stderr


@pytest.mark.parametrize(("source", "filename", "cited"), FORBIDDEN)
def test_eslint_rejects_each_forbidden_api_and_cites_it(source: str, filename: str, cited: str) -> None:
    code, output = _eslint(source, filename)
    assert code == 1, f"ESLint doit signaler une erreur de lint (code 1), reçu {code} :\n{output}"
    assert cited in output, output


def test_eslint_accepts_session_storage_in_pending_email_only() -> None:
    source = "export const read = () => sessionStorage.getItem('pending');\n"
    code, output = _eslint(source, "src/auth/pendingEmail.ts")
    assert code == 0, output


def test_eslint_accepts_a_dynamic_import_of_firebase() -> None:
    source = "export const load = () => import('firebase/auth');\n"
    code, output = _eslint(source, "src/identity/load.ts")
    assert code == 0, output


# --- Versions et Node -----------------------------------------------------------------------------

EXPECTED = {
    "react": "19.3.1",
    "react-dom": "19.3.1",
    "motion": "14.14.0",
    "firebase": "13.4.0",
    "typescript": "6.0.3",
    "vite": "8.4.0",
    "vitest": "5.1.2",
    "eslint": "10.16.0",
}


def _package() -> dict[str, dict[str, str]]:
    package: dict[str, dict[str, str]] = json.loads(_read("web/package.json"))
    return package


def test_package_json_versions_are_exact() -> None:
    package = _package()
    versions = {**package["dependencies"], **package["devDependencies"]}
    assert versions, "aucune dépendance"
    inexact = {name: v for name, v in versions.items() if not re.fullmatch(r"\d+\.\d+\.\d+", v)}
    assert not inexact, f"versions non exactes : {inexact}"


def test_package_json_pins_the_versions_of_the_architecture() -> None:
    package = _package()
    versions = {**package["dependencies"], **package["devDependencies"]}
    for name, expected in EXPECTED.items():
        assert versions.get(name) == expected, name


def test_package_json_declares_the_scripts_the_makefile_runs() -> None:
    scripts = _package()["scripts"]
    for name in ("typecheck", "lint", "test", "build"):
        assert name in scripts, name
    assert "--max-warnings=0" in scripts["lint"]


def test_the_lock_file_is_present() -> None:
    assert (WEB / "package-lock.json").is_file()


def _dockerfile_node_tag() -> str:
    match = re.search(r"(?m)^FROM node:(\d+\.\d+\.\d+)-slim@sha256:[0-9a-f]{64}\b", _read("Dockerfile"))
    assert match, "le Dockerfile doit épingler node:<version>-slim@sha256:<empreinte>"
    return match.group(1)


def test_nvmrc_equals_the_node_tag_of_the_dockerfile() -> None:
    assert _read("web/.nvmrc").strip() == _dockerfile_node_tag()


def test_ci_reads_the_node_version_from_nvmrc() -> None:
    workflow = _read(".github/workflows/ci.yml")
    assert "actions/setup-node" in workflow
    assert "node-version-file: web/.nvmrc" in workflow


# --- Dockerfile -----------------------------------------------------------------------------------


def _stages() -> list[str]:
    return re.split(r"(?m)^(?=FROM )", _read("Dockerfile"))[1:]


def test_dockerfile_builds_the_front_in_a_node_stage_with_npm_ci() -> None:
    stages = _stages()
    assert len(stages) >= 2
    assert re.search(r"(?mi)^FROM node:\S+ AS web\b", stages[0])
    assert "npm ci" in stages[0]
    assert "npm run build" in stages[0]


def test_dockerfile_copies_only_dist_and_sets_web_dist() -> None:
    last = _stages()[-1]
    assert re.search(r"(?m)^COPY --from=web --chown=app:app /web/dist\S* /app/web-dist", last)
    assert re.search(r"(?m)^\s*ENV .*\bWEB_DIST=/app/web-dist\b|^ENV WEB_DIST=/app/web-dist\b", last)


@pytest.mark.factory_green_ok(
    reason="le Dockerfile actuel n'a pas de Node ; garde-fou contre une régression"
)
def test_last_dockerfile_stage_has_no_node_npm_or_node_modules() -> None:
    last = _stages()[-1]
    assert not re.search(r"(?i)\bnode\b|\bnpm\b|node_modules", last), last


@pytest.mark.parametrize("path", [".dockerignore", ".gitignore"])
def test_node_modules_and_dist_are_ignored(path: str) -> None:
    lines = [line.strip() for line in _read(path).splitlines()]
    assert "web/node_modules/" in lines
    assert "web/dist/" in lines


# --- gitleaks -------------------------------------------------------------------------------------


def _fake_secret() -> str:
    # Assemblé à l'exécution pour que ce fichier ne contienne pas de secret.
    return "ghp_" + "aB3dE6gH9jK2mN5pQ8sT1vW4yZ7bC0eF3hJ6"


def _gitleaks(directory: Path) -> int:
    config = ROOT / ".gitleaks.toml"
    assert config.is_file(), ".gitleaks.toml est absent"
    result = subprocess.run(
        ["gitleaks", "dir", str(directory), "--no-banner", "--config", str(config)],
        capture_output=True,
        text=True,
        check=False,
    )
    return result.returncode


@pytest.mark.factory_green_ok(
    reason="gitleaks détecte déjà un faux secret partout ; garde-fou contre une exclusion trop large"
)
def test_gitleaks_detects_a_fake_secret_under_web_src(tmp_path: Path) -> None:
    target = tmp_path / "web" / "src"
    target.mkdir(parents=True)
    (target / "settings.ts").write_text(f'export const token = "{_fake_secret()}";\n')
    assert _gitleaks(tmp_path) != 0


@pytest.mark.parametrize(
    "folder",
    [
        pytest.param(
            "web/node_modules/pkg",
            marks=pytest.mark.factory_green_ok(
                reason="la configuration par défaut de gitleaks ignore déjà node_modules ; garde-fou"
            ),
        ),
        "web/dist/assets",
    ],
)
def test_gitleaks_ignores_node_modules_and_dist(tmp_path: Path, folder: str) -> None:
    target = tmp_path / folder
    target.mkdir(parents=True)
    (target / "leak.js").write_text(f'module.exports = "{_fake_secret()}";\n')
    assert _gitleaks(tmp_path) == 0


def test_gitleaks_ignores_only_node_modules_and_dist_of_web() -> None:
    config = tomllib.loads(_read(".gitleaks.toml"))
    paths = config["allowlist"]["paths"]
    web_paths = [p for p in paths if "web" in p]
    assert len(web_paths) == 2, web_paths
    assert any("node_modules" in p for p in web_paths)
    assert any("dist" in p for p in web_paths)


# --- Variable FIREBASE_API_KEY --------------------------------------------------------------------


def test_env_example_lists_an_empty_firebase_api_key() -> None:
    lines = [line.strip() for line in _read(".env.example").splitlines()]
    assert "FIREBASE_API_KEY=" in lines


def test_deploy_workflow_sends_firebase_api_key_from_a_github_variable() -> None:
    workflow = _read(".github/workflows/deploy.yml")
    assert "FIREBASE_API_KEY: ${{ vars.FIREBASE_API_KEY }}" in workflow
    names_line = next(line for line in workflow.splitlines() if "ENV_NAMES=" in line)
    assert "FIREBASE_API_KEY" in names_line.split("ENV_NAMES=", 1)[1].split()
