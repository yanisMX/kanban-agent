# Review 01, security cycle 2

Status: clean

## Sécurité
- [minor] [hardening] app/kanban/sqlite_store.py `_migrate`: the code before this ticket runs `PRAGMA user_version = 1` unconditionally when it opens a base. An older server (an old checkout of the stdio server, or a rollback deploy) that opens a v2 base would mark it v1 again. The next start of the new code would then run `_MIGRATE_V1` on v2 data. That would reset `cancel_requested`, `budget_usd` and `cost_estimated`, and put cards in `work` back to `triage` (asset: integrity of `/data/kanban.db`, M12/M15). Today's risk is low: deploys never go back to an older commit than production, and the `stage` CHECK makes the old code fail on the moves that change the phase. Fix, in a later hardening pass: before rebuilding from a v1 marker, check that `cards` has no `stage` column. If it has one, refuse with `SchemaVersionError` or fix only the marker.
- [minor] [integrity] app/kanban/sqlite_store.py:331-335 (already noted in 01-3): the "version 0 with tables" refusal runs before `BEGIN IMMEDIATE`. A second process that creates a brand-new file at the same moment can wrongly refuse to start. The failure is closed (it refuses to start, no data is changed) and a restart fixes it, so there is no integrity risk.

## Open questions
1. Should the old code's "v1 marker on a v2 base" be guarded now? Recommended: no, keep it for the hardening pass after the feature. Deploys never go back to an older commit than production, and the old code cannot change the phase without breaking the database CHECK.
