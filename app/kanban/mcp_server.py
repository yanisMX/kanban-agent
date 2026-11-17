"""Adaptateur MCP (stdio) : identité par l'environnement, six outils, erreurs métier → `ToolError`.

Aucune règle métier ici ; rien n'est écrit sur la sortie standard, qui porte le protocole.
"""

from __future__ import annotations

from collections.abc import Mapping

from mcp.server.mcpserver import MCPServer


def create_server(env: Mapping[str, str]) -> MCPServer:
    """Construit le serveur sans le lancer.

    Lit `KANBAN_ACTOR` (absent ou inconnu → `UnknownActor`) et `KANBAN_DB`, ouvre le tableau,
    nettoie les exécutions interrompues, enregistre les six outils.
    """
    raise NotImplementedError


def main() -> None:
    """Lance le serveur en stdio ; une `KanbanError` au démarrage sort avec le code 1 sur stderr."""
    raise NotImplementedError
