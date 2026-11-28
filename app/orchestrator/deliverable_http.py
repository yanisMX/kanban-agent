"""Route du livrable : `GET /cards/{id}/deliverable`, derrière le gardien du jeton `user`."""

from __future__ import annotations

import os
import stat
from collections.abc import Iterator
from typing import BinaryIO

from starlette.background import BackgroundTask
from starlette.requests import Request
from starlette.responses import JSONResponse, Response, StreamingResponse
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
_CHUNK = 64 * 1024
_OPEN_FLAGS = os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK | os.O_CLOEXEC


def deliverable_app(board: Board, files: CardFiles, *, owner: int | None = None) -> ASGIApp:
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
            served = serve_deliverable(board, files, int(request.path_params["card_id"]), owner=owner)
            response = served or JSONResponse(_NOT_FOUND, status_code=404)
        await response(scope, receive, send)

    return app


def serve_deliverable(
    board: Board, files: CardFiles, card_id: int, *, owner: int | None
) -> Response | None:
    """Livrable en pièce jointe ; `None` si la carte ou le livrable est absent."""
    try:
        card = board.get_card("user", card_id, owner=owner)
    except KanbanError:
        return None
    fmt = card.params.output_format
    path = files.deliverable(card_id, fmt)
    if path is None:
        return None
    try:  # O_NOFOLLOW : un lien posé après le contrôle donne ELOOP, jamais la lecture de sa cible (D7)
        fd = os.open(path, _OPEN_FLAGS)
    except OSError:
        return None
    try:
        info = os.fstat(fd)
        if not stat.S_ISREG(info.st_mode):
            os.close(fd)
            return None
    except OSError:
        os.close(fd)
        return None
    stream = os.fdopen(fd, "rb", buffering=0)  # prend le descripteur ; close() est idempotent
    return StreamingResponse(
        _chunks(stream),
        media_type=_TYPES[fmt],
        headers={
            "Content-Length": str(info.st_size),
            "Content-Disposition": f'attachment; filename="carte-{card_id}.{fmt}"',
            "X-Content-Type-Options": "nosniff",
            "Cache-Control": "no-store",
        },
        # Si le client coupe en cours de flux, le descripteur se ferme à la collecte du générateur.
        background=BackgroundTask(stream.close),
    )


def _chunks(stream: BinaryIO) -> Iterator[bytes]:
    try:
        while chunk := stream.read(_CHUNK):
            yield chunk
    finally:
        stream.close()
