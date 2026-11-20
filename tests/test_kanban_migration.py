"""Ticket 01 : schéma v2 et migration depuis la v1 (seam 2 : base écrite en SQL brut, puis ouverte)."""

import sqlite3
from pathlib import Path
from typing import Any

import pytest

from app.kanban.errors import CardLocked, SchemaVersionError
from app.kanban.sqlite_store import open_board

# Schéma de l'étape 2 (`user_version = 1`), copié tel quel : la migration part de lui.
V1_SCHEMA = """
CREATE TABLE cards (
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
CREATE TABLE comments (
  id         INTEGER PRIMARY KEY,
  card_id    INTEGER NOT NULL REFERENCES cards(id),
  author     TEXT NOT NULL CHECK (author IN ('user','triage','worker','reviewer')),
  body       TEXT NOT NULL,
  created_at TEXT NOT NULL
);
CREATE TABLE runs (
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
CREATE INDEX comments_by_card ON comments(card_id, id);
CREATE UNIQUE INDEX one_running_run_per_card ON runs(card_id) WHERE status = 'running';
"""

PARAMS_JSON = (
    '{"task_type":"benchmark","subject":"Hébergeurs VPS","goal":"Choisir","audience":"Équipe",'
    '"depth":"in_depth","output_format":"pdf"}'
)
CARD_COLUMNS = (
    "id, role, title, description, status, failed, failure_reason, revision_count, "
    "workflow_override, max_budget_usd, params, created_at, updated_at"
)
COMMENT_COLUMNS = "id, card_id, author, body, created_at"
RUN_COLUMNS = "id, card_id, kind, status, cost_usd, duration_ms, session_id, started_at, ended_at"

# (id, status, failed, failure_reason, revision_count, budget) ; phase attendue après migration.
V1_CARDS: list[tuple[int, str, int, str | None, int, float | None]] = [
    (1, "todo", 0, None, 0, None),
    (2, "in_progress", 0, None, 1, 1.5),
    (3, "needs_info", 0, None, 0, None),
    (4, "in_review", 0, None, 2, 0.25),
    (5, "done", 0, None, 0, None),
    (6, "in_progress", 1, "error", 0, None),
]
EXPECTED_STAGES = {1: None, 2: "triage", 3: None, 4: None, 5: None, 6: "triage"}


def make_v1_database(path: Path, *, version: int = 1) -> None:
    connection = sqlite3.connect(path)
    connection.executescript(V1_SCHEMA)
    for card_id, status, failed, reason, revisions, budget in V1_CARDS:
        connection.execute(
            "INSERT INTO cards VALUES (?, 'report', ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
            (
                card_id,
                f"Carte {card_id}",
                f"Description {card_id}",
                status,
                failed,
                reason,
                revisions,
                "Surcharge" if card_id == 4 else None,
                budget,
                PARAMS_JSON,
                "2026-11-10T08:00:00+00:00",
                "2026-11-11T09:30:00",  # sans fuseau : lue comme UTC
            ),
        )
    comments = [
        (1, 2, "user", "Précision de l'utilisateur", "2026-11-10T09:00:00+00:00"),
        (2, 2, "triage", "Une question ?", "2026-11-10T09:05:00+00:00"),
        (3, 4, "worker", "Rapport livré", "2026-11-11T10:00:00+00:00"),
    ]
    connection.executemany("INSERT INTO comments VALUES (?, ?, ?, ?, ?)", comments)
    runs = [
        (
            1,
            4,
            "work",
            "success",
            0.31,
            42_000,
            "session-abc",
            "2026-11-11T09:00:00+00:00",
            "2026-11-11T09:01:00+00:00",
        ),
        (2, 6, "work", "failed", 0.0, 0, None, "pas une date", None),
        (3, 2, "triage", "running", None, None, None, "2026-11-12T10:00:00", None),
    ]
    connection.executemany("INSERT INTO runs VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)", runs)
    connection.execute(f"PRAGMA user_version = {version}")
    connection.commit()
    connection.close()


def snapshot(path: Path) -> dict[str, list[tuple[Any, ...]]]:
    """Contenu brut des colonnes de la v1, lu en SQL, sans passer par le code testé."""
    connection = sqlite3.connect(path)
    try:
        return {
            "cards": connection.execute(f"SELECT {CARD_COLUMNS} FROM cards ORDER BY id").fetchall(),
            "comments": connection.execute(
                f"SELECT {COMMENT_COLUMNS} FROM comments ORDER BY id"
            ).fetchall(),
            "runs": connection.execute(f"SELECT {RUN_COLUMNS} FROM runs ORDER BY id").fetchall(),
        }
    finally:
        connection.close()


def user_version(path: Path) -> int:
    connection = sqlite3.connect(path)
    try:
        return int(connection.execute("PRAGMA user_version").fetchone()[0])
    finally:
        connection.close()


def open_and_close(path: Path) -> None:
    open_board(path).close()


# --- Migration v1 -> v2 -----------------------------------------------------------------------


def test_a_v1_database_opens_in_v2_with_the_same_content(tmp_path: Path) -> None:
    path = tmp_path / "kanban.db"
    make_v1_database(path)
    before = snapshot(path)

    open_and_close(path)

    assert user_version(path) == 2
    assert snapshot(path) == before
    connection = sqlite3.connect(path)
    assert connection.execute("PRAGMA foreign_key_check").fetchall() == []
    assert connection.execute("PRAGMA integrity_check").fetchone()[0] == "ok"
    connection.close()


def test_migrated_in_progress_cards_get_the_triage_stage(tmp_path: Path) -> None:
    path = tmp_path / "kanban.db"
    make_v1_database(path)

    board = open_board(path)
    cards = {card.id: card for card in board.list_cards("user")}
    board.close()

    assert {card_id: card.stage for card_id, card in cards.items()} == EXPECTED_STAGES
    assert cards[6].failed is True
    assert cards[6].failure_reason == "error"
    assert cards[4].workflow_override == "Surcharge"
    assert cards[2].max_budget_usd == 1.5
    assert cards[2].revision_count == 1
    assert cards[2].params.depth == "in_depth"


@pytest.mark.factory_green_ok(reason="l'index unique d'exécution `running` existe déjà en v1")
def test_a_migrated_running_run_still_locks_its_card(tmp_path: Path) -> None:
    path = tmp_path / "kanban.db"
    make_v1_database(path)

    board = open_board(path)
    try:
        board.start_run("worker", 2, "triage")
    except CardLocked:
        pass
    else:
        raise AssertionError("la carte 2 porte une exécution running : elle doit rester verrouillée")
    finally:
        board.close()


def test_a_migrated_database_keeps_working(tmp_path: Path) -> None:
    path = tmp_path / "kanban.db"
    make_v1_database(path)
    open_and_close(path)

    board = open_board(path)
    moved = board.move_card("user", 3, "in_progress")  # needs_info -> in_progress
    created = board.create_card(
        "user", {"role": "report", "title": "Neuve", "description": "D", "params": _new_params()}
    )
    board.close()

    assert moved.stage == "triage"
    assert created.id == 7
    assert created.stage is None
    assert user_version(path) == 2


def _new_params() -> dict[str, str]:
    return {
        "task_type": "benchmark",
        "subject": "S",
        "goal": "G",
        "audience": "A",
        "depth": "summary",
        "output_format": "md",
    }


def test_reopening_a_v2_database_changes_nothing(tmp_path: Path) -> None:
    path = tmp_path / "kanban.db"
    make_v1_database(path)
    open_and_close(path)
    first = snapshot(path)

    open_and_close(path)

    assert user_version(path) == 2
    assert snapshot(path) == first


# --- Version future ---------------------------------------------------------------------------


@pytest.mark.parametrize("version", [3, 99])
def test_a_future_schema_version_is_refused_without_any_change(tmp_path: Path, version: int) -> None:
    path = tmp_path / "kanban.db"
    make_v1_database(path, version=version)
    before = snapshot(path)

    try:
        open_and_close(path)
    except SchemaVersionError as error:
        message = str(error)
    else:
        raise AssertionError("une base de version future a été ouverte")

    assert str(version) in message
    assert "2" in message
    assert user_version(path) == version
    assert snapshot(path) == before


# --- Base neuve et contrainte de phase --------------------------------------------------------


def test_a_new_database_is_created_in_v2(tmp_path: Path) -> None:
    path = tmp_path / "kanban.db"

    open_and_close(path)

    assert user_version(path) == 2


def insert_card_sql(path: Path, status: str, stage: str | None) -> None:
    connection = sqlite3.connect(path)
    try:
        connection.execute(
            "INSERT INTO cards (role, title, description, status, failed, failure_reason, "
            "revision_count, params, created_at, updated_at, stage) "
            "VALUES ('report', 't', 'd', ?, 0, NULL, 0, ?, "
            "'2026-11-10T08:00:00+00:00', '2026-11-10T08:00:00+00:00', ?)",
            (status, PARAMS_JSON, stage),
        )
        connection.commit()
    finally:
        connection.close()


def refused_by_the_database(path: Path, status: str, stage: str | None) -> bool:
    try:
        insert_card_sql(path, status, stage)
    except sqlite3.IntegrityError:
        return True
    except sqlite3.Error as error:
        raise AssertionError(f"refus d'une autre nature que la contrainte : {error!r}") from error
    return False


def prepare(path: Path, kind: str) -> None:
    if kind == "migrated":
        make_v1_database(path)
    open_and_close(path)


@pytest.mark.parametrize("kind", ["new", "migrated"])
def test_the_database_enforces_stage_if_and_only_if_in_progress(tmp_path: Path, kind: str) -> None:
    path = tmp_path / "kanban.db"
    prepare(path, kind)

    assert refused_by_the_database(path, "in_progress", None)
    assert refused_by_the_database(path, "todo", "triage")
    assert refused_by_the_database(path, "in_review", "work")
    assert refused_by_the_database(path, "in_progress", "autre")
    assert not refused_by_the_database(path, "in_progress", "work")
    assert not refused_by_the_database(path, "todo", None)


def test_the_database_accepts_the_new_run_statuses(tmp_path: Path) -> None:
    path = tmp_path / "kanban.db"
    prepare(path, "migrated")
    connection = sqlite3.connect(path)
    try:
        for status in ("timeout", "cancelled", "rate_limited"):
            connection.execute(
                "INSERT INTO runs (card_id, kind, status, cost_usd, duration_ms, started_at, "
                "budget_usd, cost_estimated, cancel_requested) "
                "VALUES (1, 'work', ?, 0.5, 10, '2026-11-12T10:00:00+00:00', 0.5, 1, 0)",
                (status,),
            )
        connection.execute("UPDATE cards SET failed = 1, failure_reason = 'timeout' WHERE id = 1")
        connection.commit()
    except sqlite3.Error as error:
        raise AssertionError(f"schéma v2 incomplet : {error!r}") from error
    finally:
        connection.close()


@pytest.mark.factory_green_ok(reason="comportement existant : migration déjà transactionnelle (M15)")
def test_a_migration_that_breaks_foreign_keys_is_refused_and_leaves_the_v1_database_intact(
    tmp_path: Path,
) -> None:
    path = tmp_path / "kanban.db"
    make_v1_database(path)
    connection = sqlite3.connect(path)
    connection.execute("PRAGMA foreign_keys = OFF")
    connection.execute(
        "INSERT INTO comments VALUES (99, 404, 'user', 'orpheline', '2026-11-10T09:00:00+00:00')"
    )
    connection.commit()
    connection.close()
    before = snapshot(path)

    try:
        open_and_close(path)
    except sqlite3.IntegrityError:
        pass
    else:
        raise AssertionError("une base v1 avec une ligne orpheline a été migrée")

    assert user_version(path) == 1
    assert snapshot(path) == before
