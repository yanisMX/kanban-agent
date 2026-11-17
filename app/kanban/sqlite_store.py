"""Adaptateur SQLite du tableau : schéma, mode WAL, `BEGIN IMMEDIATE`, SQL paramétré.

Interface : `open_board` seulement ; la classe qui satisfait `Store` reste interne.
"""

from __future__ import annotations

from pathlib import Path

from app.kanban.board import Board


def open_board(database: str | Path) -> Board:
    """Ouvre (et crée au besoin) la base, puis renvoie le tableau.

    `":memory:"` donne une base en mémoire ; un fichier passe en mode WAL et son dossier
    parent est créé s'il manque.
    """
    raise NotImplementedError
