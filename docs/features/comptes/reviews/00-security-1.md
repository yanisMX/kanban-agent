# Security review 00, cycle 1

Status: clean

Phase: security-review, ticket 00 (comptes), diff from `2441f48~1` to `HEAD` (9e80f1e)

### What I checked
- **Threat model.** I read the section "Menaces" of `/Users/yanismohamed/dev/kanban-agent/docs/features/comptes/architecture.md`. Ticket 00 crosses two boundaries: F15 (configuration from `ADMIN_EMAIL` and `FIREBASE_PROJECT_ID` into the server) and the widened F6 (migration of the production base). The threats that apply are C23, C24, C25 and C26.
- **Entry points traced in the diff:**
  - **`ADMIN_EMAIL` through `create_app`** (`app/server.py`). The name check in `_REQUIRED` runs first. The value then goes through `http_app.create_kanban_app` to `open_board(admin_email=...)`, then `normalize_email`. Normalisation happens before any database access, so an invalid address leaves the old base intact (tested). From there the address reaches `_seed_accounts` or `_adopt_admin_email`, and every SQL statement takes it as a `?` parameter. The only f-string in SQL is `PRAGMA user_version = {_SCHEMA_VERSION}`, which is a constant.
  - **`ADMIN_EMAIL` in stdio** (`app/kanban/mcp_server.py:60`). No address is passed, so the admin gets the fallback `admin@kanban.invalid` and no address is adopted. This matches open question 2.
  - **`FIREBASE_PROJECT_ID`.** Only its presence is checked. The value is not used until ticket 02.
  - **The existing database file (F6).** A version above 4 is refused before any write. A v0 base that already has tables is refused, as before. Migrating v1, v2 or v3 to v4 happens in one `BEGIN IMMEDIATE` transaction, with the version re-read under the lock, `foreign_key_check` and a full `ROLLBACK`.
- **Mitigations, each with its test:**
  - C23: one transaction and `foreign_key_check`, tested by `test_a_v3_migration_that_breaks_foreign_keys_leaves_the_v3_database_intact`. A future version is refused in `test_kanban_migration.py` ([5, 99]). Every card goes to the admin, tested by `test_an_old_database_opens_in_v4_with_one_admin_and_every_card_owned_by_it`.
  - C24: `ADMIN_EMAIL` is adopted only while the admin has no `uid`, it is ignored after linking, and an address that belongs to another account is refused. The three `test_admin_email_*` tests and `test_an_admin_email_owned_by_another_account_refuses_startup` cover this.
  - C25: `test_an_admin_email_with_an_apostrophe_is_migrated_as_is`.
  - C26: the messages of `ConfigError`, `normalize_email` and `AccountConflict` cite no value. The tests check this with sentinels (`tests/test_server.py:183-191` and the two refusal tests in `tests/test_accounts_migration.py`).
  - The schema constraints behind C8, C14 and C12 are in place and tested: the unique `one_admin` index, `token_sha256` of length 64, and `owner_id NOT NULL REFERENCES users(id)`.
- **Tests, run in the foreground:** `uv run pytest -q tests/test_accounts_migration.py tests/test_kanban_migration.py tests/test_server.py` gave 89 passed. No background task is left running.

## Sécurité
- [minor] [hardening] `app/kanban/accounts.py:22-38`: `normalize_email` accepts non-ASCII characters and lowercases with `str.lower()`. Example: `İ` becomes `i̇`, and lookalike characters are allowed. Nothing exploits this in ticket 00, because the admin address comes from a variable that only repository admins can set. From ticket 03, though, an invitation or a Firebase address will be compared with this normalisation (C4, C5). Suggested fix: restrict the address to printable ASCII, or apply NFKC then `casefold()` on both sides, before ticket 03.
- [minor] [hardening] `app/kanban/sqlite_store.py:500-513`: `_adopt_admin_email` refuses an address that belongs to another account, but it does not look at the `invitations` table. Once invitations exist, setting `ADMIN_EMAIL` to the address of a pending invitation would give the admin role to whoever signs in first with that verified address. The person who sets the variable, who is the admin, would have to make that mistake, so there is no realistic attack today. Suggested fix: also refuse an address that has an invitation, when invitations arrive in the later ticket.

## Open questions
None new. I agree with open question 1 of review 00-1: `create_app` should refuse an invalid `ADMIN_EMAIL` with a message that names the variable.
