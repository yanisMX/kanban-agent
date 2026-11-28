"""Routes `/api` : adaptateur mince entre HTTP et le cœur (tickets 03 et suivants)."""

from __future__ import annotations

import json
import logging
import secrets
from collections.abc import Awaitable, Callable
from typing import Any, Final

from starlette.applications import Starlette
from starlette.requests import Request
from starlette.responses import JSONResponse, Response
from starlette.routing import Route
from starlette.types import ASGIApp

from app.identity.ports import IdentityError, IdentityUnavailable, IdentityVerifier
from app.kanban.board import Board
from app.kanban.errors import (
    AccessDenied,
    AccountConflict,
    ActorNotAllowed,
    CardFailed,
    CardLocked,
    CardNotFound,
    EditRefused,
    IdentityRefused,
    InvalidInput,
    KanbanError,
    TransitionRefused,
)
from app.web.session import (
    account_of,
    cleared_cookie,
    json_headers,
    secret_of,
    session_cookie,
)

logger = logging.getLogger(__name__)

MAX_BODY: Final = 256 * 1024
_CORE_ERRORS: Final[tuple[tuple[type[KanbanError], int, str], ...]] = (
    (CardNotFound, 404, "not_found"),
    (InvalidInput, 422, "invalid_input"),
    (EditRefused, 422, "edit_refused"),
    (TransitionRefused, 409, "transition_refused"),
    (CardLocked, 409, "card_locked"),
    (CardFailed, 409, "card_failed"),
    (AccountConflict, 409, "conflict"),
    (ActorNotAllowed, 403, "actor_not_allowed"),
)
_IDENTITY_FIELDS: Final = ("author", "owner_id", "actor", "user_id")

Handler = Callable[[Request], Awaitable[Response]]


class _PayloadTooLarge(Exception):
    pass


def _error(status: int, error: str, detail: str) -> JSONResponse:
    return JSONResponse({"error": error, "detail": detail}, status_code=status, headers=_headers())


def _headers() -> dict[str, str]:
    return {k.decode(): v.decode() for k, v in json_headers() if k != b"content-type"}


def _json(body: Any, status: int = 200) -> JSONResponse:
    return JSONResponse(body, status_code=status, headers=_headers())


async def _read_object(request: Request, allowed: tuple[str, ...]) -> dict[str, Any]:
    """Corps JSON objet aux clés permises, 256 Kio au plus ; sinon `InvalidInput`/`_PayloadTooLarge`."""
    declared = request.headers.get("content-length")
    if declared is not None and declared.isdigit() and int(declared) > MAX_BODY:
        raise _PayloadTooLarge
    body = b""
    async for chunk in request.stream():
        body += chunk
        if len(body) > MAX_BODY:
            raise _PayloadTooLarge
    try:
        data = json.loads(body)
    except ValueError:
        raise InvalidInput("Corps JSON invalide.") from None
    if not isinstance(data, dict):
        raise InvalidInput("Le corps doit être un objet JSON.")
    refused = [key for key in _IDENTITY_FIELDS if key in data]
    if refused:
        raise InvalidInput(f"Champ d'identité interdit : {', '.join(refused)}.")
    if set(data) - set(allowed):
        raise InvalidInput("Champ inconnu dans le corps.")
    return data


def _handled(handler: Handler) -> Handler:
    """Traduit les erreurs du cœur et du vérificateur en contrat d'erreurs ; le reste donne un 500."""

    async def wrapper(request: Request) -> Response:
        try:
            return await handler(request)
        except _PayloadTooLarge:
            return _error(413, "payload_too_large", "Corps trop volumineux.")
        except (IdentityError, IdentityRefused):
            return _error(401, "unauthenticated", "Jeton d'identité invalide.")
        except IdentityUnavailable:
            return _error(503, "identity_unavailable", "Vérification d'identité indisponible.")
        except AccessDenied as error:
            return _error(403, "access_denied", str(error))
        except KanbanError as error:
            for kind, status, code in _CORE_ERRORS:
                if isinstance(error, kind):
                    return _error(status, code, str(error))
            logger.exception("Erreur du cœur sans correspondance HTTP.")
            return _error(500, "internal_error", "Erreur interne du serveur.")
        except Exception:
            logger.exception("Erreur imprévue dans l'API.")
            return _error(500, "internal_error", "Erreur interne du serveur.")

    return wrapper


def create_api(board: Board, verifier: IdentityVerifier) -> ASGIApp:
    """Application des routes `/api` ; le gardien de session l'enveloppe (`app.server`)."""

    async def open_session(request: Request) -> Response:
        data = await _read_object(request, ("id_token",))
        token = data.get("id_token")
        if not isinstance(token, str):
            raise InvalidInput("`id_token` doit être une chaîne.")
        identity = await verifier.verify(token)
        secret = secrets.token_urlsafe(32)
        account = board.accounts.sign_in(identity, secret)
        response = _json({"email": account.email, "role": account.role})
        response.headers.append("set-cookie", session_cookie(secret))
        return response

    async def close_session(request: Request) -> Response:
        secret = secret_of(request.scope)
        if secret is not None:
            board.accounts.sign_out(secret)
        response = Response(status_code=204, headers=_headers())
        response.headers.append("set-cookie", cleared_cookie())
        return response

    async def me(request: Request) -> Response:
        account = account_of(request.scope)
        if account is None:  # le gardien l'exclut ; défense en profondeur
            return _error(401, "unauthenticated", "Session absente ou expirée.")
        return _json({"email": account.email, "role": account.role})

    async def not_found(_request: Request, _exc: Exception) -> Response:
        return _error(404, "not_found", "Route inconnue.")

    async def not_allowed(_request: Request, _exc: Exception) -> Response:
        return _error(405, "method_not_allowed", "Méthode non autorisée.")

    return Starlette(
        routes=[
            Route("/api/session", _handled(open_session), methods=["POST"]),
            Route("/api/session", _handled(close_session), methods=["DELETE"]),
            Route("/api/me", _handled(me), methods=["GET"]),
        ],
        exception_handlers={404: not_found, 405: not_allowed},
    )
