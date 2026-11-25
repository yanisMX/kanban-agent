"""Adaptateur SQLite du tableau : schéma, mode WAL, `BEGIN IMMEDIATE`, SQL paramétré.

Interface : `open_board` seulement ; la classe qui satisfait `Store` reste interne.
"""

from __future__ import annotations

import sqlite3
import threading
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from app.kanban.board import Board, Transaction
from app.kanban.errors import CardLocked, SchemaVersionError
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

_CARDS_COLUMNS = """
  id                INTEGER PRIMARY KEY,
  role              TEXT NOT NULL CHECK (role IN ('report')),
  title             TEXT NOT NULL,
  description       TEXT NOT NULL,
  status            TEXT NOT NULL CHECK (status IN
                      ('todo','in_progress','needs_info','in_review','done')),
  failed            INTEGER NOT NULL DEFAULT 0 CHECK (failed IN (0,1)),
  failure_reason    TEXT CHECK (failure_reason IN
                      ('error','budget_exceeded','max_turns','timeout','too_many_rejections',
                       'interrupted')),
  revision_count    INTEGER NOT NULL DEFAULT 0 CHECK (revision_count >= 0),
  workflow_override TEXT,
  max_budget_usd    REAL CHECK (max_budget_usd > 0),
  params            TEXT NOT NULL,
  created_at        TEXT NOT NULL,
  updated_at        TEXT NOT NULL,
  stage             TEXT CHECK (stage IN ('triage','work','review')),
  retouch_count     INTEGER NOT NULL DEFAULT 0 CHECK (retouch_count >= 0),
  CHECK ((failed = 1) = (failure_reason IS NOT NULL)),
  CHECK ((status = 'in_progress') = (stage IS NOT NULL))
"""
_RUNS_COLUMNS = """
  id               INTEGER PRIMARY KEY,
  card_id          INTEGER NOT NULL REFERENCES cards(id),
  kind             TEXT NOT NULL CHECK (kind IN ('triage','work','review')),
  status           TEXT NOT NULL CHECK (status IN
                     ('running','success','failed','budget_exceeded','max_turns','timeout',
                      'cancelled','rate_limited')),
  cost_usd         REAL CHECK (cost_usd >= 0),
  duration_ms      INTEGER CHECK (duration_ms >= 0),
  session_id       TEXT,
  started_at       TEXT NOT NULL,
  ended_at         TEXT,
  budget_usd       REAL CHECK (budget_usd > 0),
  cost_estimated   INTEGER NOT NULL DEFAULT 0 CHECK (cost_estimated IN (0,1)),
  cancel_requested INTEGER NOT NULL DEFAULT 0 CHECK (cancel_requested IN (0,1))
"""
_COMMENTS_TABLE = """
CREATE TABLE comments (
  id         INTEGER PRIMARY KEY,
  card_id    INTEGER NOT NULL REFERENCES cards(id),
  author     TEXT NOT NULL CHECK (author IN ('user','triage','worker','reviewer')),
  body       TEXT NOT NULL,
  created_at TEXT NOT NULL
);
"""
_RUN_INDEXES = """
CREATE UNIQUE INDEX one_running_run_per_card ON runs(card_id) WHERE status = 'running';
CREATE INDEX runs_by_started_at ON runs(started_at);
"""
_INDEXES = "CREATE INDEX comments_by_card ON comments(card_id, id);\n" + _RUN_INDEXES
_SCHEMA_VERSION = 3

_SCHEMA = (
    f"CREATE TABLE cards ({_CARDS_COLUMNS});\n{_COMMENTS_TABLE}"
    f"CREATE TABLE runs ({_RUNS_COLUMNS});\n{_INDEXES}"
)

_V1_CARD_FIELDS = (
    "id, role, title, description, status, failed, failure_reason, revision_count, "
    "workflow_override, max_budget_usd, params, created_at, updated_at"
)
_V2_CARD_FIELDS = _V1_CARD_FIELDS + ", stage"
_V1_RUN_FIELDS = "id, card_id, kind, status, cost_usd, duration_ms, session_id, started_at, ended_at"

_MIGRATE_V1 = f"""
CREATE TABLE cards_v3 ({_CARDS_COLUMNS});
INSERT INTO cards_v3 ({_V2_CARD_FIELDS})
  SELECT {_V1_CARD_FIELDS}, CASE WHEN status = 'in_progress' THEN 'triage' END FROM cards;
CREATE TABLE runs_v2 ({_RUNS_COLUMNS});
INSERT INTO runs_v2 ({_V1_RUN_FIELDS}) SELECT {_V1_RUN_FIELDS} FROM runs;
DROP TABLE runs;
DROP TABLE cards;
ALTER TABLE cards_v3 RENAME TO cards;
ALTER TABLE runs_v2 RENAME TO runs;
{_RUN_INDEXES}
"""

_MIGRATE_V2 = f"""
CREATE TABLE cards_v3 ({_CARDS_COLUMNS});
INSERT INTO cards_v3 ({_V2_CARD_FIELDS}) SELECT {_V2_CARD_FIELDS} FROM cards;
DROP TABLE cards;
ALTER TABLE cards_v3 RENAME TO cards;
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
        stage=row["stage"],
        retouch_count=row["retouch_count"],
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
        ended_at=_lenient_datetime(row["ended_at"]) if row["ended_at"] else None,
        budget_usd=row["budget_usd"],
        cost_estimated=bool(row["cost_estimated"]),
        cancel_requested=bool(row["cancel_requested"]),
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
        if not 0 < card_id < 2**63:  # hors des entiers SQLite : aucune carte ne peut exister
            return None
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
            "revision_count, workflow_override, max_budget_usd, params, created_at, updated_at, "
            "stage, retouch_count) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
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
                draft.stage,
                draft.retouch_count,
            ),
        )
        return Card(id=cursor.lastrowid or 0, **draft.model_dump())

    def save_card(self, card: Card) -> None:
        self._conn.execute(
            "UPDATE cards SET title = ?, description = ?, status = ?, failed = ?, "
            "failure_reason = ?, revision_count = ?, workflow_override = ?, max_budget_usd = ?, "
            "params = ?, updated_at = ?, stage = ?, retouch_count = ? WHERE id = ?",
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
                card.stage,
                card.retouch_count,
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

    def next_card_to_run(self) -> Card | None:
        row = self._conn.execute(
            "SELECT * FROM cards c WHERE c.status = 'in_progress' AND c.failed = 0 AND NOT EXISTS "
            "(SELECT 1 FROM runs r WHERE r.card_id = c.id AND r.status = 'running') "
            "ORDER BY c.id LIMIT 1"
        ).fetchone()
        return _card(row) if row else None

    def cancelling_runs(self) -> list[Run]:
        rows = self._conn.execute(
            "SELECT * FROM runs WHERE status = 'running' AND cancel_requested = 1 ORDER BY id"
        )
        return [_run(r) for r in rows.fetchall()]

    def spent_since(self, since: datetime) -> float:
        row = self._conn.execute(
            "SELECT COALESCE(SUM(CASE WHEN status = 'running' THEN COALESCE(budget_usd, 0) "
            "ELSE COALESCE(cost_usd, 0) END), 0) FROM runs WHERE started_at >= ?",
            (_iso(since),),
        ).fetchone()
        return float(row[0])

    def insert_run(
        self, card_id: int, kind: RunKind, at: datetime, budget_usd: float | None = None
    ) -> Run:
        try:
            cursor = self._conn.execute(
                "INSERT INTO runs (card_id, kind, status, started_at, budget_usd) "
                "VALUES (?, ?, 'running', ?, ?)",
                (card_id, kind, _iso(at), budget_usd),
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
            budget_usd=budget_usd,
        )

    def save_run(self, run: Run) -> None:
        self._conn.execute(
            "UPDATE runs SET status = ?, cost_usd = ?, duration_ms = ?, session_id = ?, "
            "ended_at = ?, budget_usd = ?, cost_estimated = ?, cancel_requested = ? WHERE id = ?",
            (
                run.status,
                run.cost_usd,
                run.duration_ms,
                run.session_id,
                _iso(run.ended_at),
                run.budget_usd,
                int(run.cost_estimated),
                int(run.cancel_requested),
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


def _migrate(conn: sqlite3.Connection, version: int) -> None:
    """Met la base au schéma courant, en une transaction ; une base plus récente est refusée."""
    if version > _SCHEMA_VERSION:
        raise SchemaVersionError(
            f"Base en version {version} de schéma, plus récente que celle du code "
            f"({_SCHEMA_VERSION}) : mettez le serveur à jour."
        )
    if version == _SCHEMA_VERSION:
        return
    has_tables = conn.execute("SELECT 1 FROM sqlite_master WHERE type = 'table'").fetchone()
    if version == 0 and has_tables:
        raise SchemaVersionError(
            "Base sans version de schéma mais contenant déjà des tables : "
            "ce n'est pas une base du Kanban, aucune table n'a été modifiée."
        )
    conn.execute("PRAGMA foreign_keys = OFF")
    try:
        conn.execute("BEGIN IMMEDIATE")
        try:
            # Relue sous verrou : un autre processus a pu migrer entre-temps.
            current = int(conn.execute("PRAGMA user_version").fetchone()[0])
            if current == _SCHEMA_VERSION:
                conn.execute("ROLLBACK")
                return
            if current in (1, 2):
                _run_statements(conn, _MIGRATE_V1 if current == 1 else _MIGRATE_V2)
                if conn.execute("PRAGMA foreign_key_check").fetchall():
                    raise sqlite3.IntegrityError("foreign_key_check non vide après migration")
            else:
                _run_statements(conn, _SCHEMA)
            conn.execute(f"PRAGMA user_version = {_SCHEMA_VERSION}")
        except BaseException:
            if conn.in_transaction:
                conn.execute("ROLLBACK")
            raise
        conn.execute("COMMIT")
    finally:
        conn.execute("PRAGMA foreign_keys = ON")


def _run_statements(conn: sqlite3.Connection, script: str) -> None:
    """Exécute un script instruction par instruction, dans la transaction déjà ouverte."""
    statement = ""
    for line in script.splitlines(keepends=True):
        statement += line
        if sqlite3.complete_statement(statement):
            conn.execute(statement)
            statement = ""


def open_board(database: str | Path, *, clock: Callable[[], datetime] | None = None) -> Board:
    """Ouvre (et crée au besoin) la base, la met au schéma v3, puis renvoie le tableau.

    `":memory:"` donne une base en mémoire ; un fichier passe en mode WAL et son dossier
    parent est créé s'il manque. Une base plus récente que le code lève `SchemaVersionError`.
    """
    target: Any = database
    if str(database) != ":memory:":
        path = Path(database)
        path.parent.mkdir(parents=True, exist_ok=True)
        target = path
    conn = sqlite3.connect(target, isolation_level=None, check_same_thread=False, timeout=5.0)
    try:
        conn.row_factory = sqlite3.Row
        version = int(conn.execute("PRAGMA user_version").fetchone()[0])
        if str(database) != ":memory:" and version <= _SCHEMA_VERSION:
            conn.execute("PRAGMA journal_mode = WAL")
        conn.execute("PRAGMA foreign_keys = ON")
        _migrate(conn, version)
    except BaseException:
        conn.close()
        raise
    return Board(_SqliteStore(conn), clock)
