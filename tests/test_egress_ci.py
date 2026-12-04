"""Seam 4 : le job `pare-feu` de la CI (.github/workflows/ci.yml), lu comme du YAML."""

from pathlib import Path
from typing import Any

import yaml

ROOT = Path(__file__).resolve().parent.parent
WORKFLOW = ROOT / ".github" / "workflows" / "ci.yml"


def _job() -> dict[str, Any]:
    workflow = yaml.safe_load(WORKFLOW.read_text())
    jobs = workflow["jobs"]
    assert "pare-feu" in jobs, "le job pare-feu est absent de ci.yml"
    job: dict[str, Any] = jobs["pare-feu"]
    return job


def _steps() -> list[dict[str, Any]]:
    steps: list[dict[str, Any]] = _job()["steps"]
    return steps


def _index(needle: str) -> int:
    for number, step in enumerate(_steps()):
        if needle in str(step.get("run", "")):
            return number
    raise AssertionError(f"aucune étape ne lance « {needle} »")


def test_the_firewall_job_exists_and_checks_out_the_repository() -> None:
    assert any(str(step.get("uses", "")).startswith("actions/checkout@") for step in _steps())


def test_the_job_builds_the_images_and_starts_the_real_compose_stack() -> None:
    runs = "\n".join(str(step.get("run", "")) for step in _steps())
    assert "docker compose" in runs
    assert "build" in runs
    assert _index("docker compose up") < _index("egress_stack_check.py")


def test_the_job_runs_the_stack_check_script_after_the_stack_is_up() -> None:
    step = _steps()[_index("egress_stack_check.py")]
    assert "scripts/egress_stack_check.py" in step["run"]
    assert "continue-on-error" not in step


def test_a_failing_step_is_never_tolerated() -> None:
    job = _job()
    assert "continue-on-error" not in job
    assert not any("continue-on-error" in step for step in _steps())
    assert not any("|| true" in str(step.get("run", "")) for step in _steps())


def test_the_job_writes_a_test_env_file_before_starting_the_stack() -> None:
    assert _index(".env") < _index("docker compose up")


def test_the_job_uses_no_secret_of_the_repository() -> None:
    text = yaml.safe_dump(_job())
    assert "secrets." not in text
    assert "GITHUB_TOKEN" not in text


def test_the_workflow_grants_read_only_contents_permission_at_file_level() -> None:
    workflow = yaml.safe_load(WORKFLOW.read_text())
    assert workflow.get("permissions") == {"contents": "read"}


def test_every_checkout_drops_the_git_credentials() -> None:
    workflow = yaml.safe_load(WORKFLOW.read_text())
    checkouts = [
        step
        for job in workflow["jobs"].values()
        for step in job["steps"]
        if str(step.get("uses", "")).startswith("actions/checkout@")
    ]
    assert len(checkouts) >= 2
    assert [step.get("with", {}).get("persist-credentials") for step in checkouts] == [False] * len(
        checkouts
    )
