# Security review 04, cycle 1

Status: clean

I found no blocking security defect in ticket 04. I read the whole ticket diff `a9fe9a0~1..HEAD`: `app/kanban/accounts.py`, `board.py`, `errors.py`, `model.py`, `sqlite_store.py`, `app/web/api.py` and `tests/test_api_admin.py`. I traced every new entry point from the untrusted input to where the code uses it:

- **The invitation branch of `POST /api/session`.** The `Origin` check comes first, then the 256 KiB body, then the verifier.
  - `sign_in` runs in a `BEGIN IMMEDIATE` transaction. It checks `email_verified` before any rule. A known `uid` decides first. Only an address with no account and an unconsumed invitation creates a `member`, and the invitation is consumed in the same transaction.
  - "Same address, other `uid`" lands on the linked account and gets `AccessDenied`.
  - Every refusal is raised inside the transaction, so nothing is written.
  - Two logins at the same moment on one invitation are serialized by `BEGIN IMMEDIATE`. The `UNIQUE` constraints on `users.email`, `users.uid` and `invitations.email` back this up.
- **The 7 `/api/admin/*` routes.** `SessionGuard` checks the exact `Origin` on POST, PATCH and DELETE, then the cookie.
  - `caller()` takes the identity from the session only, never from the body or the path.
  - `_require_admin` reads the role and status again from the database at every call, in the same transaction as the action, on all 7 core methods.
  - The path ids go through Starlette's `int` converter (digits only) and are bounded to `0 < id < 2**63` in `get_account` and `get_invitation`.
  - `_read_object` caps the body and refuses identity fields and unknown keys. `update_account` checks the allowed keys a second time, so `role` cannot be changed.
- **Disabling an account.** `delete_sessions_of` runs in the same transaction, and `session_account` also refuses any non-active account. That is two controls. Disabling yourself gets 409.
- **SQL.** Every new query is parameterized. No address or value reaches the SQL text.
- **Caps.** The value must be an `int` or `float`, not a `bool`, and between 0 and 1 000. The huge-integer case gives 422; review 04-2 proved this by mutation.
- **Error messages.** None of them quotes the address or a secret. Admin responses leave out the `uid`.

These threat-model mitigations are present and tested in `/Users/yanismohamed/dev/kanban-agent/tests/test_api_admin.py`:
- C5: same `uid`, other address; and same address, other `uid`.
- C6: login without an invitation creates nothing; a disabled account creates no row and no session.
- C7: every login refusal has the same body.
- C8 and C12: disabling cuts the sessions at the next request; reactivating does not bring back the old sessions.
- C14: a `member` gets 403 on all 7 routes (parametrized), and nothing is changed.
- C16: the administrator cannot disable his own account.
- C19: the caps are validated, including the huge-integer cases.

C10 (`Origin`) is enforced by `SessionGuard` for every write under `/api`, and ticket 03 tested it.

I ran `tests/test_api_admin.py`, `test_api_session.py`, `test_server.py` and `test_kanban_guard.py` in the foreground: 206 passed.

## Sécurité
- [minor] [hardening] app/kanban/accounts.py:45 (`normalize_email`, now also used to match an invitation in `sign_in` and to create one in `invite`): `str.lower()` folds some non-ASCII letters into ASCII ones. For example, the Kelvin sign in `Kate@…` becomes `kate@…`. Review 03-security-1 already found this. Ticket 04 makes it reachable: a verified Firebase address written with these letters would consume the invitation of the ASCII address, and the asset at risk is the invitation and so the creation of a `member`. It stays minor because there is no realistic path: the attacker would need a verified mailbox at that Unicode address on the invitee's domain. Fix: refuse an address that is not ASCII (or whose lowercased form differs from its ASCII form), and add one test at `POST /api/session` and one at `POST /api/admin/invitations`.
- [minor] [hardening] app/web/api.py `update_user`, `create_invitation`, `update_settings`: the body is read and validated (`_read_object`, `normalize_email`) before `AdminOnly`. A `member` with a bad body gets 422 instead of 403. Nothing is changed and nothing leaks: the 409 "already invited or linked" comes only after the role check, so a `member` cannot list addresses. This was already noted in reviews 04-1 and 04-2.

## Open questions
1. When should non-ASCII addresses be refused in `normalize_email`? Recommended answer: before any proche is invited, so in this feature, for example in ticket 06 or 12. It is a small change with one test per entry point, and it closes the only path from one address to another.
