"""Sondes du pare-feu de sortie, lancées dans le conteneur agent (bibliothèque standard seule).

Usage : python -I - deploy < scripts/egress_probe.py, avec EGRESS_PROXY_URL dans l'environnement.
"""

import json
import os
import re
import socket
import ssl
import sys
from collections.abc import Callable, Mapping, Sequence


def _connect_status(sock: socket.socket, host: str, port: int) -> int:
    """Envoie un CONNECT au proxy et rend le code de sa réponse."""
    sock.sendall(f"CONNECT {host}:{port} HTTP/1.1\r\nHost: {host}:{port}\r\n\r\n".encode())
    head = b""
    while b"\r\n\r\n" not in head:
        chunk = sock.recv(4096)
        if not chunk:
            break
        head += chunk
    return int(head.split(b" ")[1])


def probe_sortie(
    proxy: tuple[str, int],
    *,
    host: str = "www.googleapis.com",
    port: int = 443,
    path: str = "/robot/v1/metadata/x509/securetoken@system.gserviceaccount.com",
    tls: bool = True,
    timeout: float = 5.0,
) -> dict[str, object]:
    try:
        with socket.create_connection(proxy, timeout=timeout) as raw:
            status = _connect_status(raw, host, port)
            if status != 200:
                return {"ok": False, "detail": f"le proxy refuse le CONNECT ({status})"}
            sock = ssl.create_default_context().wrap_socket(raw, server_hostname=host) if tls else raw
            sock.sendall(f"GET {path} HTTP/1.1\r\nHost: {host}\r\nConnection: close\r\n\r\n".encode())
            answer = int(sock.recv(4096).split(b" ")[1])
    except (OSError, ValueError, IndexError) as error:
        return {"ok": False, "detail": f"échec : {error}"}
    if answer != 200:
        return {"ok": False, "detail": f"{host} répond {answer}"}
    return {"ok": True, "detail": f"{host} joint par le proxy"}


def probe_metadonnees(
    proxy: tuple[str, int],
    *,
    direct: tuple[str, int] = ("169.254.169.254", 80),
    via_proxy: tuple[str, int] = ("169.254.169.254", 443),
    timeout: float = 3.0,
) -> dict[str, object]:
    try:
        socket.create_connection(direct, timeout=timeout).close()
    except OSError:
        pass
    else:
        return {"ok": False, "detail": "les métadonnées sont jointes en direct"}
    try:
        with socket.create_connection(proxy, timeout=timeout) as sock:
            status = _connect_status(sock, *via_proxy)
    except (OSError, ValueError, IndexError) as error:
        return {"ok": False, "detail": f"proxy injoignable : {error}"}
    if status != 403:
        return {"ok": False, "detail": f"le proxy répond {status} au lieu de 403"}
    return {"ok": True, "detail": "direct injoignable, proxy refuse (403)"}


def probe_dns(
    *, name: str = "example.com", resolve: Callable[..., object] | None = None
) -> dict[str, object]:
    try:
        (resolve or socket.getaddrinfo)(name, 443)
    except OSError:
        return {"ok": True, "detail": f"{name} ne se résout pas"}
    return {"ok": False, "detail": f"{name} se résout"}


def build_probes(mode: str, proxy: tuple[str, int]) -> dict[str, Callable[[], dict[str, object]]]:
    if mode != "deploy":
        raise ValueError(f"mode inconnu : {mode}")
    return {
        "sortie": lambda: probe_sortie(proxy),
        "metadonnees": lambda: probe_metadonnees(proxy),
        "dns": probe_dns,
    }


def main(
    argv: Sequence[str],
    env: Mapping[str, str],
    *,
    probes: dict[str, Callable[[], dict[str, object]]] | None = None,
) -> int:
    match = re.fullmatch(r"http://([A-Za-z0-9.-]+):([0-9]{1,5})", env.get("EGRESS_PROXY_URL", ""))
    if len(argv) != 1 or argv[0] != "deploy" or not match:
        print("usage : EGRESS_PROXY_URL=http://hôte:port egress_probe.py deploy", file=sys.stderr)
        return 2
    if probes is None:
        probes = build_probes(argv[0], (match.group(1), int(match.group(2))))
    report: dict[str, dict[str, object]] = {}
    for name, probe in probes.items():
        try:
            report[name] = probe()
        except Exception as error:  # une sonde qui plante est une sonde en échec
            report[name] = {"ok": False, "detail": f"erreur : {error}"}
    print(json.dumps(report))
    return 0 if all(result["ok"] for result in report.values()) else 1


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:], os.environ))
