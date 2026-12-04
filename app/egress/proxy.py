"""Proxy CONNECT de sortie : autonome, bibliothèque standard seule (aucun import de app)."""

import asyncio
import contextlib
import ipaddress
import re
import socket
import sys
from collections.abc import Awaitable, Callable
from datetime import UTC, datetime
from typing import Any

Resolver = Callable[[str, int], Awaitable[list[str]]]
Connector = Callable[[str, int], Awaitable[tuple[asyncio.StreamReader, asyncio.StreamWriter]]]

_HEAD_LIMIT = 8192
_HEAD_TIMEOUT = 10.0
_CONNECT_TIMEOUT = 10.0
_IDLE_TIMEOUT = 15 * 60.0
_MAX_TUNNELS = 64
_MAX_PENDING = 64  # connexions qui n'ont pas encore leurs en-têtes complets, ou qui résolvent
_RESOLVE_TIMEOUT = 5.0
_ALLOWED_PORT = 443

_AUTHORITY = re.compile(r"(?:([A-Za-z0-9.-]{1,253})|\[([0-9A-Fa-f:.]{2,45})\]):([0-9]{1,5})")

_V4_EXCLUDED = ipaddress.ip_network("192.0.0.0/24")
_V6_BASE = ipaddress.ip_network("2000::/3")
_V6_EXCLUDED = (
    ipaddress.ip_network("2002::/16"),
    ipaddress.ip_network("2001::/32"),
    ipaddress.ip_network("3fff::/20"),
)


def _allowed(text: str) -> bool:
    try:
        address = ipaddress.ip_address(text)
    except ValueError:
        return False
    if isinstance(address, ipaddress.IPv4Address):
        return address.is_global and not address.is_multicast and address not in _V4_EXCLUDED
    if address not in _V6_BASE or not address.is_global:
        return False
    return not any(address in network for network in _V6_EXCLUDED)


async def _system_resolve(name: str, port: int) -> list[str]:
    loop = asyncio.get_running_loop()
    infos = await loop.getaddrinfo(name, port, type=socket.SOCK_STREAM)
    return [str(info[4][0]) for info in infos]


async def _system_connect(address: str, port: int) -> tuple[asyncio.StreamReader, asyncio.StreamWriter]:
    return await asyncio.open_connection(address, port)


def _default_log(line: str) -> None:
    print(line, flush=True)


def _default_clock() -> datetime:
    return datetime.now(UTC)


async def _read_head(reader: asyncio.StreamReader) -> tuple[bytes, bytes] | None:
    buffer = b""
    while b"\r\n\r\n" not in buffer:
        if len(buffer) > _HEAD_LIMIT:
            return None
        chunk = await reader.read(_HEAD_LIMIT + 1)
        if not chunk:
            if not buffer:
                raise EOFError
            return None
        buffer += chunk
    head, _, rest = buffer.partition(b"\r\n\r\n")
    if len(head) > _HEAD_LIMIT:
        return None
    return head, rest


async def _pump(
    reader: asyncio.StreamReader, writer: asyncio.StreamWriter, activity: asyncio.Event
) -> None:
    try:
        while data := await reader.read(65536):
            activity.set()
            writer.write(data)
            await writer.drain()
        if writer.can_write_eof():  # demi-fermeture : l'autre sens continue
            writer.write_eof()
    except OSError:
        return


async def _tunnel(
    client_reader: asyncio.StreamReader,
    client_writer: asyncio.StreamWriter,
    upstream_reader: asyncio.StreamReader,
    upstream_writer: asyncio.StreamWriter,
) -> None:
    """Copie dans les deux sens ; un seul délai d'inactivité, remis à zéro par tout trafic."""
    activity = asyncio.Event()
    both = asyncio.gather(
        _pump(client_reader, upstream_writer, activity),
        _pump(upstream_reader, client_writer, activity),
    )
    try:
        while not both.done():
            activity.clear()
            try:
                await asyncio.wait_for(_first(both, activity), _IDLE_TIMEOUT)
            except TimeoutError:
                return
    finally:
        both.cancel()
        await asyncio.gather(both, return_exceptions=True)


async def _first(both: "asyncio.Future[tuple[None, None]]", activity: asyncio.Event) -> None:
    """Rend dès qu'il y a du trafic ou que les deux sens sont finis."""
    waiter = asyncio.ensure_future(activity.wait())
    try:
        watched: set[asyncio.Future[Any]] = {waiter, both}
        await asyncio.wait(watched, return_when=asyncio.FIRST_COMPLETED)
    finally:
        waiter.cancel()


async def _close(writer: asyncio.StreamWriter) -> None:
    try:
        writer.close()
        await writer.wait_closed()
    except OSError:
        pass


async def start_proxy(
    host: str,
    port: int,
    *,
    resolve: Resolver | None = None,
    connect: Connector | None = None,
    log: Callable[[str], None] | None = None,
    clock: Callable[[], datetime] | None = None,
) -> asyncio.Server:
    do_resolve = resolve or _system_resolve
    do_connect = connect or _system_connect
    emit = log or _default_log
    now = clock or _default_clock
    tunnels = 0
    pending = 0

    async def refuse(writer: asyncio.StreamWriter, status: int, text: str, where: str, why: str) -> None:
        emit(f"{now().astimezone(UTC).isoformat()} refus {where} {why}")
        try:
            writer.write(f"HTTP/1.1 {status} {text}\r\nConnection: close\r\n\r\n".encode())
            await writer.drain()
        except OSError:
            pass

    async def serve(reader: asyncio.StreamReader, writer: asyncio.StreamWriter) -> None:
        nonlocal tunnels, pending
        upstream_writer: asyncio.StreamWriter | None = None
        counted = False
        waiting = False
        try:
            if pending >= _MAX_PENDING:
                # Fermée sans réponse ni ligne de log. Fin d'écriture d'abord, puis lecture brève :
                # fermer avec des octets non lus enverrait un RST qui efface la fin de la connexion.
                writer.write_eof()
                with contextlib.suppress(TimeoutError, OSError):
                    await asyncio.wait_for(reader.read(65536), 0.5)
                return
            pending += 1
            waiting = True
            try:
                received = await asyncio.wait_for(_read_head(reader), _HEAD_TIMEOUT)
            except TimeoutError:
                received = None
            except EOFError:
                return
            if received is None:
                await refuse(writer, 400, "Bad Request", "-", "requête invalide")
                return
            head, rest = received
            parts = head.split(b"\r\n", 1)[0].decode("latin-1").split(" ")
            if len(parts) != 3:
                await refuse(writer, 400, "Bad Request", "-", "requête invalide")
                return
            method, target, _version = parts
            if method != "CONNECT":
                await refuse(writer, 405, "Method Not Allowed", "-", "requête refusée")
                return
            match = _AUTHORITY.fullmatch(target)
            if match is None:
                await refuse(writer, 400, "Bad Request", "-", "requête invalide")
                return
            name = match.group(1) or match.group(2)
            number = int(match.group(3))
            if number != _ALLOWED_PORT:
                await refuse(writer, 403, "Forbidden", target, "port interdit")
                return
            try:
                addresses = await asyncio.wait_for(do_resolve(name, number), _RESOLVE_TIMEOUT)
            except Exception:  # TimeoutError comprise : un nom trop lent est un nom introuvable
                addresses = []
            pending -= 1
            waiting = False
            if not addresses:
                await refuse(writer, 502, "Bad Gateway", target, "nom introuvable")
                return
            if not all(_allowed(address) for address in addresses):
                await refuse(writer, 403, "Forbidden", target, "adresse non globale")
                return
            if tunnels >= _MAX_TUNNELS:
                await refuse(writer, 503, "Service Unavailable", target, "trop de connexions")
                return
            tunnels += 1
            counted = True
            ordered = sorted(addresses, key=lambda a: ":" in a)
            upstream: tuple[asyncio.StreamReader, asyncio.StreamWriter] | None = None
            for address in ordered:
                try:
                    upstream = await asyncio.wait_for(do_connect(address, number), _CONNECT_TIMEOUT)
                    break
                except (TimeoutError, OSError):
                    continue
            if upstream is None:
                await refuse(writer, 502, "Bad Gateway", target, "connexion impossible")
                return
            upstream_reader, upstream_writer = upstream
            writer.write(b"HTTP/1.1 200 Connection established\r\n\r\n")
            if rest:
                upstream_writer.write(rest)
            await writer.drain()
            await _tunnel(reader, writer, upstream_reader, upstream_writer)
        except OSError:
            pass
        finally:
            if waiting:
                pending -= 1
            if counted:
                tunnels -= 1
            if upstream_writer is not None:
                await _close(upstream_writer)
            await _close(writer)

    return await asyncio.start_server(serve, host, port)


def main() -> None:
    port = int(sys.argv[1]) if len(sys.argv) > 1 else 3128

    async def run() -> None:
        server = await start_proxy("0.0.0.0", port)
        async with server:
            await server.serve_forever()

    asyncio.run(run())


if __name__ == "__main__":
    main()
