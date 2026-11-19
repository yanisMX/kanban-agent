# Review 01, security cycle 1

Status: blocking

## Sécurité
- [blocking] [missing-mitigation] [tests] tests/test_kanban_migration.py: threat M15 (F6, asset: integrity of `/data/kanban.db`) relies on "transaction unique, `foreign_key_check`, interrupted migration leaves the base in v1" (feature architecture, `sqlite_store` section and threat table). No test proves the rollback. Fix: add a seam-2 test that writes a v1 base with an orphan row (comment or run on a missing card, inserted with `foreign_keys = OFF`), opens it with `open_board` and expects a refusal. The test must then check that `user_version` is still 1 and that `snapshot(path)` is unchanged. I checked that the current code passes this scenario.
- [minor] [integrity] app/kanban/sqlite_store.py `open_board`/`_migrate`: `user_version` is read before `BEGIN IMMEDIATE` and not read again inside it. Two processes opening the same v1 file at once could run `_MIGRATE_V1` twice. The second run would reset `stage`, `budget_usd`, `cost_estimated` and `cancel_requested`. This is unlikely in this deployment (only one HTTP process migrates on the server, and stdio uses another file on the Mac), and it was already noted in review 01-1. Fix: read `PRAGMA user_version` again after `BEGIN IMMEDIATE`.
- [minor] [hardening] app/kanban/sqlite_store.py `_migrate`: a bare `ROLLBACK` in `except BaseException` raises "no transaction is active" if SQLite has already rolled back on its own (full disk, I/O error). That second error would hide the original cause in the logs. Fix: check `conn.in_transaction` before `ROLLBACK`, or wrap it in its own `try`.
- [minor] [hardening] app/kanban/sqlite_store.py `_migrate`: the choice between "create v2" and "migrate v1" depends on whether any table exists, not on the version. A version-0 file with unrelated tables fails with an unclear `OperationalError`, though nothing is changed. Fix: branch on `version == 1` and refuse a version-0 base that has tables, with a clear message.

## Open questions
1. Should the M15 rollback test be required now (blocking, via `tests-fix`) or after the factory, as for the other residual points? Recommended: now. It costs one test, and it guards the only protection against corrupting the production base during the first migration of the project.
2. Should the version be read again inside `BEGIN IMMEDIATE` in this ticket? Recommended: in a later hardening pass. In production one process migrates, and the backup is taken just before (question 9).
