"""Seam 1 bis : start_proxy sur 127.0.0.1:0, dépendances injectées, vrai client TCP."""

import asyncio
import re
import shutil
import socket
import subprocess
import sys
import time
from collections.abc import Awaitable, Callable
from datetime import UTC, datetime
from pathlib import Path

import pytest

from app.egress.proxy import start_proxy

PUBLIC = "93.184.216.34"
NOW = datetime(2026, 12, 2, 12, 0, 0, tzinfo=UTC)
LINE = r"^2026-12-02T12:00:00(?:\+00:00|Z) refus (\S+) (.+)$"

BLOCKED_V4 = [
    "10.0.0.1",
    "172.16.0.1",
    "192.168.1.1",
    "127.0.0.1",
    "169.254.169.254",
    "100.64.0.1",
    "192.0.0.1",
    "224.0.0.1",
]
BLOCKED_V6 = [
    "::1",
    "::ffff:7f00:1",
    "::ffff:0:7f00:1",
    "::7f00:1",
    "64:ff9b::7f00:1",
    "2002:7f00:1::1",
    "2001:0:4136:e378:8000:63bf:3fff:fdd2",
    "fc00::1",
    "fe80::1",
    "fec0::1",
    "ff02::1",
]


class Rig:
    """Proxy sous test, avec un écho local comme destination atteignable."""

    def __init__(self, answers: list[list[str]]) -> None:
        self.answers = answers
        self.resolved: list[tuple[str, int]] = []
        self.connected: list[tuple[str, int]] = []
        self.lines: list[str] = []
        self.echo_port = 0
        self.port = 0

    async def _resolve(self, name: str, port: int) -> list[str]:
        self.resolved.append((name, port))
        index = min(len(self.resolved) - 1, len(self.answers) - 1)
        return self.answers[index]

    async def _connect(
        self, address: str, port: int
    ) -> tuple[asyncio.StreamReader, asyncio.StreamWriter]:
        self.connected.append((address, port))
        return await asyncio.open_connection("127.0.0.1", self.echo_port)

    async def open(self) -> tuple[asyncio.StreamReader, asyncio.StreamWriter]:
        return await asyncio.open_connection("127.0.0.1", self.port)


async def _echo(reader: asyncio.StreamReader, writer: asyncio.StreamWriter) -> None:
    try:
        while data := await reader.read(1024):
            writer.write(data)
            await writer.drain()
    except ConnectionError:
        pass
    finally:
        writer.close()


async def _head(reader: asyncio.StreamReader) -> bytes:
    return await asyncio.wait_for(reader.readuntil(b"\r\n\r\n"), 5)


Handler = Callable[[asyncio.StreamReader, asyncio.StreamWriter], Awaitable[None]]


def _run(
    answers: list[list[str]],
    scenario: Callable[[Rig], Awaitable[None]],
    upstream: Handler = _echo,
) -> Rig:
    rig = Rig(answers)

    async def main() -> None:
        echo = await asyncio.start_server(upstream, "127.0.0.1", 0)
        rig.echo_port = echo.sockets[0].getsockname()[1]
        proxy = await start_proxy(
            "127.0.0.1",
            0,
            resolve=rig._resolve,
            connect=rig._connect,
            log=rig.lines.append,
            clock=lambda: NOW,
        )
        rig.port = proxy.sockets[0].getsockname()[1]
        try:
            await scenario(rig)
        finally:
            proxy.close()
            echo.close()

    asyncio.run(main())
    return rig


def _connect_request(target: str, extra: bytes = b"") -> bytes:
    return f"CONNECT {target} HTTP/1.1\r\nHost: {target}\r\n".encode() + extra + b"\r\n"


def _status(rig_head: bytes) -> int:
    return int(rig_head.split(b" ", 2)[1])


def _refusal(address: str, target: str = "exemple.test:443") -> tuple[int, Rig]:
    result: list[int] = []

    async def scenario(rig: Rig) -> None:
        reader, writer = await rig.open()
        writer.write(_connect_request(target))
        await writer.drain()
        result.append(_status(await _head(reader)))
        writer.close()

    rig = _run([[address]], scenario)
    return result[0], rig


@pytest.mark.parametrize("address", BLOCKED_V4 + BLOCKED_V6)
def test_une_adresse_non_globale_est_refusee_en_403(address: str) -> None:
    status, rig = _refusal(address)
    assert status == 403
    assert rig.connected == []
    assert len(rig.lines) == 1
    match = re.match(LINE, rig.lines[0])
    assert match is not None
    assert match.groups() == ("exemple.test:443", "adresse non globale")


def test_un_nom_avec_une_adresse_refusee_est_refuse_en_entier() -> None:
    result: list[int] = []

    async def scenario(rig: Rig) -> None:
        reader, writer = await rig.open()
        writer.write(_connect_request("mixte.test:443"))
        await writer.drain()
        result.append(_status(await _head(reader)))
        writer.close()

    rig = _run([[PUBLIC, "10.0.0.1"]], scenario)
    assert result == [403]
    assert rig.connected == []


def test_un_resolveur_public_puis_prive_ne_mene_pas_a_l_adresse_privee() -> None:
    async def scenario(rig: Rig) -> None:
        reader, writer = await rig.open()
        writer.write(_connect_request("rebond.test:443"))
        await writer.drain()
        await _head(reader)
        writer.close()

    rig = _run([[PUBLIC], ["127.0.0.1"]], scenario)
    assert len(rig.resolved) == 1
    assert rig.connected == [(PUBLIC, 443)]


def test_un_port_autre_que_443_est_refuse_sans_resolution() -> None:
    result: list[int] = []

    async def scenario(rig: Rig) -> None:
        reader, writer = await rig.open()
        writer.write(_connect_request("exemple.test:8080"))
        await writer.drain()
        result.append(_status(await _head(reader)))
        writer.close()

    rig = _run([[PUBLIC]], scenario)
    assert result == [403]
    assert rig.resolved == []
    assert rig.connected == []
    assert len(rig.lines) == 1
    match = re.match(LINE, rig.lines[0])
    assert match is not None
    assert match.groups() == ("exemple.test:8080", "port interdit")


@pytest.mark.parametrize("address", [PUBLIC, "2606:2800:220:1:248:1893:25c8:1946"])
def test_une_destination_publique_ouvre_un_tunnel_dans_les_deux_sens(address: str) -> None:
    received: list[bytes] = []
    heads: list[bytes] = []

    async def scenario(rig: Rig) -> None:
        reader, writer = await rig.open()
        writer.write(_connect_request("public.test:443"))
        await writer.drain()
        heads.append(await _head(reader))
        writer.write(b"ping")
        await writer.drain()
        received.append(await asyncio.wait_for(reader.readexactly(4), 5))
        writer.close()

    rig = _run([[address]], scenario)
    assert heads[0].startswith(b"HTTP/1.1 200 Connection established")
    assert received == [b"ping"]
    assert rig.connected == [(address, 443)]
    assert rig.lines == []


def test_chaque_refus_produit_exactement_une_ligne_et_une_sortie_acceptee_aucune() -> None:
    async def scenario(rig: Rig) -> None:
        for target in ("public.test:443", "prive.test:443"):
            reader, writer = await rig.open()
            writer.write(_connect_request(target))
            await writer.drain()
            await _head(reader)
            writer.close()

    rig = _run([[PUBLIC], ["10.0.0.1"]], scenario)
    assert len(rig.lines) == 1
    assert " refus prive.test:443 adresse non globale" in rig.lines[0]


def test_ni_l_en_tete_authorization_ni_le_corps_ne_sont_journalises() -> None:
    async def scenario(rig: Rig) -> None:
        reader, writer = await rig.open()
        request = _connect_request("prive.test:443", b"Authorization: Bearer SECRETJETON\r\n")
        writer.write(request + b"CORPSSECRET")
        await writer.drain()
        await _head(reader)
        writer.close()

    rig = _run([["10.0.0.1"]], scenario)
    assert len(rig.lines) == 1
    assert "SECRETJETON" not in rig.lines[0]
    assert "CORPSSECRET" not in rig.lines[0]
    assert "Authorization" not in rig.lines[0]


def test_une_autre_methode_que_connect_est_refusee_en_405() -> None:
    result: list[int] = []

    async def scenario(rig: Rig) -> None:
        reader, writer = await rig.open()
        writer.write(b"GET http://exemple.test/ HTTP/1.1\r\nHost: exemple.test\r\n\r\n")
        await writer.drain()
        result.append(_status(await _head(reader)))
        writer.close()

    rig = _run([[PUBLIC]], scenario)
    assert result == [405]
    assert rig.resolved == []
    assert len(rig.lines) == 1
    match = re.match(LINE, rig.lines[0])
    assert match is not None
    assert match.groups() == ("-", "requête refusée")


@pytest.mark.parametrize("target", ["exa$mple.test:443", "exemple.test", "exemple.test:44x3"])
def test_une_autorite_invalide_est_refusee_en_400_destination_tiret(target: str) -> None:
    result: list[int] = []

    async def scenario(rig: Rig) -> None:
        reader, writer = await rig.open()
        writer.write(_connect_request(target))
        await writer.drain()
        result.append(_status(await _head(reader)))
        writer.close()

    rig = _run([[PUBLIC]], scenario)
    assert result == [400]
    assert rig.resolved == []
    assert len(rig.lines) == 1
    match = re.match(LINE, rig.lines[0])
    assert match is not None
    assert match.groups() == ("-", "requête invalide")


@pytest.mark.factory_green_ok(reason="la limite de 8 Kio existe déjà dans le proxy du ticket")
def test_des_en_tetes_trop_longs_sont_refuses() -> None:
    outcome: list[bytes] = []

    async def scenario(rig: Rig) -> None:
        reader, writer = await rig.open()
        started = time.monotonic()
        writer.write(b"CONNECT public.test:443 HTTP/1.1\r\nX-Gros: " + b"a" * 9000)
        await writer.drain()
        outcome.append(await asyncio.wait_for(reader.read(), 15))
        outcome.append(str(time.monotonic() - started).encode())
        writer.close()

    rig = _run([[PUBLIC]], scenario)
    assert _status(outcome[0]) == 400
    assert float(outcome[1]) < 2
    assert rig.resolved == []
    assert rig.connected == []


@pytest.mark.factory_green_ok(reason="la plage 192.0.0.0/24 est déjà exclue par le proxy du ticket")
def test_une_adresse_globale_de_192_0_0_0_24_est_refusee_en_403() -> None:
    status, rig = _refusal("192.0.0.9")
    assert status == 403
    assert rig.connected == []
    assert len(rig.lines) == 1


def test_des_en_tetes_trop_lents_sont_refuses() -> None:
    outcome: list[bytes] = []

    async def scenario(rig: Rig) -> None:
        reader, writer = await rig.open()
        writer.write(b"CONNECT public.test:443 HTTP/1.1\r\nHost: public.test\r\n")
        await writer.drain()
        outcome.append(await asyncio.wait_for(reader.read(), 15))
        writer.close()

    rig = _run([[PUBLIC]], scenario)
    assert not outcome[0].startswith(b"HTTP/1.1 200")
    assert rig.connected == []


def test_le_65e_tunnel_est_refuse_en_503() -> None:
    statuses: list[int] = []

    async def scenario(rig: Rig) -> None:
        held: list[asyncio.StreamWriter] = []
        for _ in range(64):
            reader, writer = await rig.open()
            writer.write(_connect_request("public.test:443"))
            await writer.drain()
            statuses.append(_status(await _head(reader)))
            held.append(writer)
        reader, writer = await rig.open()
        writer.write(_connect_request("public.test:443"))
        await writer.drain()
        statuses.append(_status(await _head(reader)))
        writer.close()
        for each in held:
            each.close()

    rig = _run([[PUBLIC]], scenario)
    assert statuses[:64] == [200] * 64
    assert statuses[64] == 503
    assert len(rig.connected) == 64
    assert len(rig.lines) == 1
    match = re.match(LINE, rig.lines[0])
    assert match is not None
    assert match.group(2) == "trop de connexions"


def test_le_fichier_copie_seul_demarre_par_python_i_et_repond(tmp_path: Path) -> None:
    source = Path(__file__).resolve().parent.parent / "app" / "egress" / "proxy.py"
    shutil.copy(source, tmp_path / "proxy.py")
    with socket.socket() as probe:
        probe.bind(("127.0.0.1", 0))
        free_port = probe.getsockname()[1]
    process = subprocess.Popen(
        [sys.executable, "-I", "proxy.py", str(free_port)],
        cwd=tmp_path,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
    )
    try:
        deadline = time.monotonic() + 10
        answer = b""
        while time.monotonic() < deadline and not answer:
            try:
                with socket.create_connection(("127.0.0.1", free_port), timeout=2) as sock:
                    sock.sendall(b"GET / HTTP/1.1\r\nHost: x\r\n\r\n")
                    answer = sock.recv(1024)
            except OSError:
                time.sleep(0.2)
        assert answer.startswith(b"HTTP/1.1 405")
    finally:
        process.terminate()
        process.wait(timeout=5)


def test_une_connexion_fermee_sans_aucun_octet_ne_laisse_aucune_ligne() -> None:
    async def scenario(rig: Rig) -> None:
        _reader, writer = await rig.open()
        writer.close()
        await writer.wait_closed()
        await asyncio.sleep(0.5)

    rig = _run([[PUBLIC]], scenario)
    assert rig.lines == []
    assert rig.resolved == []


@pytest.mark.factory_green_ok(reason="le correctif fullmatch de 01-security-1 est déjà dans le proxy")
@pytest.mark.parametrize("ending", ["\n", "\r"])
def test_une_cible_qui_finit_par_un_saut_de_ligne_est_refusee_en_400_sur_une_seule_ligne(
    ending: str,
) -> None:
    result: list[int] = []

    async def scenario(rig: Rig) -> None:
        reader, writer = await rig.open()
        writer.write(f"CONNECT a.test:80{ending} HTTP/1.1\r\nHost: a.test\r\n\r\n".encode())
        await writer.drain()
        result.append(_status(await _head(reader)))
        writer.close()

    rig = _run([[PUBLIC]], scenario)
    assert result == [400]
    assert rig.resolved == []
    assert len(rig.lines) == 1
    assert "\n" not in rig.lines[0]
    match = re.match(LINE, rig.lines[0])
    assert match is not None
    assert match.groups() == ("-", "requête invalide")


# --- Ticket 07 : délai d'inactivité, demi-fermeture, plafond d'attente, résolution lente ---------------


def _set_limit(monkeypatch: pytest.MonkeyPatch, name: str, value: float) -> None:
    # raising=False : une constante absente fait échouer le test sur une assertion.
    monkeypatch.setattr("app.egress.proxy." + name, value, raising=False)


async def _head_short(reader: asyncio.StreamReader) -> bytes:
    return await asyncio.wait_for(reader.readuntil(b"\r\n\r\n"), 2)


async def _open_tunnel(rig: Rig) -> tuple[asyncio.StreamReader, asyncio.StreamWriter]:
    reader, writer = await rig.open()
    writer.write(_connect_request("public.test:443"))
    await writer.drain()
    head = await _head_short(reader)
    assert head.startswith(b"HTTP/1.1 200"), head
    return reader, writer


def test_a_tunnel_with_traffic_in_one_direction_only_outlives_the_idle_delay(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    _set_limit(monkeypatch, "_IDLE_TIMEOUT", 0.6)
    received: list[bytes] = []

    async def server_talks(reader: asyncio.StreamReader, writer: asyncio.StreamWriter) -> None:
        try:
            for _ in range(8):
                writer.write(b"x")
                await writer.drain()
                await asyncio.sleep(0.25)
        except ConnectionError:
            pass
        finally:
            writer.close()

    async def scenario(rig: Rig) -> None:
        reader, writer = await _open_tunnel(rig)
        while chunk := await asyncio.wait_for(reader.read(10), 3):
            received.append(chunk)
        writer.close()

    _run([[PUBLIC]], scenario, upstream=server_talks)
    assert b"".join(received) == b"x" * 8


@pytest.mark.factory_green_ok(reason="un tunnel sans trafic est déjà coupé par le délai d'inactivité")
def test_a_tunnel_without_traffic_in_any_direction_is_closed(monkeypatch: pytest.MonkeyPatch) -> None:
    _set_limit(monkeypatch, "_IDLE_TIMEOUT", 0.5)
    outcome: list[bytes] = []

    async def silent(reader: asyncio.StreamReader, writer: asyncio.StreamWriter) -> None:
        await asyncio.sleep(10)
        writer.close()

    async def scenario(rig: Rig) -> None:
        reader, writer = await _open_tunnel(rig)
        try:
            outcome.append(await asyncio.wait_for(reader.read(10), 3))
        except TimeoutError:
            raise AssertionError("le tunnel inactif reste ouvert") from None
        writer.close()

    _run([[PUBLIC]], scenario, upstream=silent)
    assert outcome == [b""]


def test_a_client_half_close_lets_the_end_of_the_response_arrive() -> None:
    received: list[bytes] = []

    async def answers_after_eof(reader: asyncio.StreamReader, writer: asyncio.StreamWriter) -> None:
        try:
            await reader.read()
            await asyncio.sleep(0.3)
            writer.write(b"fin de la reponse")
            await writer.drain()
        except ConnectionError:
            pass
        finally:
            writer.close()

    async def scenario(rig: Rig) -> None:
        reader, writer = await _open_tunnel(rig)
        writer.write(b"requete")
        writer.write_eof()
        received.append(await asyncio.wait_for(reader.read(100), 3))
        writer.close()

    _run([[PUBLIC]], scenario, upstream=answers_after_eof)
    assert received == [b"fin de la reponse"]


def test_the_65th_connection_waiting_for_its_headers_is_closed_without_a_log_line() -> None:
    outcome: list[bytes] = []

    async def scenario(rig: Rig) -> None:
        waiting = [await rig.open() for _ in range(64)]
        await asyncio.sleep(0.5)
        reader, writer = await rig.open()
        writer.write(_connect_request("public.test:443"))
        await writer.drain()
        try:
            outcome.append(await asyncio.wait_for(reader.read(100), 2))
        except TimeoutError:
            outcome.append(b"aucune fermeture")
        writer.close()
        for _held_reader, held in waiting:
            held.close()

    rig = _run([[PUBLIC]], scenario)
    assert outcome == [b""], "la 65e connexion en attente n'est pas fermée"
    assert rig.lines == []
    assert rig.connected == []


@pytest.mark.factory_green_ok(reason="contrôle : 64 connexions en attente restent acceptées")
def test_the_64th_connection_waiting_for_its_headers_is_still_served() -> None:
    statuses: list[int] = []

    async def scenario(rig: Rig) -> None:
        waiting = [await rig.open() for _ in range(63)]
        await asyncio.sleep(0.5)
        reader, writer = await rig.open()
        writer.write(_connect_request("public.test:443"))
        await writer.drain()
        statuses.append(_status(await _head_short(reader)))
        writer.close()
        for _held_reader, held in waiting:
            held.close()

    _run([[PUBLIC]], scenario)
    assert statuses == [200]


async def _refuse_n(rig: Rig, target: str, count: int) -> None:
    for _ in range(count):
        reader, writer = await rig.open()
        writer.write(_connect_request(target))
        await writer.drain()
        await asyncio.wait_for(reader.read(), 3)
        writer.close()


@pytest.mark.factory_green_ok(reason="le compteur d'attente est déjà libéré dans le finally du proxy")
def test_connections_waiting_then_closed_or_refused_free_their_slot() -> None:
    statuses: list[int] = []

    async def scenario(rig: Rig) -> None:
        for _ in range(64):
            _reader, writer = await rig.open()
            writer.close()
        await _refuse_n(rig, "exemple.test:80", 64)
        await asyncio.sleep(0.3)
        reader, writer = await rig.open()
        writer.write(_connect_request("public.test:443"))
        await writer.drain()
        statuses.append(_status(await _head_short(reader)))
        writer.close()

    _run([[PUBLIC]], scenario)
    assert statuses == [200]


@pytest.mark.factory_green_ok(
    reason="le compteur d'attente est déjà décrémenté une seule fois par connexion"
)
def test_the_cap_still_holds_after_64_resolved_refusals() -> None:
    outcome: list[bytes] = []
    lines_before: list[int] = []

    async def scenario(rig: Rig) -> None:
        await _refuse_n(rig, "exemple.test:443", 64)
        waiting = [await rig.open() for _ in range(64)]
        await asyncio.sleep(0.5)
        lines_before.append(len(rig.lines))
        reader, writer = await rig.open()
        writer.write(_connect_request("public.test:443"))
        await writer.drain()
        try:
            outcome.append(await asyncio.wait_for(reader.read(100), 2))
        except TimeoutError:
            outcome.append(b"aucune fermeture")
        writer.close()
        for _held_reader, held in waiting:
            held.close()

    rig = _run([["10.0.0.1"]], scenario)
    assert outcome == [b""], "le plafond de 64 est annulé par un double décrément"
    assert len(rig.lines) == lines_before[0] == 64


def test_a_too_slow_resolution_is_answered_with_502_name_not_found(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    _set_limit(monkeypatch, "_RESOLVE_TIMEOUT", 0.3)
    outcome: list[int] = []

    class Stuck(Rig):
        async def _resolve(self, name: str, port: int) -> list[str]:
            await asyncio.sleep(60)
            return [PUBLIC]

    async def scenario(rig: Rig) -> None:
        reader, writer = await rig.open()
        writer.write(_connect_request("lent.test:443"))
        await writer.drain()
        try:
            outcome.append(_status(await _head_short(reader)))
        except TimeoutError:
            raise AssertionError("aucune réponse à une résolution trop lente") from None
        writer.close()

    rig = Stuck([[PUBLIC]])

    async def main() -> None:
        proxy = await start_proxy(
            "127.0.0.1",
            0,
            resolve=rig._resolve,
            connect=rig._connect,
            log=rig.lines.append,
            clock=lambda: NOW,
        )
        rig.port = proxy.sockets[0].getsockname()[1]
        try:
            await scenario(rig)
        finally:
            proxy.close()

    asyncio.run(main())
    assert outcome == [502]
    assert len(rig.lines) == 1
    assert rig.lines[0].endswith("lent.test:443 nom introuvable")


@pytest.mark.factory_green_ok(reason="le 502 « nom introuvable » existe déjà pour une liste vide")
def test_a_name_that_does_not_resolve_is_answered_with_502_name_not_found() -> None:
    result: list[int] = []

    async def scenario(rig: Rig) -> None:
        reader, writer = await rig.open()
        writer.write(_connect_request("inconnu.test:443"))
        await writer.drain()
        result.append(_status(await _head_short(reader)))
        writer.close()

    rig = _run([[]], scenario)
    assert result == [502]
    assert len(rig.lines) == 1
    match = re.match(LINE, rig.lines[0])
    assert match is not None
    assert match.groups() == ("inconnu.test:443", "nom introuvable")
    assert rig.connected == []


@pytest.mark.factory_green_ok(reason="l'ordre IPv4 d'abord existe déjà dans le proxy")
def test_ipv4_is_tried_before_ipv6() -> None:
    async def scenario(rig: Rig) -> None:
        await _open_tunnel(rig)

    rig = _run([["2606:2800:220:1:248:1893:25c8:1946", PUBLIC]], scenario)
    assert rig.connected == [(PUBLIC, 443)]
