"""Pilote CI du pare-feu de sortie : sondes dans le conteneur agent, logs du proxy, arrêt du proxy."""

import json
import re
import subprocess
import sys
from collections.abc import Callable, Sequence
from pathlib import Path
from typing import Protocol

_PROBE_SCRIPT = Path(__file__).with_name("egress_probe.py")

# Critères 3, 4 et 5 : une destination unique par refus, avec la raison attendue.
_NON_GLOBAL = "adresse non globale"
_PORT = "port interdit"
_EXPECTED = {
    "169.254.169.254:443": _NON_GLOBAL,
    "10.0.0.1:443": _NON_GLOBAL,
    "127.0.0.1:443": _NON_GLOBAL,
    "172.17.0.1:443": _NON_GLOBAL,
    "100.64.0.1:443": _NON_GLOBAL,
    "[::1]:443": _NON_GLOBAL,
    "[fd00::1]:443": _NON_GLOBAL,
    "127.0.0.1.nip.io:443": _NON_GLOBAL,
    "169.254.169.254.nip.io:443": _NON_GLOBAL,
    "example.com:80": _PORT,
    "example.com:22": _PORT,
    "example.com:8443": _PORT,
}
_SECRET = re.compile(r"authorization|bearer|egress-probe-token", re.IGNORECASE)
_LINE = re.compile(r"\S+ refus (\S+) (.+)")


class Stack(Protocol):
    def probe(self, mode: str) -> dict[str, dict[str, object]]: ...

    def logs(self) -> str: ...

    def stop(self) -> None: ...

    def start(self) -> None: ...


def _run(args: Sequence[str], stdin: str | None) -> tuple[int, str]:
    done = subprocess.run(args, input=stdin, capture_output=True, text=True, timeout=300)
    return done.returncode, done.stdout


class ComposeStack:
    def __init__(
        self, run: Callable[[Sequence[str], str | None], tuple[int, str]] | None = None
    ) -> None:
        self._run = run or _run

    def _ok(self, args: Sequence[str], stdin: str | None = None) -> str:
        code, out = self._run(args, stdin)
        if code != 0:
            raise RuntimeError(f"{' '.join(args)} a échoué (code {code})")
        return out

    def probe(self, mode: str) -> dict[str, dict[str, object]]:
        args = ["docker", "compose", "exec", "-T", "agent", "python", "-I", "-", mode]
        _, out = self._run(args, _PROBE_SCRIPT.read_text())  # code 1 = sonde en échec, le JSON suffit
        try:
            report: dict[str, dict[str, object]] = json.loads(out)
        except ValueError as error:
            raise RuntimeError(f"sortie des sondes illisible : {out[:200]!r}") from error
        return report

    def logs(self) -> str:
        return self._ok(["docker", "compose", "logs", "--no-log-prefix", "proxy"])

    def stop(self) -> None:
        self._ok(["docker", "compose", "stop", "proxy"])

    def start(self) -> None:
        self._ok(["docker", "compose", "start", "proxy"])


def _probe_failures(stack: Stack, mode: str) -> list[str]:
    try:
        report = stack.probe(mode)
    except Exception as error:
        return [f"sondes {mode} : {error}"]
    if not report:
        return [f"sondes {mode} : aucun résultat"]
    return [
        f"sonde {mode}/{name} : {result.get('detail')}"
        for name, result in report.items()
        if result.get("ok") is not True
    ]


def _log_failures(text: str) -> list[str]:
    failures = (
        [] if not _SECRET.search(text) else ["logs du proxy : secret (Authorization ou jeton) présent"]
    )
    seen: dict[str, list[str]] = {}
    for line in text.splitlines():
        if not line.strip():
            continue
        match = _LINE.fullmatch(line.strip())
        if match is None:
            failures.append(f"logs du proxy : ligne inattendue : {line.strip()!r}")
            continue
        seen.setdefault(match.group(1), []).append(match.group(2))
    for destination in seen:
        if destination not in _EXPECTED:
            failures.append(f"logs du proxy : ligne inattendue pour {destination}")
    for destination, reason in _EXPECTED.items():
        got = seen.get(destination, [])
        if len(got) != 1:
            failures.append(f"logs du proxy : {len(got)} ligne(s) pour {destination}, une attendue")
        elif got[0] != reason:
            failures.append(f"logs du proxy : {destination} : raison {got[0]!r} au lieu de {reason!r}")
    return failures


def check_stack(stack: Stack) -> list[str]:
    failures = _probe_failures(stack, "stack")
    try:
        failures += _log_failures(stack.logs())
    except Exception as error:
        failures.append(f"logs du proxy : {error}")
    try:
        stack.stop()
    except Exception as error:
        return [*failures, f"arrêt du proxy : {error}"]
    try:
        failures += _probe_failures(stack, "arret")
    finally:
        try:
            stack.start()
        except Exception as error:
            failures.append(f"relance du proxy : {error}")
    return failures


def main(argv: Sequence[str], *, stack: Stack | None = None) -> int:
    if argv:
        print("usage : egress_stack_check.py (sans argument)", file=sys.stderr)
        return 2
    failures = check_stack(stack or ComposeStack())
    for message in failures:
        print(f"ECHEC {message}", file=sys.stderr)
    if not failures:
        print("pare-feu : tous les contrôles passent")
    return 1 if failures else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
