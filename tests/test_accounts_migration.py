"""Ticket 00 des comptes : schéma v4 et compte administrateur (seams 5 et 1).

Bases v1, v2 et v3 écrites en SQL brut, ouvertes par `open_board` ou `create_app`, puis lues en SQL.
Aucun test ne passe un argument nouveau à `open_board` : l'adresse de l'administrateur arrive par
`create_app` (variable `ADMIN_EMAIL`), comme en production.
"""

from __future__ import annotations

import sqlite3
from collections.abc import Callable
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import pytest
from orchestrator_fakes import FakeRunner
from starlette.testclient import TestClient
from test_kanban_migration import (
    PARAMS_JSON,
    V1_CARDS,
    V2_CARDS,
    V2_SCHEMA,
    make_v1_database,
    make_v2_database,
    snapshot,
    snapshot_v2,
    user_version,
)

from app.kanban.sqlite_store import open_board
from app.server import create_app

FALLBACK_EMAIL = "admin@kanban.invalid"
PUBLIC_HOST = "2-29-182-174.sslip.io"
TOKEN = "u" * 16 + "-user-token-" + "1" * 16
NEW_PARAMS: dict[str, str] = {
    "task_type": "benchmark",
    "subject": "S",
    "goal": "G",
    "audience": "A",
    "depth": "summary",
    "output_format": "md",
}

# --- Base v3 écrite en SQL brut ----------------------------------------------------------------

V3_SCHEMA = V2_SCHEMA.replace(
    "stage             TEXT CHECK (stage IN ('triage','work')),",
    "stage             TEXT CHECK (stage IN ('triage','work','review')),\n"
    "  retouch_count     INTEGER NOT NULL DEFAULT 0 CHECK (retouch_count >= 0),",
)
assert V3_SCHEMA != V2_SCHEMA

V3_CARD_COLUMNS = (
    "id, role, title, description, status, failed, failure_reason, revision_count, "
    "workflow_override, max_budget_usd, params, created_at, updated_at, stage, retouch_count"
)
# (id, status, stage, failed, failure_reason, retouch_count)
V3_CARDS: list[tuple[int, str, str | None, int, str | None, int]] = [
    (1, "todo", None, 0, None, 0),
    (2, "in_progress", "work", 0, None, 1),
    (3, "in_progress", "review", 0, None, 2),
    (4, "in_review", None, 0, None, 0),
    (5, "done", None, 0, None, 0),
    (6, "todo", None, 1, "too_many_rejections", 0),
]
RUN_FIELDS = "id, card_id, kind, status, cost_usd, duration_ms, session_id, started_at, ended_at"
V3_COMMENTS = [
    (1, 2, "user", "Précision", "2026-11-10T09:00:00+00:00"),
    (2, 4, "worker", "Rapport livré", "2026-11-11T10:00:00+00:00"),
    (3, 4, "reviewer", "Relu", "2026-11-11T10:30:00+00:00"),
]
V3_RUNS = [
    (
        1,
        4,
        "work",
        "success",
        0.31,
        42_000,
        "s-1",
        "2026-11-11T09:00:00+00:00",
        "2026-11-11T09:01:00+00:00",
    ),
    (2, 6, "work", "failed", 0.0, 0, None, "2026-11-12T09:00:00+00:00", "2026-11-12T09:00:01+00:00"),
]


def make_v3_database(path: Path) -> None:
    connection = sqlite3.connect(path)
    connection.executescript(V3_SCHEMA)
    for card_id, status, stage, failed, reason, retouches in V3_CARDS:
        connection.execute(
            f"INSERT INTO cards ({V3_CARD_COLUMNS}) "
            "VALUES (?, 'report', ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
            (
                card_id,
                f"Carte {card_id}",
                f"Description {card_id}",
                status,
                failed,
                reason,
                0,
                None,
                None,
                PARAMS_JSON,
                "2026-11-10T08:00:00+00:00",
                "2026-11-11T09:30:00+00:00",
                stage,
                retouches,
            ),
        )
    connection.executemany("INSERT INTO comments VALUES (?, ?, ?, ?, ?)", V3_COMMENTS)
    connection.executemany(
        f"INSERT INTO runs ({RUN_FIELDS}) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)",
        V3_RUNS,
    )
    connection.execute("PRAGMA user_version = 3")
    connection.commit()
    connection.close()


def snapshot_v3(path: Path) -> dict[str, list[tuple[Any, ...]]]:
    connection = sqlite3.connect(path)
    try:
        return {
            "cards": connection.execute(f"SELECT {V3_CARD_COLUMNS} FROM cards ORDER BY id").fetchall(),
            "comments": connection.execute("SELECT * FROM comments ORDER BY id").fetchall(),
            "runs": connection.execute(f"SELECT {RUN_FIELDS} FROM runs ORDER BY id").fetchall(),
        }
    finally:
        connection.close()


# kind -> (fabrique de base, nombre de cartes, instantané qui ne lit que les colonnes d'avant)
KINDS: dict[
    str, tuple[Callable[[Path], None], int, Callable[[Path], dict[str, list[tuple[Any, ...]]]]]
] = {
    "v1": (make_v1_database, len(V1_CARDS), snapshot),
    "v2": (make_v2_database, len(V2_CARDS), snapshot_v2),
    "v3": (make_v3_database, len(V3_CARDS), snapshot_v3),
}

# --- Aides -------------------------------------------------------------------------------------


def query(path: Path, sql: str, params: tuple[Any, ...] = ()) -> list[tuple[Any, ...]]:
    """Lecture SQL brute ; un schéma incomplet devient un échec sur assertion (F-015)."""
    connection = sqlite3.connect(path)
    try:
        try:
            return connection.execute(sql, params).fetchall()
        except sqlite3.Error as error:
            raise AssertionError(f"schéma v4 incomplet : {error!r}") from error
    finally:
        connection.close()


def write(path: Path, sql: str) -> None:
    """Écriture SQL brute ; un schéma incomplet devient un échec sur assertion (F-015)."""
    connection = sqlite3.connect(path)
    try:
        try:
            connection.execute(sql)
            connection.commit()
        except sqlite3.Error as error:
            raise AssertionError(f"schéma v4 incomplet : {error!r}") from error
    finally:
        connection.close()


def admin_rows(path: Path) -> list[tuple[Any, ...]]:
    return query(
        path,
        "SELECT id, uid, email, role, status, daily_budget_usd FROM users WHERE role = 'admin'",
    )


def open_and_close(path: Path) -> None:
    open_board(path).close()


def server_env(tmp_path: Path, **changes: str) -> dict[str, str]:
    return {
        "KANBAN_TOKEN_USER": TOKEN,
        "KANBAN_DB": str(tmp_path / "kanban.db"),
        "DOMAIN": PUBLIC_HOST,
        "WORK_ROOT": str(tmp_path / "work"),
        "ADMIN_EMAIL": "admin@example.org",
        "FIREBASE_PROJECT_ID": "kanban-test",
        "FIREBASE_API_KEY": "cle-firebase-de-test",
        **changes,
    }


def start_and_stop(env: dict[str, str]) -> None:
    """Démarre `create_app` (migration comprise) puis l'arrête."""
    with TestClient(create_app(env, runner=FakeRunner())):
        pass


def refused_to_start(env: dict[str, str]) -> str | None:
    """Message du refus de démarrer, ou `None` si le serveur a démarré."""
    try:
        start_and_stop(env)
    except Exception as error:  # noqa: BLE001
        return str(error)
    return None


# --- Migration vers la v4 (critère 16) ---------------------------------------------------------


@pytest.mark.parametrize("kind", KINDS)
def test_an_old_database_opens_in_v4_with_one_admin_and_every_card_owned_by_it(
    tmp_path: Path, kind: str
) -> None:
    make, card_count, _snapshot = KINDS[kind]
    path = tmp_path / "kanban.db"
    make(path)

    open_and_close(path)

    assert user_version(path) == 4
    admins = admin_rows(path)
    assert len(admins) == 1
    admin_id, uid, email, role, status, budget = admins[0]
    assert (uid, email, role, status, budget) == (None, FALLBACK_EMAIL, "admin", "active", 3.0)
    owners = query(path, "SELECT owner_id FROM cards ORDER BY id")
    assert owners == [(admin_id,)] * card_count
    assert query(path, "SELECT COUNT(*) FROM users") == [(1,)]


@pytest.mark.parametrize("kind", KINDS)
def test_the_migration_keeps_cards_comments_and_runs_unchanged(tmp_path: Path, kind: str) -> None:
    make, _count, take = KINDS[kind]
    path = tmp_path / "kanban.db"
    make(path)
    before = take(path)

    open_and_close(path)

    assert user_version(path) == 4  # sans la migration, la comparaison ci-dessous serait vide de sens
    assert take(path) == before
    connection = sqlite3.connect(path)
    try:
        assert connection.execute("PRAGMA foreign_key_check").fetchall() == []
        assert connection.execute("PRAGMA integrity_check").fetchone()[0] == "ok"
    finally:
        connection.close()


@pytest.mark.parametrize("kind", KINDS)
def test_the_migration_sets_the_api_key_budget_to_five_dollars(tmp_path: Path, kind: str) -> None:
    make, _count, _snapshot = KINDS[kind]
    path = tmp_path / "kanban.db"
    make(path)

    open_and_close(path)

    assert query(path, "SELECT id, api_key_daily_budget_usd FROM settings") == [(1, 5.0)]
    for table in ("invitations", "sessions"):
        assert query(path, f"SELECT COUNT(*) FROM {table}") == [(0,)]


@pytest.mark.factory_green_ok(reason="ajout mécanique de owner=, attente inchangée")
@pytest.mark.parametrize("kind", KINDS)
def test_migrated_cards_are_not_deleted_and_are_listed_through_the_board(
    tmp_path: Path, kind: str
) -> None:
    make, card_count, _snapshot = KINDS[kind]
    path = tmp_path / "kanban.db"
    make(path)
    open_and_close(path)

    assert query(path, "SELECT COUNT(*) FROM cards WHERE deleted_at IS NULL") == [(card_count,)]
    board = open_board(path)
    try:
        assert len(board.list_cards("user", owner=board.accounts.admin().id)) == card_count
    finally:
        board.close()


def test_a_new_database_is_created_in_v4_with_its_admin_and_settings(tmp_path: Path) -> None:
    path = tmp_path / "kanban.db"

    open_and_close(path)

    assert user_version(path) == 4
    assert [row[1:] for row in admin_rows(path)] == [(None, FALLBACK_EMAIL, "admin", "active", 3.0)]
    assert query(path, "SELECT id, api_key_daily_budget_usd FROM settings") == [(1, 5.0)]
    assert query(path, "SELECT COUNT(*) FROM cards") == [(0,)]


def test_reopening_a_v4_database_changes_nothing(tmp_path: Path) -> None:
    path = tmp_path / "kanban.db"
    make_v3_database(path)
    open_and_close(path)
    first = (admin_rows(path), query(path, "SELECT * FROM cards ORDER BY id"))

    open_and_close(path)

    assert user_version(path) == 4
    assert (admin_rows(path), query(path, "SELECT * FROM cards ORDER BY id")) == first


def test_the_admin_creation_date_comes_from_the_board_clock(tmp_path: Path) -> None:
    path = tmp_path / "kanban.db"
    make_v3_database(path)
    at = datetime(2031, 3, 4, 10, 0, 0, tzinfo=UTC)

    open_board(path, clock=lambda: at).close()

    rows = query(path, "SELECT created_at, last_login_at FROM users WHERE role = 'admin'")
    assert len(rows) == 1
    assert datetime.fromisoformat(rows[0][0]) == at
    assert rows[0][1] is None


# --- Migration atomique ------------------------------------------------------------------------


def test_a_v3_migration_that_breaks_foreign_keys_leaves_the_v3_database_intact(tmp_path: Path) -> None:
    path = tmp_path / "kanban.db"
    make_v3_database(path)
    connection = sqlite3.connect(path)
    connection.execute("PRAGMA foreign_keys = OFF")
    connection.execute(
        "INSERT INTO comments VALUES (99, 404, 'user', 'orpheline', '2026-11-10T09:00:00+00:00')"
    )
    connection.commit()
    connection.close()
    before = snapshot_v3(path)

    try:
        open_and_close(path)
    except sqlite3.IntegrityError:
        pass
    else:
        raise AssertionError("une base v3 avec une ligne orpheline a été migrée")

    assert user_version(path) == 3
    assert snapshot_v3(path) == before
    tables = {row[0] for row in query(path, "SELECT name FROM sqlite_master WHERE type = 'table'")}
    assert not {"users", "invitations", "sessions", "settings"} & tables
    assert not any(name.startswith("cards_") for name in tables)


@pytest.mark.parametrize("kind", KINDS)
def test_an_invalid_admin_email_refuses_startup_and_leaves_the_old_database_intact(
    tmp_path: Path, kind: str
) -> None:
    make, _count, take = KINDS[kind]
    path = tmp_path / "kanban.db"
    make(path)
    before = take(path)
    version = user_version(path)

    message = refused_to_start(server_env(tmp_path, ADMIN_EMAIL="pas une adresse"))

    assert message is not None, "une adresse d'administrateur invalide a été acceptée"
    assert "pas une adresse" not in message
    assert user_version(path) == version
    assert take(path) == before
    tables = {row[0] for row in query(path, "SELECT name FROM sqlite_master WHERE type = 'table'")}
    assert "users" not in tables


# --- ADMIN_EMAIL (par create_app) --------------------------------------------------------------


@pytest.mark.parametrize("kind", KINDS)
def test_create_app_creates_the_admin_from_the_normalized_admin_email(tmp_path: Path, kind: str) -> None:
    make, card_count, _snapshot = KINDS[kind]
    path = tmp_path / "kanban.db"
    make(path)

    start_and_stop(server_env(tmp_path, ADMIN_EMAIL="  Admin@Example.ORG "))

    admins = admin_rows(path)
    assert [row[1:] for row in admins] == [(None, "admin@example.org", "admin", "active", 3.0)]
    assert query(path, "SELECT owner_id FROM cards ORDER BY id") == [(admins[0][0],)] * card_count


def test_an_admin_email_with_an_apostrophe_is_migrated_as_is(tmp_path: Path) -> None:
    path = tmp_path / "kanban.db"
    make_v3_database(path)

    start_and_stop(server_env(tmp_path, ADMIN_EMAIL="o'neil@example.org"))

    assert [row[2] for row in admin_rows(path)] == ["o'neil@example.org"]
    assert query(path, "SELECT COUNT(*) FROM cards") == [(len(V3_CARDS),)]


def test_admin_email_replaces_the_fallback_while_the_admin_is_not_linked(tmp_path: Path) -> None:
    path = tmp_path / "kanban.db"
    make_v3_database(path)
    open_and_close(path)  # sans ADMIN_EMAIL : adresse de remplacement
    before = admin_rows(path)
    assert [row[2] for row in before] == [FALLBACK_EMAIL]

    start_and_stop(server_env(tmp_path, ADMIN_EMAIL="vraie@example.org"))

    after = admin_rows(path)
    assert [(row[0], row[1], row[2]) for row in after] == [(before[0][0], None, "vraie@example.org")]
    assert query(path, "SELECT COUNT(*) FROM users") == [(1,)]
    assert query(path, "SELECT owner_id FROM cards ORDER BY id") == [(before[0][0],)] * len(V3_CARDS)


def test_admin_email_is_ignored_once_the_admin_is_linked_to_an_uid(tmp_path: Path) -> None:
    path = tmp_path / "kanban.db"
    make_v3_database(path)
    open_and_close(path)
    write(path, "UPDATE users SET uid = 'uid-admin' WHERE role = 'admin'")

    start_and_stop(server_env(tmp_path, ADMIN_EMAIL="autre@example.org"))

    assert [(row[1], row[2]) for row in admin_rows(path)] == [("uid-admin", FALLBACK_EMAIL)]


def test_an_admin_email_owned_by_another_account_refuses_startup(tmp_path: Path) -> None:
    path = tmp_path / "kanban.db"
    make_v3_database(path)
    open_and_close(path)
    write(
        path,
        "INSERT INTO users (uid, email, role, status, daily_budget_usd, created_at) "
        "VALUES ('uid-proche', 'proche@example.org', 'member', 'active', 1.0, "
        "'2026-11-27T10:00:00+00:00')",
    )

    message = refused_to_start(server_env(tmp_path, ADMIN_EMAIL="proche@example.org"))

    assert message is not None, "l'adresse d'un autre compte a été donnée à l'administrateur"
    assert "proche@example.org" not in message
    assert [row[2] for row in admin_rows(path)] == [FALLBACK_EMAIL]


# --- Tableau et compte administrateur ----------------------------------------------------------


def test_the_board_gives_access_to_the_admin_account(tmp_path: Path) -> None:
    path = tmp_path / "kanban.db"
    make_v3_database(path)
    board = open_board(path)
    try:
        admin = board.accounts.admin()
        expected = admin_rows(path)[0]
    finally:
        board.close()

    assert (admin.id, admin.uid, admin.email, admin.role) == (
        expected[0],
        None,
        FALLBACK_EMAIL,
        "admin",
    )


def test_an_in_memory_board_has_its_admin_account() -> None:
    board = open_board(":memory:")
    try:
        admin = board.accounts.admin()
    finally:
        board.close()

    assert (admin.email, admin.role, admin.status) == (FALLBACK_EMAIL, "admin", "active")
    assert admin.daily_budget_usd == 3.0


@pytest.mark.factory_green_ok(reason="ajout mécanique de owner=, attente inchangée")
def test_a_created_card_is_attached_to_the_admin(tmp_path: Path) -> None:
    path = tmp_path / "kanban.db"
    board = open_board(path)
    try:
        card = board.create_card(
            "user",
            {"role": "report", "title": "Neuve", "description": "D", "params": NEW_PARAMS},
            owner=board.accounts.admin().id,
        )
    finally:
        board.close()

    admin_id = admin_rows(path)[0][0]
    assert query(path, "SELECT owner_id, deleted_at FROM cards WHERE id = ?", (card.id,)) == [
        (admin_id, None)
    ]


# --- Contraintes du schéma v4 ------------------------------------------------------------------

USER_INSERT = (
    "INSERT INTO users (uid, email, role, status, daily_budget_usd, created_at) "
    "VALUES (?, ?, ?, ?, ?, '2026-11-27T10:00:00+00:00')"
)


def refused(path: Path, sql: str, params: tuple[Any, ...] = ()) -> bool:
    """Vrai si la base refuse l'écriture par une contrainte ; schéma absent : échec sur assertion."""
    connection = sqlite3.connect(path)
    connection.execute("PRAGMA foreign_keys = ON")
    try:
        connection.execute(sql, params)
        connection.commit()
    except sqlite3.IntegrityError:
        return True
    except sqlite3.Error as error:
        raise AssertionError(f"schéma v4 incomplet : {error!r}") from error
    finally:
        connection.close()
    return False


def test_the_schema_allows_one_admin_only_and_unique_addresses_and_uids(tmp_path: Path) -> None:
    path = tmp_path / "kanban.db"
    open_and_close(path)

    assert refused(path, USER_INSERT, ("u-2", "autre@example.org", "admin", "active", 3.0))
    assert not refused(path, USER_INSERT, ("u-3", "proche@example.org", "member", "active", 1.0))
    assert refused(path, USER_INSERT, ("u-4", "proche@example.org", "member", "active", 1.0))
    assert refused(path, USER_INSERT, ("u-3", "encore@example.org", "member", "active", 1.0))


@pytest.mark.parametrize(
    "values",
    [
        ("u-x", "x@example.org", "root", "active", 1.0),
        ("u-x", "x@example.org", "member", "banned", 1.0),
        ("u-x", "x@example.org", "member", "active", -0.01),
        ("", "x@example.org", "member", "active", 1.0),
        ("u" * 129, "x@example.org", "member", "active", 1.0),
    ],
)
def test_the_schema_refuses_a_bad_role_status_budget_or_uid(
    tmp_path: Path, values: tuple[Any, ...]
) -> None:
    path = tmp_path / "kanban.db"
    open_and_close(path)

    assert refused(path, USER_INSERT, values)


def test_the_schema_requires_an_owner_that_exists_on_every_card(tmp_path: Path) -> None:
    path = tmp_path / "kanban.db"
    open_and_close(path)
    insert = (
        "INSERT INTO cards (role, title, description, status, failed, failure_reason, revision_count, "
        "params, created_at, updated_at, owner_id) VALUES ('report', 't', 'd', 'todo', 0, NULL, 0, ?, "
        "'2026-11-10T08:00:00+00:00', '2026-11-10T08:00:00+00:00', ?)"
    )

    assert refused(path, insert, (PARAMS_JSON, None))
    assert refused(path, insert, (PARAMS_JSON, 9999))
    assert not refused(path, insert, (PARAMS_JSON, admin_rows(path)[0][0]))


def test_the_schema_keeps_only_a_sha256_sized_session_key_and_one_settings_row(tmp_path: Path) -> None:
    path = tmp_path / "kanban.db"
    open_and_close(path)
    admin_id = admin_rows(path)[0][0]
    session = (
        "INSERT INTO sessions (token_sha256, user_id, created_at, last_seen_at) "
        "VALUES (?, ?, '2026-11-27T10:00:00+00:00', '2026-11-27T10:00:00+00:00')"
    )

    assert refused(path, session, ("a" * 63, admin_id))
    assert refused(path, session, ("a" * 64, 9999))
    assert not refused(path, session, ("a" * 64, admin_id))
    assert refused(path, "INSERT INTO settings (id, api_key_daily_budget_usd) VALUES (2, 1.0)")
    assert refused(path, "UPDATE settings SET api_key_daily_budget_usd = -1")


def test_the_schema_has_invitations_with_a_unique_address(tmp_path: Path) -> None:
    path = tmp_path / "kanban.db"
    open_and_close(path)
    admin_id = admin_rows(path)[0][0]
    invitation = (
        "INSERT INTO invitations (email, invited_by, created_at) "
        "VALUES (?, ?, '2026-11-27T10:00:00+00:00')"
    )

    assert not refused(path, invitation, ("invite@example.org", admin_id))
    assert refused(path, invitation, ("invite@example.org", admin_id))
    assert refused(path, invitation, ("autre@example.org", 9999))
