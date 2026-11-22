"""Garde des appels d'outils de l'agent : liste blanche, chemins de la carte, URL de `WebFetch`.

Le contrôle d'URL porte sur l'URL seule (pas de résolution DNS) : un nom public qui résout vers une
adresse privée passe, risque accepté (pare-feu de sortie hors code).
"""

from __future__ import annotations

import ipaddress
from collections.abc import Mapping
from pathlib import Path
from typing import Any
from urllib.parse import urlsplit

FILE_TOOLS: Mapping[str, tuple[str, ...]] = {
    "Read": ("file_path",),
    "Write": ("file_path",),
    "Edit": ("file_path",),
    "Glob": ("path",),
    "Grep": ("path",),
}
OPEN_TOOLS = frozenset({"WebSearch", "StructuredOutput"})
_OPTIONAL_PATH_TOOLS = frozenset({"Glob", "Grep"})
_PATTERN_FIELDS: Mapping[str, str] = {"Glob": "pattern", "Grep": "glob"}


def _unsafe_pattern(value: Any) -> bool:
    if not isinstance(value, str) or "\x00" in value:
        return True
    if "{" in value or "}" in value or ".." in value:
        return True
    return value.startswith(("/", "\\", "~"))


_INVALID_URL = "URL invalide."
_INTERNAL_URL = "URL refusée : adresse interne ou non publique."
_HOST_CHARS = frozenset("abcdefghijklmnopqrstuvwxyz0123456789-.")


def _embedded_ipv4(address: ipaddress.IPv6Address) -> list[ipaddress.IPv4Address]:
    found: list[ipaddress.IPv4Address] = []
    if address.ipv4_mapped is not None:
        found.append(address.ipv4_mapped)
    if address.sixtofour is not None:
        found.append(address.sixtofour)
    if address.teredo is not None:
        found.extend(address.teredo)
    packed = address.packed
    if packed[:12] == bytes(12) or packed[:12] == bytes.fromhex("0064ff9b0000000000000000"):
        found.append(ipaddress.IPv4Address(packed[12:]))
    return found


def _check_ipv6(host: str) -> str | None:
    try:
        address = ipaddress.IPv6Address(host)
    except ValueError:
        return _INVALID_URL
    if not address.is_global or any(not v4.is_global for v4 in _embedded_ipv4(address)):
        return _INTERNAL_URL
    return None


def _check_host(raw: str) -> str | None:
    try:
        host = raw.encode("idna").decode("ascii").lower()
    except UnicodeError:
        return _INVALID_URL
    if not host or not set(host) <= _HOST_CHARS:
        return _INVALID_URL
    host = host.rstrip(".")
    try:
        if not ipaddress.IPv4Address(host).is_global:
            return _INTERNAL_URL
        return None
    except ValueError:
        pass
    last = host.rsplit(".", 1)[-1]
    hex_digits = "0123456789abcdef"
    if last.isdigit() or (last.startswith("0x") and set(last[2:]) <= set(hex_digits)):
        return _INTERNAL_URL
    if "." not in host or host == "localhost" or host.endswith(".localhost"):
        return _INTERNAL_URL
    return None


def _check_url(url: Any) -> str | None:
    if not isinstance(url, str) or url == "":
        return _INVALID_URL
    if any(ord(c) <= 0x20 or ord(c) == 0x7F or c == "\\" for c in url):
        return _INVALID_URL
    try:
        parts = urlsplit(url)
        host = parts.hostname
        parts.port  # noqa: B018 - lève ValueError si le port est illisible
    except ValueError:
        return _INVALID_URL
    if parts.scheme.lower() != "https":
        return "URL refusée : https obligatoire."
    if "@" in parts.netloc:
        return "URL refusée : identifiants interdits."
    if not host:
        return _INVALID_URL
    if parts.netloc.startswith("["):
        return _check_ipv6(host)
    return _check_host(host)


def check_tool_call(tool_name: str, tool_input: Mapping[str, Any], root: Path) -> str | None:
    """`None` si l'appel est permis ; sinon la raison du refus, courte, sans chemin absolu du serveur."""
    if tool_name == "WebFetch":
        return _check_url(tool_input.get("url"))
    if tool_name in OPEN_TOOLS:
        return None
    if tool_name not in FILE_TOOLS:
        return "Outil non autorisé."
    base = root.resolve()
    for field in FILE_TOOLS[tool_name]:
        if field not in tool_input:
            if tool_name in _OPTIONAL_PATH_TOOLS:
                continue
            return "Chemin manquant."
        value = tool_input[field]
        if not isinstance(value, str) or value == "" or "\x00" in value or value.startswith("~"):
            return "Chemin invalide."
        try:
            target = (base / value).resolve()
        except (OSError, RuntimeError, ValueError):
            return "Chemin invalide."
        if target != base and base not in target.parents:
            return "Chemin hors du dossier de la carte."
    pattern_field = _PATTERN_FIELDS.get(tool_name)
    if pattern_field is not None and pattern_field in tool_input:
        if _unsafe_pattern(tool_input[pattern_field]):
            return "Motif hors du dossier de la carte."
    return None
