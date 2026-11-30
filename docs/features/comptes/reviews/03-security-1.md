# Security review 03, cycle 1

Status: clean

I reviewed the security of ticket 03 (sessions) on the diff from `d9b18c0~1` to `HEAD`. I traced every new entry point from the untrusted input to where the code uses it:
- `POST /api/session`: the `Origin` check comes first and the body is read after it. The body is a JSON object of 256 KiB at most, with `id_token` as its only key. Then come the verifier, `sign_in` in a `BEGIN IMMEDIATE` transaction, and a secret from `secrets.token_urlsafe(32)`.
- `DELETE /api/session` and `GET /api/me`: the cookie goes through `SessionGuard`, then `session_account` reads the session by its SHA-256 digest.
- The purge runs in the lifespan.

The threat-model mitigations for this ticket are present and tested in `tests/test_api_session.py`:
- C8: digest only, the secret is searched in the whole database file, 7 d and 30 d expiry, logout.
- C9: a new secret on each login, and a cookie sent with the login is never adopted.
- C10: exact `Origin` (8 bad forms tested), `POST /api/session` included, checked before the token is read, and every write is refused without `DOMAIN`.
- C11: a Bearer token on `/api` gets 401, and a cookie on `/mcp` and on `/cards/{id}/deliverable` gets 401.
- C4: an unverified address gets 401 with nothing written.
- C26: the token is not in the logs and a 500 has no detail.
- C7 only partly applies here. The invitation and disabled-account cases come with ticket 04.

The SQL is parameterized everywhere, and the router and the guard read the same decoded `scope["path"]`. A refused login writes nothing, because `AccessDenied` is raised inside the transaction, which then rolls back. I ran `tests/test_api_session.py`, `test_kanban_guard.py`, `test_server.py` and `test_startup.py` in the foreground: 146 passed. I found no blocking defect.

## Sécurité
- [minor] [hardening] app/kanban/accounts.py:36 (`normalize_email`, used by `sign_in` to link the administrator by address): `str.lower()` folds some non-ASCII letters into ASCII ones. I checked it: `normalize_email('Kate@example.com')` returns `'kate@example.com'` (Kelvin sign). A Firebase address made with these letters could therefore look like `ADMIN_EMAIL`, or later like an invitation (ticket 04). I see no realistic attack today, because `email_verified` requires the attacker to receive mail at the real domain. Fix: refuse non-ASCII addresses, or refuse an address when `value.lower()` differs from its ASCII form. Add one test at the route.
- [minor] [hardening] app/kanban/sqlite_store.py `insert_session`: the number of sessions per account has no limit. Each valid login adds a row, which only expiry or the purge removes. This is bounded by the need for a valid Firebase token. An account cap (for example, delete the oldest sessions beyond 20) would limit the growth of the database.

## Open questions
None
