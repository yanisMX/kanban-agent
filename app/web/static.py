"""Service des fichiers construits du front, CSP et configuration publique (ticket 01)."""

import os
import re
import secrets
import stat
from collections.abc import Mapping
from pathlib import Path

from starlette.responses import JSONResponse, Response
from starlette.types import ASGIApp, Receive, Scope, Send


class WebConfigError(ValueError):
    """Configuration du front invalide ; le message nomme la variable, jamais la valeur."""


_API_KEY = re.compile(r"[A-Za-z0-9_-]{10,100}", re.ASCII)
_AUTH_DOMAIN = re.compile(r"([a-z0-9]([a-z0-9-]{0,61}[a-z0-9])?\.)+[a-z]{2,63}", re.ASCII)
_NONCE_TAG = re.compile(r'<meta name="csp-nonce" content="__CSP_NONCE__"\s*/?>')
_NONCE_SLOT = "__CSP_NONCE__"
_RESERVED = ("/api", "/mcp", "/health", "/cards")
_MAX_FILE = 10 * 1024 * 1024
_LONG_CACHE = "public, max-age=31536000, immutable"
_TYPES = {
    ".js": "text/javascript; charset=utf-8",
    ".css": "text/css; charset=utf-8",
    ".svg": "image/svg+xml",
    ".woff2": "font/woff2",
    ".png": "image/png",
    ".json": "application/json",
}


def load_public_config(env: Mapping[str, str], project_id: str) -> dict[str, str]:
    """{"apiKey", "authDomain", "projectId"} ; WebConfigError si une valeur manque ou est invalide."""
    api_key = env.get("FIREBASE_API_KEY") or ""
    if not api_key.strip():
        raise WebConfigError("FIREBASE_API_KEY est obligatoire.")
    if not _API_KEY.fullmatch(api_key):
        raise WebConfigError("FIREBASE_API_KEY est invalide.")
    auth_domain = env.get("FIREBASE_AUTH_DOMAIN") or f"{project_id}.firebaseapp.com"
    if not _AUTH_DOMAIN.fullmatch(auth_domain):
        raise WebConfigError("FIREBASE_AUTH_DOMAIN est invalide.")
    return {"apiKey": api_key, "authDomain": auth_domain, "projectId": project_id}


def _csp(nonce: str, auth_domain: str) -> str:
    return "; ".join(
        [
            "default-src 'self'",
            "script-src 'self' https://apis.google.com",
            f"style-src 'self' 'nonce-{nonce}'",
            "img-src 'self' data:",
            "font-src 'self'",
            "connect-src 'self' https://identitytoolkit.googleapis.com https://securetoken.googleapis.com",
            f"frame-src https://{auth_domain}",
            "object-src 'none'",
            "base-uri 'none'",
            "form-action 'self'",
            "frame-ancestors 'none'",
        ]
    )


def _is_reserved(path: str) -> bool:
    return any(path == prefix or path.startswith(prefix + "/") for prefix in _RESERVED)


def _read_regular_file(base: Path, relative: str) -> bytes | None:
    """Contenu d'un fichier ordinaire sous `base`, sinon None (I10)."""
    segments = relative.split("/")
    for segment in segments:
        if segment in ("", ".", "..") or segment.startswith(".") or "\\" in segment or "\x00" in segment:
            return None
    try:
        root = os.path.realpath(base)
        target = os.path.join(root, *segments)
        if not os.path.realpath(target).startswith(root + os.sep):
            return None
        fd = os.open(target, os.O_RDONLY | os.O_NOFOLLOW | os.O_CLOEXEC)
    except (OSError, ValueError):
        return None
    try:
        info = os.fstat(fd)
        if not stat.S_ISREG(info.st_mode) or info.st_size > _MAX_FILE:
            return None
        with os.fdopen(fd, "rb", closefd=False) as handle:
            return handle.read()
    finally:
        os.close(fd)


class _WebApp:
    def __init__(self, dist: Path | None, public_config: Mapping[str, str]) -> None:
        self._dist = dist
        self._config = dict(public_config)
        self._index: str | None = None
        if dist is not None:
            try:
                index = (dist / "index.html").read_text(encoding="utf-8")
            except (OSError, ValueError):
                raise WebConfigError("WEB_DIST doit contenir un index.html lisible.") from None
            if index.count(_NONCE_SLOT) != 1 or len(_NONCE_TAG.findall(index)) != 1:
                raise WebConfigError("index.html doit contenir une seule fois l'emplacement du nonce.")
            self._index = index

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        nonce = secrets.token_urlsafe(16)
        response = self._respond(scope["method"], scope["path"], nonce)
        response.headers["Content-Security-Policy"] = _csp(nonce, self._config["authDomain"])
        response.headers["X-Content-Type-Options"] = "nosniff"
        response.headers["Referrer-Policy"] = "same-origin"
        await response(scope, receive, send)

    def _respond(self, method: str, path: str, nonce: str) -> Response:
        if method != "GET" or _is_reserved(path) or (self._dist is None and path != "/app-config.json"):
            return self._not_found()
        if path == "/app-config.json":
            return JSONResponse(self._config, headers={"Cache-Control": "no-cache"})
        assert self._dist is not None  # noqa: S101
        if path.startswith("/assets/"):
            content = _read_regular_file(self._dist / "assets", path[len("/assets/") :])
            if content is None:
                return self._not_found()
            return self._file(path, content, _LONG_CACHE)
        name = path[1:]
        if name and "/" not in name and name != "index.html":
            content = _read_regular_file(self._dist, name)
            if content is not None:
                return self._file(path, content, "no-cache")
        return self._html(nonce)

    @staticmethod
    def _not_found() -> Response:
        return JSONResponse({"detail": "Introuvable."}, status_code=404)

    @staticmethod
    def _file(path: str, content: bytes, cache: str) -> Response:
        media = _TYPES.get(os.path.splitext(path)[1], "application/octet-stream")
        return Response(content, media_type=media, headers={"Cache-Control": cache})

    def _html(self, nonce: str) -> Response:
        assert self._index is not None  # noqa: S101
        return Response(
            self._index.replace(_NONCE_SLOT, nonce),
            media_type="text/html; charset=utf-8",
            headers={"Cache-Control": "no-cache"},
        )


def create_web_app(dist: Path | None, public_config: Mapping[str, str]) -> ASGIApp:
    """Application de la dernière route ; WebConfigError si dist est inutilisable."""
    return _WebApp(dist, public_config)
