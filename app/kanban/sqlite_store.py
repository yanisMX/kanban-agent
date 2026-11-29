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

from app.kanban.accounts import normalize_email
from app.kanban.board import Board, Transaction
from app.kanban.errors import AccountConflict, CardLocked, SchemaVersionError
from app.kanban.model import (
    Account,
    Actor,
    BudgetSettings,
    Candidate,
    Card,
    CardDraft,
    Comment,
    Invitation,
    ReportParams,
    Role,
    Run,
    RunKind,
    Status,
)

_CARDS_FIELDS = """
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
  retouch_count     INTEGER NOT NULL DEFAULT 0 CHECK (retouch_count >= 0)"""
_CARDS_CHECKS = """,
  CHECK ((failed = 1) = (failure_reason IS NOT NULL)),
  CHECK ((status = 'in_progress') = (stage IS NOT NULL))
"""
_CARDS_COLUMNS = _CARDS_FIELDS + _CARDS_CHECKS  # schéma v3 (cibles des migrations v1 et v2)
_CARDS_COLUMNS_V4 = (
    _CARDS_FIELDS
    + """,
  owner_id          INTEGER NOT NULL REFERENCES users(id),
  deleted_at        TEXT"""
    + _CARDS_CHECKS
)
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
_SCHEMA_VERSION = 4
_FALLBACK_ADMIN_EMAIL = "admin@kanban.invalid"
_ADMIN_BUDGET_USD = 3.0
_API_KEY_BUDGET_USD = 5.0

_ACCOUNT_TABLES = """
CREATE TABLE users (
  id               INTEGER PRIMARY KEY,
  uid              TEXT UNIQUE CHECK (uid IS NULL OR length(uid) BETWEEN 1 AND 128),
  email            TEXT NOT NULL UNIQUE,
  role             TEXT NOT NULL CHECK (role IN ('admin','member')),
  status           TEXT NOT NULL CHECK (status IN ('active','disabled')),
  daily_budget_usd REAL NOT NULL CHECK (daily_budget_usd >= 0),
  created_at       TEXT NOT NULL,
  last_login_at    TEXT
);
CREATE UNIQUE INDEX one_admin ON users(role) WHERE role = 'admin';
CREATE TABLE invitations (
  id          INTEGER PRIMARY KEY,
  email       TEXT NOT NULL UNIQUE,
  invited_by  INTEGER NOT NULL REFERENCES users(id),
  created_at  TEXT NOT NULL,
  consumed_at TEXT
);
CREATE TABLE sessions (
  token_sha256 TEXT PRIMARY KEY CHECK (length(token_sha256) = 64),
  user_id      INTEGER NOT NULL REFERENCES users(id),
  created_at   TEXT NOT NULL,
  last_seen_at TEXT NOT NULL
);
CREATE INDEX sessions_by_user ON sessions(user_id);
CREATE TABLE settings (
  id                       INTEGER PRIMARY KEY CHECK (id = 1),
  api_key_daily_budget_usd REAL NOT NULL CHECK (api_key_daily_budget_usd >= 0)
);
"""
_CARDS_BY_OWNER = "CREATE INDEX cards_by_owner ON cards(owner_id, id);\n"

_SCHEMA = (
    _ACCOUNT_TABLES
    + f"CREATE TABLE cards ({_CARDS_COLUMNS_V4});\n{_CARDS_BY_OWNER}{_COMMENTS_TABLE}"
    + f"CREATE TABLE runs ({_RUNS_COLUMNS});\n{_INDEXES}"
)

_V1_CARD_FIELDS = (
    "id, role, title, description, status, failed, failure_reason, revision_count, "
    "workflow_override, max_budget_usd, params, created_at, updated_at"
)
_V2_CARD_FIELDS = _V1_CARD_FIELDS + ", stage"
_V3_CARD_FIELDS = _V2_CARD_FIELDS + ", retouch_count"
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
        owner_id=row["owner_id"],
        deleted_at=_parse_datetime(row["deleted_at"]) if row["deleted_at"] else None,
    )


def _account(row: sqlite3.Row) -> Account:
    return Account(
        id=row["id"],
        uid=row["uid"],
        email=row["email"],
        role=row["role"],
        status=row["status"],
        daily_budget_usd=row["daily_budget_usd"],
        created_at=_parse_datetime(row["created_at"]),
        last_login_at=_parse_datetime(row["last_login_at"]) if row["last_login_at"] else None,
    )


def _invitation(row: sqlite3.Row) -> Invitation:
    return Invitation(
        id=row["id"],
        email=row["email"],
        invited_by=row["invited_by"],
        created_at=_parse_datetime(row["created_at"]),
        consumed_at=_parse_datetime(row["consumed_at"]) if row["consumed_at"] else None,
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

    def admin_account(self) -> Account:
        row = self._conn.execute("SELECT * FROM users WHERE role = 'admin'").fetchone()
        if row is None:  # impossible : la migration et la création de la base le posent
            raise SchemaVersionError("Base sans compte administrateur.")
        return _account(row)

    def account_by_uid(self, uid: str) -> Account | None:
        row = self._conn.execute("SELECT * FROM users WHERE uid = ?", (uid,)).fetchone()
        return _account(row) if row else None

    def account_by_email(self, email: str) -> Account | None:
        row = self._conn.execute("SELECT * FROM users WHERE email = ?", (email,)).fetchone()
        return _account(row) if row else None

    def save_account(self, account: Account) -> None:
        self._conn.execute(
            "UPDATE users SET uid = ?, status = ?, daily_budget_usd = ?, last_login_at = ? WHERE id = ?",
            (
                account.uid,
                account.status,
                account.daily_budget_usd,
                _iso(account.last_login_at),
                account.id,
            ),
        )

    def get_account(self, account_id: int) -> Account | None:
        if not 0 < account_id < 2**63:
            return None
        row = self._conn.execute("SELECT * FROM users WHERE id = ?", (account_id,)).fetchone()
        return _account(row) if row else None

    def insert_account(self, email: str, uid: str, budget_usd: float, at: datetime) -> Account:
        cursor = self._conn.execute(
            "INSERT INTO users (uid, email, role, status, daily_budget_usd, created_at) "
            "VALUES (?, ?, 'member', 'active', ?, ?)",
            (uid, email, budget_usd, _iso(at)),
        )
        row = self._conn.execute("SELECT * FROM users WHERE id = ?", (cursor.lastrowid,)).fetchone()
        return _account(row)

    def list_accounts(self) -> list[Account]:
        rows = self._conn.execute("SELECT * FROM users ORDER BY id").fetchall()
        return [_account(r) for r in rows]

    def spent_by_owner(self, since: datetime) -> dict[int, float]:
        rows = self._conn.execute(
            "SELECT c.owner_id AS owner, "
            "SUM(CASE WHEN r.status = 'running' THEN COALESCE(r.budget_usd, 0) "
            "ELSE COALESCE(r.cost_usd, 0) END) AS spent "
            "FROM runs r JOIN cards c ON c.id = r.card_id WHERE r.started_at >= ? GROUP BY c.owner_id",
            (_iso(since),),
        ).fetchall()
        return {int(r["owner"]): float(r["spent"]) for r in rows}

    def invitation_by_email(self, email: str) -> Invitation | None:
        row = self._conn.execute("SELECT * FROM invitations WHERE email = ?", (email,)).fetchone()
        return _invitation(row) if row else None

    def get_invitation(self, invitation_id: int) -> Invitation | None:
        if not 0 < invitation_id < 2**63:
            return None
        row = self._conn.execute("SELECT * FROM invitations WHERE id = ?", (invitation_id,)).fetchone()
        return _invitation(row) if row else None

    def list_invitations(self) -> list[Invitation]:
        rows = self._conn.execute("SELECT * FROM invitations ORDER BY id").fetchall()
        return [_invitation(r) for r in rows]

    def insert_invitation(self, email: str, invited_by: int, at: datetime) -> Invitation:
        cursor = self._conn.execute(
            "INSERT INTO invitations (email, invited_by, created_at) VALUES (?, ?, ?)",
            (email, invited_by, _iso(at)),
        )
        row = self._conn.execute(
            "SELECT * FROM invitations WHERE id = ?", (cursor.lastrowid,)
        ).fetchone()
        return _invitation(row)

    def consume_invitation(self, invitation_id: int, at: datetime) -> None:
        self._conn.execute(
            "UPDATE invitations SET consumed_at = ? WHERE id = ?", (_iso(at), invitation_id)
        )

    def delete_invitation(self, invitation_id: int) -> None:
        self._conn.execute("DELETE FROM invitations WHERE id = ?", (invitation_id,))

    def delete_sessions_of(self, account_id: int) -> None:
        self._conn.execute("DELETE FROM sessions WHERE user_id = ?", (account_id,))

    def get_settings(self) -> BudgetSettings:
        row = self._conn.execute("SELECT api_key_daily_budget_usd FROM settings WHERE id = 1").fetchone()
        return BudgetSettings(api_key_daily_budget_usd=row[0])

    def save_settings(self, settings: BudgetSettings) -> None:
        self._conn.execute(
            "UPDATE settings SET api_key_daily_budget_usd = ? WHERE id = 1",
            (settings.api_key_daily_budget_usd,),
        )

    def insert_session(self, digest: str, account_id: int, at: datetime) -> None:
        self._conn.execute(
            "INSERT INTO sessions (token_sha256, user_id, created_at, last_seen_at) VALUES (?, ?, ?, ?)",
            (digest, account_id, _iso(at), _iso(at)),
        )

    def get_session(self, digest: str) -> tuple[Account, datetime, datetime] | None:
        row = self._conn.execute(
            "SELECT u.*, s.created_at AS s_created, s.last_seen_at AS s_seen "
            "FROM sessions s JOIN users u ON u.id = s.user_id WHERE s.token_sha256 = ?",
            (digest,),
        ).fetchone()
        if row is None:
            return None
        return _account(row), _parse_datetime(row["s_created"]), _parse_datetime(row["s_seen"])

    def touch_session(self, digest: str, at: datetime) -> None:
        self._conn.execute(
            "UPDATE sessions SET last_seen_at = ? WHERE token_sha256 = ?", (_iso(at), digest)
        )

    def delete_session(self, digest: str) -> None:
        self._conn.execute("DELETE FROM sessions WHERE token_sha256 = ?", (digest,))

    def delete_expired_sessions(self, idle_before: datetime, created_before: datetime) -> int:
        rows = self._conn.execute(
            "SELECT token_sha256, created_at, last_seen_at FROM sessions"
        ).fetchall()
        expired = [
            r["token_sha256"]
            for r in rows
            if _parse_datetime(r["last_seen_at"]) < idle_before
            or _parse_datetime(r["created_at"]) < created_before
        ]
        for digest in expired:
            self._conn.execute("DELETE FROM sessions WHERE token_sha256 = ?", (digest,))
        return len(expired)

    def find_cards(self, status: Status | None, role: Role | None, owner: int) -> list[Card]:
        rows = self._conn.execute(
            "SELECT * FROM cards WHERE (?1 IS NULL OR status = ?1) AND (?2 IS NULL OR role = ?2) "
            "AND owner_id = ?3 AND deleted_at IS NULL ORDER BY id",
            (status, role, owner),
        ).fetchall()
        return [_card(r) for r in rows]

    def insert_card(self, draft: CardDraft) -> Card:
        cursor = self._conn.execute(
            "INSERT INTO cards (role, title, description, status, failed, failure_reason, "
            "revision_count, workflow_override, max_budget_usd, params, created_at, updated_at, "
            "stage, retouch_count, owner_id, deleted_at) "
            "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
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
                draft.owner_id,
                _iso(draft.deleted_at),
            ),
        )
        return Card(id=cursor.lastrowid or 0, **draft.model_dump())

    def save_card(self, card: Card) -> None:
        self._conn.execute(
            "UPDATE cards SET title = ?, description = ?, status = ?, failed = ?, "
            "failure_reason = ?, revision_count = ?, workflow_override = ?, max_budget_usd = ?, "
            "params = ?, updated_at = ?, stage = ?, retouch_count = ?, deleted_at = ? WHERE id = ?",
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
                _iso(card.deleted_at),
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

    def runs_of(self, card_id: int) -> list[Run]:
        rows = self._conn.execute("SELECT * FROM runs WHERE card_id = ? ORDER BY id", (card_id,))
        return [_run(r) for r in rows.fetchall()]

    def running_run(self, card_id: int) -> Run | None:
        row = self._conn.execute(
            "SELECT * FROM runs WHERE card_id = ? AND status = 'running'", (card_id,)
        ).fetchone()
        return _run(row) if row else None

    def running_runs(self) -> list[Run]:
        rows = self._conn.execute("SELECT * FROM runs WHERE status = 'running' ORDER BY id")
        return [_run(r) for r in rows.fetchall()]

    def candidates(self, since: datetime) -> list[Candidate]:
        rows = self._conn.execute(
            "SELECT c.* FROM cards c WHERE c.status = 'in_progress' AND c.failed = 0 "
            "AND c.deleted_at IS NULL AND NOT EXISTS "
            "(SELECT 1 FROM runs r WHERE r.card_id = c.id AND r.status = 'running') "
            "ORDER BY c.id"
        ).fetchall()
        spent = self.spent_by_owner(since)
        result: list[Candidate] = []
        for row in rows:
            card = _card(row)
            owner = self.get_account(card.owner_id)
            if owner is None:
                continue
            result.append(
                Candidate(
                    card=card,
                    owner_role=owner.role,
                    owner_status=owner.status,
                    owner_spent_usd=spent.get(owner.id, 0.0),
                    owner_daily_budget_usd=owner.daily_budget_usd,
                )
            )
        return result

    def api_key_spent_since(self, since: datetime) -> float:
        row = self._conn.execute(
            "SELECT COALESCE(SUM(CASE WHEN r.status = 'running' THEN COALESCE(r.budget_usd, 0) "
            "ELSE COALESCE(r.cost_usd, 0) END), 0) FROM runs r JOIN cards c ON c.id = r.card_id "
            "JOIN users u ON u.id = c.owner_id WHERE u.role = 'member' AND r.started_at >= ?",
            (_iso(since),),
        ).fetchone()
        return float(row[0])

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


_MIGRATE_V3_CARDS = f"""
CREATE TABLE cards_v4 ({_CARDS_COLUMNS_V4});
INSERT INTO cards_v4 ({_V3_CARD_FIELDS}, owner_id, deleted_at)
  SELECT {_V3_CARD_FIELDS}, (SELECT id FROM users WHERE role = 'admin'), NULL FROM cards;
DROP TABLE cards;
ALTER TABLE cards_v4 RENAME TO cards;
{_CARDS_BY_OWNER}
"""
_INSERT_ADMIN = (
    "INSERT INTO users (uid, email, role, status, daily_budget_usd, created_at) "
    "VALUES (NULL, ?, 'admin', 'active', ?, ?)"
)
_INSERT_SETTINGS = "INSERT INTO settings (id, api_key_daily_budget_usd) VALUES (1, ?)"


def _seed_accounts(conn: sqlite3.Connection, admin_email: str, now: datetime) -> None:
    """Crée l'administrateur et les réglages ; adresse et date passent en paramètres SQL."""
    conn.execute(_INSERT_ADMIN, (admin_email, _ADMIN_BUDGET_USD, _iso(now)))
    conn.execute(_INSERT_SETTINGS, (_API_KEY_BUDGET_USD,))


def _migrate(conn: sqlite3.Connection, version: int, admin_email: str, now: datetime) -> None:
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
            if current == 0:
                _run_statements(conn, _SCHEMA)
                _seed_accounts(conn, admin_email, now)
            else:
                if current in (1, 2):
                    _run_statements(conn, _MIGRATE_V1 if current == 1 else _MIGRATE_V2)
                _run_statements(conn, _ACCOUNT_TABLES)
                _seed_accounts(conn, admin_email, now)
                _run_statements(conn, _MIGRATE_V3_CARDS)
                if conn.execute("PRAGMA foreign_key_check").fetchall():
                    raise sqlite3.IntegrityError("foreign_key_check non vide après migration")
            conn.execute(f"PRAGMA user_version = {_SCHEMA_VERSION}")
        except BaseException:
            if conn.in_transaction:
                conn.execute("ROLLBACK")
            raise
        conn.execute("COMMIT")
    finally:
        conn.execute("PRAGMA foreign_keys = ON")


def _adopt_admin_email(conn: sqlite3.Connection, admin_email: str) -> None:
    """Tant que l'administrateur n'est pas lié à un `uid`, `ADMIN_EMAIL` remplace son adresse."""
    conn.execute("BEGIN IMMEDIATE")
    try:
        admin = conn.execute("SELECT id, uid, email FROM users WHERE role = 'admin'").fetchone()
        if admin is not None and admin["uid"] is None and admin["email"] != admin_email:
            taken = conn.execute("SELECT 1 FROM users WHERE email = ?", (admin_email,)).fetchone()
            if taken:
                raise AccountConflict("ADMIN_EMAIL est l'adresse d'un autre compte.")
            conn.execute("UPDATE users SET email = ? WHERE id = ?", (admin_email, admin["id"]))
    except BaseException:
        conn.execute("ROLLBACK")
        raise
    conn.execute("COMMIT")


def _run_statements(conn: sqlite3.Connection, script: str) -> None:
    """Exécute un script instruction par instruction, dans la transaction déjà ouverte."""
    statement = ""
    for line in script.splitlines(keepends=True):
        statement += line
        if sqlite3.complete_statement(statement):
            conn.execute(statement)
            statement = ""


def open_board(
    database: str | Path,
    *,
    clock: Callable[[], datetime] | None = None,
    admin_email: str | None = None,
) -> Board:
    """Ouvre (et crée au besoin) la base, la met au schéma v4, puis renvoie le tableau.

    `admin_email` (normalisée avant tout accès à la base) est l'adresse du compte administrateur ;
    absente : `admin@kanban.invalid`. Tant que l'administrateur n'a pas d'`uid`, elle remplace son
    adresse à chaque ouverture ; l'adresse d'un autre compte est refusée (`AccountConflict`).

    `":memory:"` donne une base en mémoire ; un fichier passe en mode WAL et son dossier
    parent est créé s'il manque. Une base plus récente que le code lève `SchemaVersionError`.
    """
    email = normalize_email(admin_email if admin_email is not None else _FALLBACK_ADMIN_EMAIL)
    now = (clock or (lambda: datetime.now(UTC)))()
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
        _migrate(conn, version, email, now)
        if admin_email is not None:
            _adopt_admin_email(conn, email)
    except BaseException:
        conn.close()
        raise
    return Board(_SqliteStore(conn), clock)
