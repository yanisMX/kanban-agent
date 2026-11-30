"""Adaptateur MCP (stdio) : identité par l'environnement, six outils, erreurs métier → `ToolError`.

Aucune règle métier ici ; rien n'est écrit sur la sortie standard, qui porte le protocole.
"""

from __future__ import annotations

import logging
import os
import sys
from collections.abc import Callable, Iterator, Mapping
from contextlib import contextmanager
from pathlib import Path
from typing import Any, get_args

from mcp.server.mcpserver import Context, MCPServer
from mcp.server.mcpserver.exceptions import ToolError
from mcp.types import ToolAnnotations
from pydantic import StrictFloat, StrictInt

from app.kanban.board import Board, parse_actor
from app.kanban.errors import KanbanError
from app.kanban.model import (
    Actor,
    Depth,
    OutputFormat,
    Role,
    Status,
    TaskType,
)
from app.kanban.sqlite_store import open_board

logger = logging.getLogger(__name__)
_DEFAULT_DB = Path.home() / ".kanban-agent" / "kanban.db"


@contextmanager
def _tool_errors(tool_name: str) -> Iterator[None]:
    """Erreur métier → son message ; toute autre exception → message générique, détail en journal."""
    try:
        yield
    except KanbanError as exc:
        raise ToolError(str(exc)) from exc
    except Exception:
        logger.exception("Erreur imprévue dans l'outil %s", tool_name)
        raise ToolError("Erreur interne du serveur.") from None


def _values(literal: Any) -> str:
    return ", ".join(get_args(literal))


def create_server(env: Mapping[str, str]) -> MCPServer:
    """Construit le serveur stdio sans le lancer.

    Lit `KANBAN_ACTOR` (absent ou inconnu → `UnknownActor`) et `KANBAN_DB`, ouvre le tableau,
    nettoie les exécutions interrompues, enregistre les six outils.
    """
    actor: Actor = parse_actor(env.get("KANBAN_ACTOR"))
    board = open_board(env.get("KANBAN_DB") or _DEFAULT_DB)
    board.recover_interrupted_runs(actor)
    return build_server(board, lambda _ctx: actor, owner=board.accounts.admin().id)


def build_server(
    board: Board, actor_of: Callable[[Context], str], *, owner: int | None = None
) -> MCPServer:
    """Enregistre les six outils ; l'acteur vient de `actor_of`, appelé à chaque requête.

    Chaque outil agit pour le compte `owner` (`None` : l'administrateur, écart provisoire à Q1).
    """
    who: int = board.accounts.admin().id if owner is None else owner
    server = MCPServer("kanban")
    read_only = ToolAnnotations(read_only_hint=True)
    statuses, roles = _values(Status), _values(Role)
    task_types, depths, formats = _values(TaskType), _values(Depth), _values(OutputFormat)

    @server.tool(
        description=(
            f"Liste les cartes du tableau, par identifiant croissant, avec filtres "
            f"facultatifs. À utiliser pour voir l'état du tableau avant d'agir. "
            f"`status` parmi : {statuses}. `role` parmi : {roles}."
        ),
        annotations=read_only,
    )
    def list_cards(ctx: Context, status: str | None = None, role: str | None = None) -> dict[str, Any]:
        with _tool_errors("list_cards"):
            cards = board.list_cards(actor_of(ctx), owner=who, status=status, role=role)
        return {"cards": [card.model_dump(mode="json") for card in cards]}

    @server.tool(
        description=(
            "Lit une carte et ses commentaires, dans l'ordre chronologique. À "
            "utiliser pour connaître le détail d'une carte à partir de son "
            "identifiant."
        ),
        annotations=read_only,
    )
    def get_card(ctx: Context, id: int) -> dict[str, Any]:
        with _tool_errors("get_card"):
            return board.get_card(actor_of(ctx), id, owner=who).model_dump(mode="json")

    @server.tool(
        description=(
            f"Crée une carte, placée en « todo ». `role` parmi : {roles}. `params` "
            f"contient `task_type` parmi {task_types} et `output_format` parmi {formats}, "
            f"obligatoires, et, facultatifs, `subject`, `goal`, `audience` et `depth` parmi "
            f"{depths} (défaut `summary`) ; l'agent déduit un sujet absent du titre et de la "
            f"description. "
            f"`max_budget_usd` est un budget strictement positif ; vide, la limite du "
            f"serveur s'applique."
        )
    )
    def create_card(
        ctx: Context,
        role: str,
        title: str,
        description: str,
        params: dict[str, Any],
        workflow_override: str | None = None,
        max_budget_usd: StrictFloat | StrictInt | None = None,
    ) -> dict[str, Any]:
        data = {
            "role": role,
            "title": title,
            "description": description,
            "params": params,
            "workflow_override": workflow_override,
            "max_budget_usd": max_budget_usd,
        }
        with _tool_errors("create_card"):
            return board.create_card(actor_of(ctx), data, owner=who).model_dump(mode="json")

    @server.tool(
        description=(
            "Modifie une carte (À faire, Besoin de précisions ou en Échec, hors "
            "exécution en cours). `changes` ne contient que : `title`, `description`,"
            " `params` (fusionné champ à champ), `workflow_override`, "
            "`max_budget_usd`. Le statut ne se change qu'avec `move_card`."
        )
    )
    def update_card(ctx: Context, id: int, changes: dict[str, Any]) -> dict[str, Any]:
        with _tool_errors("update_card"):
            return board.update_card(actor_of(ctx), id, changes, owner=who).model_dump(mode="json")

    @server.tool(
        description=(
            f"Déplace une carte vers un autre statut, selon la machine à états du "
            f"tableau. `status` parmi : {statuses}. Un déplacement interdit renvoie "
            f"les statuts possibles."
        )
    )
    def move_card(ctx: Context, id: int, status: str) -> dict[str, Any]:
        with _tool_errors("move_card"):
            return board.move_card(actor_of(ctx), id, status, owner=who).model_dump(mode="json")

    @server.tool(
        description=(
            "Ajoute un commentaire à une carte, signé de l'identité de l'appelant. À "
            "utiliser pour poser une question, répondre ou laisser une note sur la "
            "carte."
        )
    )
    def add_comment(ctx: Context, id: int, body: str) -> dict[str, Any]:
        with _tool_errors("add_comment"):
            return board.add_comment(actor_of(ctx), id, body, owner=who).model_dump(mode="json")

    return server


def main() -> None:
    """Lance le serveur en stdio ; une `KanbanError` au démarrage sort avec le code 1 sur stderr."""
    try:
        server = create_server(os.environ)
    except KanbanError as exc:
        print(str(exc), file=sys.stderr)
        sys.exit(1)
    server.run("stdio")
