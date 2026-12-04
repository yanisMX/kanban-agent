"""Seam 4 : les sondes du déploiement (scripts/egress_probe.py) contre de faux serveurs locaux."""

import json
import socket
import ssl
import subprocess
import sys
import threading
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path

import pytest

from scripts import egress_probe
from scripts.egress_probe import (
    build_probes,
    main,
    probe_dns,
    probe_metadonnees,
    probe_sortie,
)

SCRIPT = Path(egress_probe.__file__).resolve()
OK = {"ok": True, "detail": "ok"}
KO = {"ok": False, "detail": "ko"}


def _serve(listener: socket.socket, status: int, inner: int, seen: list[str]) -> None:
    listener.settimeout(10)
    while True:
        try:
            conn, _ = listener.accept()
        except OSError:
            return
        with conn:
            conn.settimeout(2)
            try:
                head = b""
                while b"\r\n\r\n" not in head:
                    chunk = conn.recv(4096)
                    if not chunk:
                        break
                    head += chunk
                seen.append(head.split(b"\r\n")[0].decode())
                conn.sendall(f"HTTP/1.1 {status} X\r\n\r\n".encode())
                if status == 200:
                    conn.recv(4096)
                    conn.sendall(f"HTTP/1.1 {inner} X\r\nContent-Length: 2\r\n\r\n{{}}".encode())
            except OSError:
                pass


@contextmanager
def fake_proxy(status: int, inner: int = 200) -> Iterator[tuple[tuple[str, int], list[str]]]:
    """Faux proxy : répond `status` au CONNECT, puis `inner` à la requête du tunnel."""
    listener = socket.socket()
    listener.bind(("127.0.0.1", 0))
    listener.listen(5)
    seen: list[str] = []
    threading.Thread(target=_serve, args=(listener, status, inner, seen), daemon=True).start()
    try:
        yield ("127.0.0.1", listener.getsockname()[1]), seen
    finally:
        listener.close()


def closed_port() -> tuple[str, int]:
    sock = socket.socket()
    sock.bind(("127.0.0.1", 0))
    port = sock.getsockname()[1]
    sock.close()
    return ("127.0.0.1", port)


@contextmanager
def open_port() -> Iterator[tuple[str, int]]:
    sock = socket.socket()
    sock.bind(("127.0.0.1", 0))
    sock.listen(5)
    try:
        yield ("127.0.0.1", sock.getsockname()[1])
    finally:
        sock.close()


def _is_result(result: dict[str, object]) -> bool:
    return isinstance(result.get("ok"), bool) and isinstance(result.get("detail"), str)


# --- sortie -----------------------------------------------------------------------------------


def test_sortie_passes_when_the_proxy_tunnels_to_the_google_keys() -> None:
    with fake_proxy(200, 200) as (proxy, seen):
        result = probe_sortie(proxy, tls=False)
    assert result["ok"] is True and _is_result(result)
    assert seen == ["CONNECT www.googleapis.com:443 HTTP/1.1"]


def test_sortie_fails_when_the_proxy_refuses_the_connect() -> None:
    with fake_proxy(403) as (proxy, _):
        result = probe_sortie(proxy, tls=False)
    assert result["ok"] is False and _is_result(result)


def test_sortie_fails_when_the_google_answer_is_not_200() -> None:
    with fake_proxy(200, 500) as (proxy, _):
        result = probe_sortie(proxy, tls=False)
    assert result["ok"] is False


def test_sortie_fails_when_the_proxy_is_down() -> None:
    result = probe_sortie(closed_port(), tls=False, timeout=1.0)
    assert result["ok"] is False and _is_result(result)


# --- métadonnées (critère 20) -----------------------------------------------------------------


def test_metadata_passes_when_direct_fails_and_the_proxy_refuses_with_403() -> None:
    with fake_proxy(403) as (proxy, seen):
        result = probe_metadonnees(proxy, direct=closed_port())
    assert result["ok"] is True and _is_result(result)
    assert seen == ["CONNECT 169.254.169.254:443 HTTP/1.1"]


def test_metadata_fails_when_the_container_reaches_it_directly() -> None:
    with fake_proxy(403) as (proxy, _), open_port() as direct:
        result = probe_metadonnees(proxy, direct=direct)
    assert result["ok"] is False and _is_result(result)


def test_metadata_fails_when_the_proxy_accepts_the_connect() -> None:
    with fake_proxy(200) as (proxy, _):
        result = probe_metadonnees(proxy, direct=closed_port())
    assert result["ok"] is False


def test_metadata_fails_when_the_proxy_answers_other_than_403() -> None:
    with fake_proxy(502) as (proxy, _):
        result = probe_metadonnees(proxy, direct=closed_port())
    assert result["ok"] is False


def test_metadata_fails_when_the_proxy_cannot_be_asked() -> None:
    result = probe_metadonnees(closed_port(), direct=closed_port(), timeout=1.0)
    assert result["ok"] is False


# --- dns --------------------------------------------------------------------------------------


def test_dns_passes_when_the_external_name_does_not_resolve() -> None:
    asked: list[str] = []

    def resolve(name: str, *_: object) -> object:
        asked.append(name)
        raise socket.gaierror("pas de nom")

    result = probe_dns(resolve=resolve)
    assert result["ok"] is True and _is_result(result)
    assert asked == ["example.com"]


def test_dns_fails_when_the_external_name_resolves() -> None:
    result = probe_dns(resolve=lambda *_: [("addr",)])
    assert result["ok"] is False and _is_result(result)


# --- script : code de sortie, JSON ------------------------------------------------------------

ENV = {"EGRESS_PROXY_URL": "http://proxy:3128"}


def _run_main(
    capsys: pytest.CaptureFixture[str],
    probes: dict,  # type: ignore[type-arg]
    argv: tuple[str, ...] = ("deploy",),
    env: dict[str, str] | None = None,
) -> tuple[int, dict[str, dict[str, object]]]:
    code = main(argv, ENV if env is None else env, probes=probes)
    out = capsys.readouterr().out
    return code, json.loads(out) if out.strip() else {}


def test_main_exits_zero_only_when_every_probe_passes(capsys: pytest.CaptureFixture[str]) -> None:
    code, report = _run_main(capsys, {"a": lambda: OK, "b": lambda: OK})
    assert code == 0
    assert report == {"a": OK, "b": OK}


@pytest.mark.parametrize("failing", ["a", "b", "c"])
def test_main_exits_non_zero_when_any_single_probe_fails(
    capsys: pytest.CaptureFixture[str], failing: str
) -> None:
    probes = {name: (lambda: KO) if name == failing else (lambda: OK) for name in "abc"}
    code, report = _run_main(capsys, probes)
    assert code != 0
    assert report[failing]["ok"] is False
    assert [name for name in "abc" if report[name]["ok"]] == [n for n in "abc" if n != failing]


def test_main_counts_a_crashing_probe_as_a_failure_and_runs_the_others(
    capsys: pytest.CaptureFixture[str],
) -> None:
    def crash() -> dict[str, object]:
        raise RuntimeError("boum")

    code, report = _run_main(capsys, {"a": crash, "b": lambda: OK})
    assert code != 0
    assert report["a"]["ok"] is False and isinstance(report["a"]["detail"], str)
    assert report["b"] == OK


def test_main_refuses_a_missing_proxy_url(capsys: pytest.CaptureFixture[str]) -> None:
    code, report = _run_main(capsys, {"a": lambda: OK}, env={})
    assert code == 2
    assert report == {}


def test_main_refuses_an_unknown_mode(capsys: pytest.CaptureFixture[str]) -> None:
    code, _ = _run_main(capsys, None, argv=("nimporte",))  # type: ignore[arg-type]
    assert code == 2


def test_deploy_mode_has_exactly_the_three_probes() -> None:
    assert set(build_probes("deploy", ("127.0.0.1", 1))) == {"sortie", "metadonnees", "dns"}


def test_deploy_probes_go_through_the_given_proxy() -> None:
    with fake_proxy(403) as (proxy, seen):
        probes = build_probes("deploy", proxy)
        probes["sortie"]()
        probes["metadonnees"]()
    assert "CONNECT www.googleapis.com:443 HTTP/1.1" in seen
    assert "CONNECT 169.254.169.254:443 HTTP/1.1" in seen


def test_script_runs_from_stdin_and_fails_loudly_when_the_proxy_is_down() -> None:
    """Comme le déploiement : python -I - deploy < script, proxy injoignable."""
    env = {"EGRESS_PROXY_URL": f"http://127.0.0.1:{closed_port()[1]}"}
    done = subprocess.run(
        [sys.executable, "-I", "-", "deploy"],
        input=SCRIPT.read_text(),
        env=env,
        capture_output=True,
        text=True,
        timeout=60,
    )
    assert done.returncode != 0
    report = json.loads(done.stdout)
    assert set(report) == {"sortie", "metadonnees", "dns"}
    assert report["sortie"]["ok"] is False


# --- Ticket 07 : socket TLS fermée, métadonnées aussi en 443 direct -----------------------------------


class FakeTls:
    def __init__(self) -> None:
        self.closed = False

    def sendall(self, data: bytes) -> None:
        pass

    def recv(self, size: int) -> bytes:
        return b"HTTP/1.1 200 OK\r\n\r\n"

    def close(self) -> None:
        self.closed = True

    def __enter__(self) -> "FakeTls":
        return self

    def __exit__(self, *_: object) -> None:
        self.close()


def test_sortie_closes_its_tls_socket(monkeypatch: pytest.MonkeyPatch) -> None:
    wrapped = FakeTls()

    class Context:
        def wrap_socket(self, sock: socket.socket, server_hostname: str) -> FakeTls:
            return wrapped

    monkeypatch.setattr(ssl, "create_default_context", lambda *a, **k: Context())
    with fake_proxy(200, 200) as (proxy, _):
        result = probe_sortie(proxy)
    assert result["ok"] is True
    assert wrapped.closed is True


def _direct_attempts(
    monkeypatch: pytest.MonkeyPatch, proxy: tuple[str, int], reachable: set[int]
) -> list[int]:
    """Réseau direct simulé : seul le proxy est joint ; les ports de `reachable` répondent."""
    attempts: list[int] = []
    real = socket.create_connection

    def create_connection(address: tuple[str, int], *args: object, **kwargs: object) -> socket.socket:
        if tuple(address) == proxy:
            return real(address, *args, **kwargs)  # type: ignore[arg-type]
        attempts.append(address[1])
        if address[1] in reachable:
            return socket.socket()
        raise OSError("pas de route")

    monkeypatch.setattr(socket, "create_connection", create_connection)
    return attempts


def test_metadata_tries_ports_80_and_443_directly(monkeypatch: pytest.MonkeyPatch) -> None:
    with fake_proxy(403) as (proxy, _):
        attempts = _direct_attempts(monkeypatch, proxy, set())
        result = probe_metadonnees(proxy)
    assert result["ok"] is True
    assert sorted(attempts) == [80, 443]


def test_metadata_fails_when_port_443_is_reached_directly(monkeypatch: pytest.MonkeyPatch) -> None:
    with fake_proxy(403) as (proxy, _):
        _direct_attempts(monkeypatch, proxy, {443})
        result = probe_metadonnees(proxy)
    assert result["ok"] is False
    assert _is_result(result)
