"""Seam 1 : le pilote CI (scripts/egress_stack_check.py) contre une fausse pile Compose."""

import json
from collections.abc import Sequence
from pathlib import Path

import pytest

from scripts import egress_probe
from scripts.egress_stack_check import ComposeStack, check_stack, main

OK = {"ok": True, "detail": "ok"}
KO = {"ok": False, "detail": "ko"}
NON_GLOBAL = "adresse non globale"
PORT = "port interdit"

# Critères 3, 4 et 5 de la spec : une destination unique par refus.
REFUSALS = {
    "169.254.169.254:443": NON_GLOBAL,
    "10.0.0.1:443": NON_GLOBAL,
    "127.0.0.1:443": NON_GLOBAL,
    "172.17.0.1:443": NON_GLOBAL,
    "100.64.0.1:443": NON_GLOBAL,
    "[::1]:443": NON_GLOBAL,
    "[fd00::1]:443": NON_GLOBAL,
    "127.0.0.1.nip.io:443": NON_GLOBAL,
    "169.254.169.254.nip.io:443": NON_GLOBAL,
    "example.com:80": PORT,
    "example.com:22": PORT,
    "example.com:8443": PORT,
}


def _line(destination: str, reason: str) -> str:
    return f"2026-12-04T10:00:00+00:00 refus {destination} {reason}"


def good_logs(skip: str | None = None, extra: Sequence[str] = ()) -> str:
    lines = [_line(dest, why) for dest, why in REFUSALS.items() if dest != skip]
    return "\n".join([*lines, *extra]) + "\n"


class FakeStack:
    def __init__(self) -> None:
        self.calls: list[str] = []
        self.reports: dict[str, dict[str, dict[str, object]]] = {
            "stack": {"direct": OK, "dns": OK, "refus": OK, "public": OK},
            "arret": {"proxy": OK, "direct": OK},
        }
        self.log_text = good_logs()
        self.boom: dict[str, Exception] = {}

    def _step(self, name: str) -> None:
        self.calls.append(name)
        if name in self.boom:
            raise self.boom[name]

    def probe(self, mode: str) -> dict[str, dict[str, object]]:
        self._step(f"probe:{mode}")
        return self.reports[mode]

    def logs(self) -> str:
        self._step("logs")
        return self.log_text

    def stop(self) -> None:
        self._step("stop")

    def start(self) -> None:
        self._step("start")


def _failures(stack: FakeStack) -> list[str]:
    return check_stack(stack)


# --- le cas sain ------------------------------------------------------------------------------


def test_a_healthy_stack_gives_no_failure_and_runs_the_steps_in_order() -> None:
    stack = FakeStack()
    assert _failures(stack) == []
    assert stack.calls == ["probe:stack", "logs", "stop", "probe:arret", "start"]


def test_main_exits_zero_on_a_healthy_stack() -> None:
    assert main([], stack=FakeStack()) == 0


# --- un écart rend le job rouge (critère 2 du ticket) -----------------------------------------


@pytest.mark.parametrize("mode", ["stack", "arret"])
def test_a_failing_probe_is_reported_with_its_name_and_detail(mode: str) -> None:
    stack = FakeStack()
    stack.reports[mode] = {**stack.reports[mode], "direct": {"ok": False, "detail": "joint 1.1.1.1:443"}}
    failures = _failures(stack)
    assert failures
    assert any("direct" in message and "joint 1.1.1.1:443" in message for message in failures)


@pytest.mark.parametrize("mode", ["stack", "arret"])
def test_an_empty_probe_report_is_a_failure(mode: str) -> None:
    stack = FakeStack()
    stack.reports[mode] = {}
    assert _failures(stack)


def test_main_exits_non_zero_and_says_why_when_a_probe_fails(capsys: pytest.CaptureFixture[str]) -> None:
    stack = FakeStack()
    stack.reports["stack"] = {"direct": {"ok": False, "detail": "joint 1.1.1.1:443"}}
    assert main([], stack=stack) != 0
    assert "joint 1.1.1.1:443" in capsys.readouterr().err


# --- les lignes de log : exactement une par refus (critères 7 et 8) ---------------------------


@pytest.mark.parametrize("destination", list(REFUSALS))
def test_a_missing_refusal_line_is_a_failure_that_names_the_destination(destination: str) -> None:
    stack = FakeStack()
    stack.log_text = good_logs(skip=destination)
    failures = _failures(stack)
    assert any(destination in message for message in failures)


@pytest.mark.parametrize("destination", list(REFUSALS))
def test_a_duplicated_refusal_line_is_a_failure_that_names_the_destination(destination: str) -> None:
    stack = FakeStack()
    stack.log_text = good_logs(extra=[_line(destination, REFUSALS[destination])])
    failures = _failures(stack)
    assert any(destination in message for message in failures)


def test_a_log_line_for_an_accepted_exit_is_a_failure() -> None:
    stack = FakeStack()
    stack.log_text = good_logs(extra=[_line("www.googleapis.com:443", NON_GLOBAL)])
    assert any("www.googleapis.com:443" in message for message in _failures(stack))


@pytest.mark.parametrize("destination", ["10.0.0.1:443", "example.com:22"])
def test_a_wrong_reason_is_a_failure(destination: str) -> None:
    stack = FakeStack()
    other = PORT if REFUSALS[destination] == NON_GLOBAL else NON_GLOBAL
    stack.log_text = good_logs(skip=destination, extra=[_line(destination, other)])
    assert any(destination in message for message in _failures(stack))


def test_blank_log_lines_are_ignored() -> None:
    stack = FakeStack()
    stack.log_text = "\n\n" + good_logs() + "\n   \n"
    assert _failures(stack) == []


# --- les logs ne contiennent aucun secret (critère 9) -----------------------------------------


@pytest.mark.parametrize(
    "leak",
    ["Authorization: Bearer abc123", "authorization: x", "Bearer abc123"],
)
def test_a_secret_in_the_logs_is_a_failure_that_says_secret(leak: str) -> None:
    stack = FakeStack()
    stack.log_text = good_logs(extra=[f"2026-12-04T10:00:00+00:00 {leak}"])
    assert any("secret" in message.lower() for message in _failures(stack))


# --- le proxy est toujours relancé (critère 10) -----------------------------------------------


def test_the_proxy_is_restarted_when_the_stopped_probe_crashes() -> None:
    stack = FakeStack()
    stack.boom["probe:arret"] = RuntimeError("docker est tombé")
    failures = _failures(stack)
    assert failures
    assert stack.calls[-1] == "start"


def test_the_proxy_is_restarted_when_the_stopped_probe_fails() -> None:
    stack = FakeStack()
    stack.reports["arret"] = {"proxy": KO}
    assert _failures(stack)
    assert stack.calls[-1] == "start"


def test_the_proxy_is_not_restarted_when_it_was_never_stopped() -> None:
    stack = FakeStack()
    stack.boom["probe:stack"] = RuntimeError("docker est tombé")
    stack.boom["logs"] = RuntimeError("pas de logs")
    assert _failures(stack)
    assert ("stop" in stack.calls) == ("start" in stack.calls)


def test_a_crash_of_the_stack_probe_is_a_failure_not_an_exception() -> None:
    stack = FakeStack()
    stack.boom["probe:stack"] = RuntimeError("docker est tombé")
    assert any("docker est tombé" in message for message in _failures(stack))


def test_main_exits_non_zero_when_the_restart_fails(capsys: pytest.CaptureFixture[str]) -> None:
    stack = FakeStack()
    stack.boom["start"] = RuntimeError("le proxy ne repart pas")
    assert main([], stack=stack) != 0
    assert "le proxy ne repart pas" in capsys.readouterr().err


def test_main_refuses_arguments() -> None:
    assert main(["x"], stack=FakeStack()) == 2


# --- la vraie pile : les commandes docker compose ---------------------------------------------


class FakeRun:
    def __init__(self, code: int = 0, out: str = "") -> None:
        self.code = code
        self.out = out
        self.seen: list[tuple[list[str], str | None]] = []

    def __call__(self, args: Sequence[str], stdin: str | None) -> tuple[int, str]:
        self.seen.append((list(args), stdin))
        return self.code, self.out


def test_compose_probe_pipes_the_probe_script_into_the_agent_container() -> None:
    report = {"direct": OK}
    run = FakeRun(code=1, out=json.dumps(report))
    assert ComposeStack(run).probe("stack") == report
    script = Path(egress_probe.__file__).read_text()
    assert run.seen == [
        (["docker", "compose", "exec", "-T", "agent", "python", "-I", "-", "stack"], script)
    ]


def test_compose_probe_passes_the_mode_to_the_script() -> None:
    run = FakeRun(out=json.dumps({"a": OK}))
    ComposeStack(run).probe("arret")
    assert run.seen[0][0][-1] == "arret"


def test_compose_logs_reads_the_proxy_service_without_prefix() -> None:
    run = FakeRun(out="une ligne\n")
    assert ComposeStack(run).logs() == "une ligne\n"
    assert run.seen == [(["docker", "compose", "logs", "--no-log-prefix", "proxy"], None)]


def test_compose_stop_and_start_target_the_proxy_service() -> None:
    run = FakeRun()
    stack = ComposeStack(run)
    stack.stop()
    stack.start()
    assert [args for args, _ in run.seen] == [
        ["docker", "compose", "stop", "proxy"],
        ["docker", "compose", "start", "proxy"],
    ]


def test_main_exits_non_zero_when_the_probe_output_is_not_json(
    capsys: pytest.CaptureFixture[str],
) -> None:
    code = main([], stack=ComposeStack(FakeRun(out="Traceback ...")))
    assert code != 0
    assert capsys.readouterr().err.strip()


@pytest.mark.parametrize("verb", ["stop", "start"])
def test_main_exits_non_zero_when_docker_compose_fails_to_stop_or_start(verb: str) -> None:
    class Run(FakeRun):
        def __call__(self, args: Sequence[str], stdin: str | None) -> tuple[int, str]:
            code, out = super().__call__(args, stdin)
            if verb in args:
                return 1, ""
            if "exec" in args:
                return 0, json.dumps({"ok": OK})
            if "logs" in args:
                return 0, good_logs()
            return code, out

    assert main([], stack=ComposeStack(Run())) != 0


def test_the_probe_token_in_the_logs_is_a_failure_that_says_secret() -> None:
    stack = FakeStack()
    stack.log_text = good_logs(extra=["2026-12-04T10:00:00+00:00 egress-probe-token"])
    assert any("secret" in message.lower() for message in _failures(stack))
