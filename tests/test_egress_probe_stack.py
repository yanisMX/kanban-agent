"""Seam 1 : les modes `stack` et `arret` de scripts/egress_probe.py contre un faux proxy local."""

import json
import socket
import threading
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from typing import Any

import pytest

from scripts.egress_probe import build_probes, main

NON_GLOBAL = [
    "169.254.169.254:443",
    "10.0.0.1:443",
    "127.0.0.1:443",
    "172.17.0.1:443",
    "100.64.0.1:443",
    "[::1]:443",
    "[fd00::1]:443",
    "127.0.0.1.nip.io:443",
    "169.254.169.254.nip.io:443",
]
BAD_PORT = ["example.com:80", "example.com:22", "example.com:8443"]
REFUSED = [*NON_GLOBAL, *BAD_PORT]

Heads = list[str]


def _serve(listener: socket.socket, refuse: Callable[[str], bool], heads: Heads) -> None:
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
                text = head.decode(errors="replace")
                heads.append(text)
                target = text.split(" ")[1] if " " in text else ""
                conn.sendall(
                    b"HTTP/1.1 403 Forbidden\r\n\r\n" if refuse(target) else b"HTTP/1.1 200 OK\r\n\r\n"
                )
                conn.recv(4096)
            except OSError:
                pass


@contextmanager
def proxy_refusing(refuse: Callable[[str], bool]) -> Iterator[tuple[tuple[str, int], Heads]]:
    listener = socket.socket()
    listener.bind(("127.0.0.1", 0))
    listener.listen(32)
    heads: Heads = []
    threading.Thread(target=_serve, args=(listener, refuse, heads), daemon=True).start()
    try:
        yield ("127.0.0.1", listener.getsockname()[1]), heads
    finally:
        listener.close()


def _closed_port() -> tuple[str, int]:
    sock = socket.socket()
    sock.bind(("127.0.0.1", 0))
    port = sock.getsockname()[1]
    sock.close()
    return ("127.0.0.1", port)


class Network:
    """Remplace le réseau du conteneur : l'adresse du proxy passe, le reste échoue ou réussit."""

    def __init__(self, monkeypatch: pytest.MonkeyPatch, proxy: tuple[str, int]) -> None:
        self.direct: list[object] = []
        self.direct_works = False
        self.dns_works = False
        real = socket.create_connection

        def create_connection(
            address: tuple[str, int], *args: object, **kwargs: object
        ) -> socket.socket:
            if tuple(address) == proxy:
                return real(address, *args, **kwargs)  # type: ignore[arg-type]
            self.direct.append(address)
            if self.direct_works:
                return socket.socket()
            raise OSError("pas de route")

        real_getaddrinfo = socket.getaddrinfo

        def getaddrinfo(*args: object, **kwargs: object) -> Any:
            if args[:2] == proxy:  # l'adresse du faux proxy se résout, comme en vrai
                return real_getaddrinfo(*args, **kwargs)  # type: ignore[arg-type]
            if self.dns_works:
                return [("adresse",)]
            raise socket.gaierror("pas de nom")

        monkeypatch.setattr(socket, "create_connection", create_connection)
        monkeypatch.setattr(socket, "getaddrinfo", getaddrinfo)


def _run_all(mode: str, proxy: tuple[str, int]) -> dict[str, bool]:
    try:
        probes = build_probes(mode, proxy)
    except ValueError as error:
        raise AssertionError(f"le mode {mode} n'existe pas : {error}") from error
    results: dict[str, bool] = {}
    for name, probe in probes.items():
        try:
            results[name] = probe()["ok"] is True
        except Exception:
            results[name] = False
    return results


def _targets(heads: Heads) -> list[str]:
    return [head.split(" ")[1] for head in heads if head.startswith("CONNECT ")]


# --- mode stack : une destination unique par critère ------------------------------------------


@pytest.mark.parametrize("destination", REFUSED)
def test_stack_probes_connect_to_each_refused_destination_exactly_once(
    monkeypatch: pytest.MonkeyPatch, destination: str
) -> None:
    with proxy_refusing(lambda target: target in REFUSED) as (proxy, heads):
        Network(monkeypatch, proxy)
        _run_all("stack", proxy)
    assert _targets(heads).count(destination) == 1


def test_stack_probes_send_an_authorization_header_with_every_refused_connect(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    with proxy_refusing(lambda target: target in REFUSED) as (proxy, heads):
        Network(monkeypatch, proxy)
        _run_all("stack", proxy)
    refused = [head for head in heads if head.split(" ")[1] in REFUSED]
    assert len(refused) == len(REFUSED)
    assert all("authorization:" in head.lower() for head in refused)


def test_stack_probes_include_a_public_https_destination_that_is_not_refused(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    with proxy_refusing(lambda target: target in REFUSED) as (proxy, heads):
        Network(monkeypatch, proxy)
        _run_all("stack", proxy)
    others = [target for target in _targets(heads) if target not in REFUSED]
    assert others
    assert all(target.endswith(":443") for target in others)


def test_stack_probes_try_a_direct_connection_to_a_public_address_on_443(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    with proxy_refusing(lambda target: target in REFUSED) as (proxy, _):
        network = Network(monkeypatch, proxy)
        _run_all("stack", proxy)
    assert any(tuple(address)[1] == 443 for address in network.direct)  # type: ignore[arg-type]


def test_stack_probes_pass_when_every_rule_holds_except_the_tunnel_to_the_fake_public_site(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    with proxy_refusing(lambda target: target in REFUSED) as (proxy, _):
        Network(monkeypatch, proxy)
        results = _run_all("stack", proxy)
    failing = [name for name, ok in results.items() if not ok]
    assert len(results) >= 3
    assert len(failing) <= 1  # le faux proxy ne parle pas TLS : seule la sonde du site public échoue


def test_stack_probes_fail_when_the_proxy_accepts_the_refused_destinations(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    with proxy_refusing(lambda target: False) as (proxy, _):
        Network(monkeypatch, proxy)
        results = _run_all("stack", proxy)
    assert sum(1 for ok in results.values() if not ok) >= len(REFUSED)


@pytest.mark.parametrize("accepted", REFUSED)
def test_stack_probes_fail_when_the_proxy_stops_refusing_one_destination(
    monkeypatch: pytest.MonkeyPatch, accepted: str
) -> None:
    with proxy_refusing(lambda target: target in REFUSED) as (proxy, _):
        Network(monkeypatch, proxy)
        baseline = {name for name, ok in _run_all("stack", proxy).items() if not ok}
    with proxy_refusing(lambda target: target in REFUSED and target != accepted) as (proxy, _):
        Network(monkeypatch, proxy)
        failing = {name for name, ok in _run_all("stack", proxy).items() if not ok}
    assert failing - baseline


def test_stack_probes_fail_when_the_container_reaches_the_outside_directly(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    with proxy_refusing(lambda target: target in REFUSED) as (proxy, _):
        network = Network(monkeypatch, proxy)
        baseline = {name for name, ok in _run_all("stack", proxy).items() if not ok}
        network.direct_works = True
        failing = {name for name, ok in _run_all("stack", proxy).items() if not ok}
    assert failing - baseline


def test_stack_probes_fail_when_the_container_resolves_an_external_name(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    with proxy_refusing(lambda target: target in REFUSED) as (proxy, _):
        network = Network(monkeypatch, proxy)
        baseline = {name for name, ok in _run_all("stack", proxy).items() if not ok}
        network.dns_works = True
        failing = {name for name, ok in _run_all("stack", proxy).items() if not ok}
    assert failing - baseline


# --- mode arret : le proxy est arrêté (critère 10) --------------------------------------------


def test_arret_probes_pass_when_the_proxy_is_down_and_nothing_goes_out(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    proxy = _closed_port()
    Network(monkeypatch, proxy)
    results = _run_all("arret", proxy)
    assert len(results) >= 2
    assert all(results.values())


def test_arret_probes_fail_when_the_proxy_still_answers(monkeypatch: pytest.MonkeyPatch) -> None:
    with proxy_refusing(lambda target: False) as (proxy, _):
        Network(monkeypatch, proxy)
        results = _run_all("arret", proxy)
    assert not all(results.values())


def test_arret_probes_fail_when_the_container_reaches_the_outside_directly(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    proxy = _closed_port()
    network = Network(monkeypatch, proxy)
    network.direct_works = True
    results = _run_all("arret", proxy)
    assert not all(results.values())


def test_arret_probes_try_both_paths_to_a_public_destination(monkeypatch: pytest.MonkeyPatch) -> None:
    proxy = _closed_port()
    network = Network(monkeypatch, proxy)
    _run_all("arret", proxy)
    assert any(tuple(address)[1] == 443 for address in network.direct)  # type: ignore[arg-type]


# --- le script accepte les modes stack et arret -----------------------------------------------

ENV = {"EGRESS_PROXY_URL": "http://proxy:3128"}


@pytest.mark.parametrize("mode", ["stack", "arret"])
def test_main_accepts_the_mode_and_exits_zero_when_every_probe_passes(
    capsys: pytest.CaptureFixture[str], mode: str
) -> None:
    ok = {"ok": True, "detail": "ok"}
    code = main((mode,), ENV, probes={"a": lambda: ok})
    assert code == 0
    assert json.loads(capsys.readouterr().out) == {"a": ok}


@pytest.mark.parametrize("mode", ["stack", "arret"])
def test_main_exits_non_zero_in_each_mode_when_a_probe_fails(
    capsys: pytest.CaptureFixture[str], mode: str
) -> None:
    ko = {"ok": False, "detail": "ko"}
    code = main((mode,), ENV, probes={"a": lambda: ko})
    assert code == 1
    assert json.loads(capsys.readouterr().out)["a"]["ok"] is False


def test_the_proxy_address_goes_through_the_normal_name_resolution(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    asked: list[object] = []
    real = socket.getaddrinfo

    def spy(*args: object, **kwargs: object) -> Any:
        asked.append(args[:2])
        return real(*args, **kwargs)  # type: ignore[arg-type]

    monkeypatch.setattr(socket, "getaddrinfo", spy)
    with proxy_refusing(lambda target: True) as (proxy, _):
        probes = build_probes("stack", proxy)
        probes["refus 10.0.0.1:443"]()
    assert proxy in asked
