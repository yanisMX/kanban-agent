"""Adaptateur SQLite du tableau : schéma, mode WAL, `BEGIN IMMEDIATE`, SQL paramétré.

Interface : `open_board` seulement ; la classe qui satisfait `Store` reste interne.
"""

from __future__ import annotations

import sqlite3
import threading
from collections.abc import Iterator
from contextlib import contextmanager
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from app.kanban.board import Board, Transaction
from app.kanban.errors import CardLocked
from app.kanban.model import (
    Actor,
    Card,
    CardDraft,
    Comment,
    ReportParams,
    Role,
    Run,
    RunKind,
    Status,
)

_SCHEMA = """
CREATE TABLE IF NOT EXISTS cards (
  id                INTEGER PRIMARY KEY,
  role              TEXT NOT NULL CHECK (role IN ('report')),
  title             TEXT NOT NULL,
  description       TEXT NOT NULL,
  status            TEXT NOT NULL CHECK (status IN
                      ('todo','in_progress','needs_info','in_review','done')),
  failed            INTEGER NOT NULL DEFAULT 0 CHECK (failed IN (0,1)),
  failure_reason    TEXT CHECK (failure_reason IN
                      ('error','budget_exceeded','max_turns','too_many_rejections','interrupted')),
  revision_count    INTEGER NOT NULL DEFAULT 0 CHECK (revision_count >= 0),
  workflow_override TEXT,
  max_budget_usd    REAL CHECK (max_budget_usd > 0),
  params            TEXT NOT NULL,
  created_at        TEXT NOT NULL,
  updated_at        TEXT NOT NULL,
  CHECK ((failed = 1) = (failure_reason IS NOT NULL))
);
CREATE TABLE IF NOT EXISTS comments (
  id         INTEGER PRIMARY KEY,
  card_id    INTEGER NOT NULL REFERENCES cards(id),
  author     TEXT NOT NULL CHECK (author IN ('user','triage','worker','reviewer')),
  body       TEXT NOT NULL,
  created_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS runs (
  id          INTEGER PRIMARY KEY,
  card_id     INTEGER NOT NULL REFERENCES cards(id),
  kind        TEXT NOT NULL CHECK (kind IN ('triage','work','review')),
  status      TEXT NOT NULL CHECK (status IN
                ('running','success','failed','budget_exceeded','max_turns')),
  cost_usd    REAL CHECK (cost_usd >= 0),
  duration_ms INTEGER CHECK (duration_ms >= 0),
  session_id  TEXT,
  started_at  TEXT NOT NULL,
  ended_at    TEXT
);
CREATE INDEX IF NOT EXISTS comments_by_card ON comments(card_id, id);
CREATE UNIQUE INDEX IF NOT EXISTS one_running_run_per_card ON runs(card_id) WHERE status = 'running';
"""


def _card(row: sqlite3.Row) -> Card:
    return Card(
        id=row["id"],
        role=row["role"],
        title=row["title"],
        description=row["description"],
        status=row["status"],
        failed=bool(row["failed"]),
        failure_reason=row["failure_reason"],
        revision_count=row["revision_count"],
        workflow_override=row["workflow_override"],
        max_budget_usd=row["max_budget_usd"],
        params=ReportParams.model_validate_json(row["params"]),
        created_at=_parse_datetime(row["created_at"]),
        updated_at=_parse_datetime(row["updated_at"]),
    )


def _comment(row: sqlite3.Row) -> Comment:
    return Comment(
        id=row["id"],
        card_id=row["card_id"],
        author=row["author"],
        body=row["body"],
        created_at=_parse_datetime(row["created_at"]),
    )


def _run(row: sqlite3.Row) -> Run:
    return Run(
        id=row["id"],
        card_id=row["card_id"],
        kind=row["kind"],
        status=row["status"],
        cost_usd=row["cost_usd"],
        duration_ms=row["duration_ms"],
        session_id=row["session_id"],
        started_at=_lenient_datetime(row["started_at"]),
        ended_at=_parse_datetime(row["ended_at"]) if row["ended_at"] else None,
    )


def _parse_datetime(value: str) -> datetime:
    """Lit une date ISO ; une date sans fuseau est lue comme UTC."""
    parsed = datetime.fromisoformat(value)
    return parsed if parsed.tzinfo is not None else parsed.replace(tzinfo=UTC)


def _lenient_datetime(value: str | bytes) -> datetime | None:
    """Lit `started_at` ; une valeur illisible donne `None` (le nettoyage du démarrage doit tenir)."""
    try:
        return _parse_datetime(value)  # type: ignore[arg-type]
    except (ValueError, TypeError):
        return None


def _iso(value: datetime | None) -> str | None:
    return value.isoformat() if value is not None else None


class _SqliteTransaction:
    def __init__(self, conn: sqlite3.Connection) -> None:
        self._conn = conn

    def get_card(self, card_id: int) -> Card | None:
        row = self._conn.execute("SELECT * FROM cards WHERE id = ?", (card_id,)).fetchone()
        return _card(row) if row else None

    def find_cards(self, status: Status | None, role: Role | None) -> list[Card]:
        rows = self._conn.execute(
            "SELECT * FROM cards WHERE (?1 IS NULL OR status = ?1) AND (?2 IS NULL OR role = ?2) "
            "ORDER BY id",
            (status, role),
        ).fetchall()
        return [_card(r) for r in rows]

    def insert_card(self, draft: CardDraft) -> Card:
        cursor = self._conn.execute(
            "INSERT INTO cards (role, title, description, status, failed, failure_reason, "
            "revision_count, workflow_override, max_budget_usd, params, created_at, updated_at) "
            "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
            (
                draft.role,
                draft.title,
                draft.description,
                draft.status,
                int(draft.failed),
                draft.failure_reason,
                draft.revision_count,
                draft.workflow_override,
                draft.max_budget_usd,
                draft.params.model_dump_json(),
                _iso(draft.created_at),
                _iso(draft.updated_at),
            ),
        )
        return Card(id=cursor.lastrowid or 0, **draft.model_dump())

    def save_card(self, card: Card) -> None:
        self._conn.execute(
            "UPDATE cards SET title = ?, description = ?, status = ?, failed = ?, "
            "failure_reason = ?, revision_count = ?, workflow_override = ?, max_budget_usd = ?, "
            "params = ?, updated_at = ? WHERE id = ?",
            (
                card.title,
                card.description,
                card.status,
                int(card.failed),
                card.failure_reason,
                card.revision_count,
                card.workflow_override,
                card.max_budget_usd,
                card.params.model_dump_json(),
                _iso(card.updated_at),
                card.id,
            ),
        )

    def comments_of(self, card_id: int) -> list[Comment]:
        rows = self._conn.execute(
            "SELECT * FROM comments WHERE card_id = ? ORDER BY id", (card_id,)
        ).fetchall()
        return [_comment(r) for r in rows]

    def insert_comment(self, card_id: int, author: Actor, body: str, at: datetime) -> Comment:
        cursor = self._conn.execute(
            "INSERT INTO comments (card_id, author, body, created_at) VALUES (?, ?, ?, ?)",
            (card_id, author, body, _iso(at)),
        )
        return Comment(
            id=cursor.lastrowid or 0, card_id=card_id, author=author, body=body, created_at=at
        )

    def get_run(self, run_id: int) -> Run | None:
        row = self._conn.execute("SELECT * FROM runs WHERE id = ?", (run_id,)).fetchone()
        return _run(row) if row else None

    def running_run(self, card_id: int) -> Run | None:
        row = self._conn.execute(
            "SELECT * FROM runs WHERE card_id = ? AND status = 'running'", (card_id,)
        ).fetchone()
        return _run(row) if row else None

    def running_runs(self) -> list[Run]:
        rows = self._conn.execute("SELECT * FROM runs WHERE status = 'running' ORDER BY id")
        return [_run(r) for r in rows.fetchall()]

    def insert_run(self, card_id: int, kind: RunKind, at: datetime) -> Run:
        try:
            cursor = self._conn.execute(
                "INSERT INTO runs (card_id, kind, status, started_at) VALUES (?, ?, 'running', ?)",
                (card_id, kind, _iso(at)),
            )
        except sqlite3.IntegrityError:
            raise CardLocked(f"La carte {card_id} est verrouillée par une exécution en cours.") from None
        return Run(
            id=cursor.lastrowid or 0,
            card_id=card_id,
            kind=kind,
            status="running",
            cost_usd=None,
            duration_ms=None,
            session_id=None,
            started_at=at,
            ended_at=None,
        )

    def save_run(self, run: Run) -> None:
        self._conn.execute(
            "UPDATE runs SET status = ?, cost_usd = ?, duration_ms = ?, session_id = ?, "
            "ended_at = ? WHERE id = ?",
            (
                run.status,
                run.cost_usd,
                run.duration_ms,
                run.session_id,
                _iso(run.ended_at),
                run.id,
            ),
        )


class _SqliteStore:
    def __init__(self, conn: sqlite3.Connection) -> None:
        self._conn = conn
        self._lock = threading.RLock()

    @contextmanager
    def transaction(self, *, write: bool) -> Iterator[Transaction]:
        with self._lock:
            self._conn.execute("BEGIN IMMEDIATE" if write else "BEGIN")
            try:
                yield _SqliteTransaction(self._conn)
            except BaseException:
                self._conn.execute("ROLLBACK")
                raise
            else:
                self._conn.execute("COMMIT")

    def close(self) -> None:
        with self._lock:
            self._conn.close()


def open_board(database: str | Path) -> Board:
    """Ouvre (et crée au besoin) la base, puis renvoie le tableau.

    `":memory:"` donne une base en mémoire ; un fichier passe en mode WAL et son dossier
    parent est créé s'il manque.
    """
    target: Any = database
    if str(database) != ":memory:":
        path = Path(database)
        path.parent.mkdir(parents=True, exist_ok=True)
        target = path
    conn = sqlite3.connect(target, isolation_level=None, check_same_thread=False, timeout=5.0)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    if str(database) != ":memory:":
        conn.execute("PRAGMA journal_mode = WAL")
    conn.executescript(_SCHEMA)
    conn.execute("PRAGMA user_version = 1")
    return Board(_SqliteStore(conn))
