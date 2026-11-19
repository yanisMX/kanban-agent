"""Route du livrable : `GET /cards/{id}/deliverable`, derrière le gardien du jeton `user`."""

from __future__ import annotations

from starlette.types import ASGIApp

from app.kanban.board import Board
from app.orchestrator.ports import CardFiles


def deliverable_app(board: Board, files: CardFiles) -> ASGIApp:
    """Application ASGI qui sert le livrable en pièce jointe ; 404 si carte ou livrable absents."""
    raise NotImplementedError
