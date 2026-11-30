"""Routes `/api` : adaptateur mince entre HTTP et le cœur (tickets 03 et suivants)."""

from __future__ import annotations

import json
import logging
import secrets
from collections.abc import Awaitable, Callable
from datetime import datetime
from typing import Any, Final

from starlette.applications import Starlette
from starlette.requests import Request
from starlette.responses import JSONResponse, Response
from starlette.routing import Route
from starlette.types import ASGIApp

from app.identity.ports import IdentityError, IdentityUnavailable, IdentityVerifier
from app.kanban.board import Board, meta
from app.kanban.errors import (
    AccessDenied,
    AccountConflict,
    AccountNotFound,
    ActorNotAllowed,
    AdminOnly,
    CardFailed,
    CardLocked,
    CardNotFound,
    EditRefused,
    IdentityRefused,
    InvalidInput,
    InvitationNotFound,
    KanbanError,
    TransitionRefused,
)
from app.kanban.model import BillingSource
from app.orchestrator.deliverable_http import serve_deliverable
from app.orchestrator.ports import CardFiles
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
    (AccountNotFound, 404, "not_found"),
    (InvitationNotFound, 404, "not_found"),
    (AdminOnly, 403, "admin_only"),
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


async def _read_object(request: Request, allowed: tuple[str, ...] | None) -> dict[str, Any]:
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
    except (ValueError, RecursionError):
        raise InvalidInput("Corps JSON invalide.") from None
    if not isinstance(data, dict):
        raise InvalidInput("Le corps doit être un objet JSON.")
    refused = [key for key in _IDENTITY_FIELDS if key in data]
    if refused:
        raise InvalidInput(f"Champ d'identité interdit : {', '.join(refused)}.")
    if allowed is not None and set(data) - set(allowed):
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


def create_api(
    board: Board,
    verifier: IdentityVerifier,
    files: CardFiles,
    pause_of: Callable[[BillingSource], datetime | None],
) -> ASGIApp:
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

    def caller(request: Request) -> int:
        """Compte administrateur de la session ; le rôle est vérifié avant toute lecture du corps."""
        account = account_of(request.scope)
        if account is None or account.role != "admin":
            raise AdminOnly("Réservé à l'administrateur.")
        return account.id

    def owner(request: Request) -> int:
        """Propriétaire des cartes : le compte de la session, jamais le corps (F-007)."""
        account = account_of(request.scope)
        if account is None:  # le gardien l'exclut ; défense en profondeur
            raise CardNotFound("Carte inconnue.")
        return account.id

    def card_id(request: Request) -> int:
        return int(request.path_params["card_id"])

    def text_field(data: dict[str, Any], name: str) -> str:
        value = data.get(name)
        if not isinstance(value, str):
            raise InvalidInput(f"`{name}` doit être une chaîne.")
        return value

    async def read_schedule(request: Request) -> Response:
        account = account_of(request.scope)
        if account is None:  # le gardien l'exclut ; défense en profondeur
            return _error(401, "unauthenticated", "Session absente ou expirée.")
        spending = board.accounts.spending(account.id)
        paused = pause_of(spending.source)
        return _json(
            {
                **spending.model_dump(mode="json"),
                "paused_until": paused.isoformat() if paused is not None else None,
            }
        )

    async def read_meta(_request: Request) -> Response:
        return _json(meta())

    async def list_cards(request: Request) -> Response:
        cards = board.list_cards(
            "user",
            owner=owner(request),
            status=request.query_params.get("status"),
            role=request.query_params.get("role"),
        )
        return _json({"cards": [c.model_dump(mode="json") for c in cards]})

    async def read_card(request: Request) -> Response:
        who, cid = owner(request), card_id(request)
        detail = board.get_card("user", cid, owner=who)
        runs = board.list_runs("user", cid, owner=who)
        body = detail.model_dump(mode="json")
        body["runs"] = [r.model_dump(mode="json") for r in runs.runs]
        body["total_cost_usd"] = runs.total_cost_usd
        return _json(body)

    async def create_card(request: Request) -> Response:
        who = owner(request)
        data = await _read_object(request, None)
        return _json(board.create_card("user", data, owner=who).model_dump(mode="json"), 201)

    async def update_card(request: Request) -> Response:
        who = owner(request)
        data = await _read_object(request, None)
        card = board.update_card("user", card_id(request), data, owner=who)
        return _json(card.model_dump(mode="json"))

    async def move_card(request: Request) -> Response:
        who = owner(request)
        data = await _read_object(request, ("status",))
        card = board.move_card("user", card_id(request), text_field(data, "status"), owner=who)
        return _json(card.model_dump(mode="json"))

    async def add_comment(request: Request) -> Response:
        who = owner(request)
        data = await _read_object(request, ("body",))
        body = text_field(data, "body")
        comment = board.add_comment("user", card_id(request), body, owner=who)
        return _json(comment.model_dump(mode="json"), 201)

    async def delete_card(request: Request) -> Response:
        cid = card_id(request)
        board.delete_card("user", cid, owner=owner(request))
        try:
            files.remove(cid)
        except OSError:
            logger.exception("Dossier de la carte %s impossible à effacer.", cid)
        return Response(status_code=204, headers=_headers())

    async def deliverable(request: Request) -> Response:
        response = serve_deliverable(board, files, card_id(request), owner=owner(request))
        if response is None:
            return _error(404, "not_found", "Livrable introuvable.")
        response.headers["cache-control"] = "no-store"
        return response

    async def list_users(request: Request) -> Response:
        views = board.accounts.list_accounts(caller(request))
        return _json({"users": [v.model_dump(mode="json", exclude={"uid"}) for v in views]})

    async def update_user(request: Request) -> Response:
        who = caller(request)
        data = await _read_object(request, ("status", "daily_budget_usd"))
        view = board.accounts.update_account(who, int(request.path_params["account_id"]), data)
        return _json(view.model_dump(mode="json", exclude={"uid"}))

    async def list_invitations(request: Request) -> Response:
        found = board.accounts.list_invitations(caller(request))
        return _json({"invitations": [i.model_dump(mode="json") for i in found]})

    async def create_invitation(request: Request) -> Response:
        who = caller(request)
        data = await _read_object(request, ("email",))
        invitation = board.accounts.invite(who, data.get("email"))
        return _json(invitation.model_dump(mode="json"), 201)

    async def delete_invitation(request: Request) -> Response:
        board.accounts.revoke_invitation(caller(request), int(request.path_params["invitation_id"]))
        return Response(status_code=204, headers=_headers())

    async def read_settings(request: Request) -> Response:
        return _json(board.accounts.settings(caller(request)).model_dump(mode="json"))

    async def update_settings(request: Request) -> Response:
        who = caller(request)
        data = await _read_object(request, ("api_key_daily_budget_usd",))
        return _json(board.accounts.update_settings(who, data).model_dump(mode="json"))

    async def not_found(_request: Request, _exc: Exception) -> Response:
        return _error(404, "not_found", "Route inconnue.")

    async def not_allowed(_request: Request, _exc: Exception) -> Response:
        return _error(405, "method_not_allowed", "Méthode non autorisée.")

    return Starlette(
        routes=[
            Route("/api/session", _handled(open_session), methods=["POST"]),
            Route("/api/session", _handled(close_session), methods=["DELETE"]),
            Route("/api/me", _handled(me), methods=["GET"]),
            Route("/api/schedule", _handled(read_schedule), methods=["GET"]),
            Route("/api/meta", _handled(read_meta), methods=["GET"]),
            Route("/api/cards", _handled(list_cards), methods=["GET"]),
            Route("/api/cards", _handled(create_card), methods=["POST"]),
            Route("/api/cards/{card_id:int}", _handled(read_card), methods=["GET"]),
            Route("/api/cards/{card_id:int}", _handled(update_card), methods=["PATCH"]),
            Route("/api/cards/{card_id:int}", _handled(delete_card), methods=["DELETE"]),
            Route("/api/cards/{card_id:int}/move", _handled(move_card), methods=["POST"]),
            Route("/api/cards/{card_id:int}/comments", _handled(add_comment), methods=["POST"]),
            Route("/api/cards/{card_id:int}/deliverable", _handled(deliverable), methods=["GET"]),
            Route("/api/admin/users", _handled(list_users), methods=["GET"]),
            Route("/api/admin/users/{account_id:int}", _handled(update_user), methods=["PATCH"]),
            Route("/api/admin/invitations", _handled(list_invitations), methods=["GET"]),
            Route("/api/admin/invitations", _handled(create_invitation), methods=["POST"]),
            Route(
                "/api/admin/invitations/{invitation_id:int}",
                _handled(delete_invitation),
                methods=["DELETE"],
            ),
            Route("/api/admin/settings", _handled(read_settings), methods=["GET"]),
            Route("/api/admin/settings", _handled(update_settings), methods=["PATCH"]),
        ],
        exception_handlers={404: not_found, 405: not_allowed},
    )
