"""Route du livrable : `GET /cards/{id}/deliverable`, derrière le gardien du jeton `user`."""

from __future__ import annotations

from starlette.requests import Request
from starlette.responses import FileResponse, JSONResponse, Response
from starlette.types import ASGIApp, Receive, Scope, Send

from app.kanban.board import Board
from app.kanban.errors import KanbanError
from app.kanban.guard import actor_of
from app.orchestrator.ports import CardFiles

_TYPES = {
    "md": "text/markdown; charset=utf-8",
    "pdf": "application/pdf",
    "docx": "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
}
_NOT_FOUND = {"detail": "Livrable introuvable."}


def deliverable_app(board: Board, files: CardFiles) -> ASGIApp:
    """Application ASGI qui sert le livrable en pièce jointe ; 404 si carte ou livrable absents."""

    async def app(scope: Scope, receive: Receive, send: Send) -> None:
        request = Request(scope, receive)
        response: Response
        if actor_of(scope) != "user":  # seul l'utilisateur télécharge (M10, F-007)
            response = JSONResponse(
                {"detail": "Jeton manquant ou invalide."},
                status_code=401,
                headers={"WWW-Authenticate": "Bearer"},
            )
        elif request.method != "GET":
            response = JSONResponse(
                {"detail": "Méthode non autorisée."}, status_code=405, headers={"Allow": "GET"}
            )
        else:
            response = _serve(board, files, int(request.path_params["card_id"]))
        await response(scope, receive, send)

    return app


def _serve(board: Board, files: CardFiles, card_id: int) -> Response:
    try:
        card = board.get_card("user", card_id)
    except KanbanError:
        return JSONResponse(_NOT_FOUND, status_code=404)
    fmt = card.params.output_format
    path = files.deliverable(card_id, fmt)
    if path is None:
        return JSONResponse(_NOT_FOUND, status_code=404)
    return FileResponse(
        path,
        media_type=_TYPES[fmt],
        filename=f"carte-{card_id}.{fmt}",
        content_disposition_type="attachment",
        headers={"X-Content-Type-Options": "nosniff", "Cache-Control": "no-store"},
    )
