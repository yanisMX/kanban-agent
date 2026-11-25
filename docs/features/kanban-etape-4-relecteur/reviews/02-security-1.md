# Security review 02, cycle 1

Status: clean

I reviewed ticket 02 (schema v3) for security across `246cf8c~1..HEAD`. I found no blocking issue. The only trust boundary this ticket crosses is F6, the migration of the production database. The single threat it adds is R15 (losing or corrupting the database during the v2 → v3 migration), listed in `/Users/yanismohamed/dev/kanban-agent/docs/features/kanban-etape-4-relecteur/architecture.md`.

In `/Users/yanismohamed/dev/kanban-agent/app/kanban/sqlite_store.py`:
- `_MIGRATE_V1` and `_MIGRATE_V2` are constant scripts. Every new value goes through parameters (`insert_card`, `save_card`). The one f-string, `PRAGMA user_version = {_SCHEMA_VERSION}`, uses a constant. No untrusted input reaches SQL.
- `foreign_keys = OFF` is set outside the transaction. The migration then runs in one `BEGIN IMMEDIATE` and re-reads the version under the lock. A non-empty `foreign_key_check` rolls it back, and `foreign_keys = ON` is restored in the `finally`.
- A database at version 4 or higher is refused before any write, and WAL mode is not switched on for it.
- The schema adds `CHECK (retouch_count >= 0)`, and `review` is accepted only while the card is `in_progress`.

Each R15 control has a test in `/Users/yanismohamed/dev/kanban-agent/tests/test_kanban_migration.py`:
- v2 and v1 migrate without loss: `test_a_v2_database_opens_in_v3_with_the_same_content`, `test_a_v1_database_gets_retouch_count_zero_on_every_card`.
- A failed migration leaves the database as it was: `test_a_migration_that_breaks_foreign_keys_leaves_the_v2_database_intact`, `test_a_v1_migration_that_fails_at_the_end_leaves_the_v1_database_intact`.
- Foreign keys still point at `cards`: `test_a_migration_keeps_foreign_keys_pointing_at_cards`.
- A newer version is refused: `test_a_future_version_over_a_v2_layout_is_refused_without_any_change`, and `test_a_database_from_a_future_schema_refuses_startup` at version 4.

The 42 tests in `test_kanban_migration.py` and `test_server_orchestrator.py` pass, and the working tree is unchanged.

## Sécurité
- [minor] [missing-mitigation] docs/features/kanban-etape-4-relecteur/architecture.md:526 — R15 names "back up `/data/kanban.db` before deploying" as a protection, but no code or deploy step enforces it (`scripts/server-deploy.sh` does not take a backup). The rollback-on-failure tests cover the realistic failures, so this is a manual operating step. Fix: add it to the integration checklist (as for step 3), or later have the deploy hook run `sqlite3 .backup` when `user_version` changes.
- [minor] [hardening] app/kanban/sqlite_store.py:385-390 — the version re-read under the lock is only checked for `== 3` and `in (1, 2)`. If a newer process writes version 4 in between, the code falls through to `_SCHEMA`, fails with "table already exists" and rolls back cleanly instead of raising `SchemaVersionError`. Nothing is lost. Fix: re-check `current > _SCHEMA_VERSION` under the lock and raise `SchemaVersionError`. This gap predates the ticket; the quality review also reported it.
- [minor] [hardening] tests/test_kanban_migration.py — the version re-read under the lock (another process migrating at the same moment) has no test of its own. The code is unchanged since step 3, and with a single server process there is no realistic attack path.

## Open questions
None.
