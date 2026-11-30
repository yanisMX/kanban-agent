# Security review 06, cycle 1

Status: blocking

I resumed after the network cut and finished the security review of the ticket 06 diff (4943141~1..HEAD). There is one blocking finding: no test proves the ownership check in `Board.list_runs`.
- Every `/api` card route takes `owner=` from the session (`account_of`), never from the body. Writes check `Origin` before the cookie and before the body is read. Identity fields are refused before the core. The body limit (256 Kio) holds even without `content-length`. Unexpected errors give a generic 500. The SQL in `runs_of` uses parameters.
- Tests run in the foreground, result read: 267 passed (`tests/test_api_cards.py`, `test_deliverable.py`, `test_api_session.py`, `test_api_admin.py`). I did not rerun the full `make check`; reviews 06-1 and 06-2 ran it green. No task still runs.
- Mutation 1, caught: in a scratch copy (deleted after), I replaced `owner=owner(request)` with `owner=None` in the `/api` deliverable route. 3 tests failed, among them `[proche-admin-deliverable]`.
- Mutation 2, not caught: I removed `_owned(tx, card_id, owner)` from `Board.list_runs`. `tests/test_api_cards.py`, `tests/test_api_session.py` and `tests/test_kanban_isolation.py` stay green: 202 passed. `list_runs` is the only file in the copy that changed.

## Sécurité
- [blocking] [missing-mitigation] [tests] app/kanban/board.py:448 (`Board.list_runs`): no test proves the ownership check. C12 in the threat model says every human method passes through `_owned`, and criterion 14 names "lister les exécutions" as one of the isolation actions. The only HTTP path, `GET /api/cards/{id}`, calls `get_card` first, which refuses the foreign card, so the parameterized isolation test never reaches `list_runs`. Asset at risk: the runs and costs of another account. There is no exploit today, but a future route that calls `list_runs` alone (for example a runs list for the front) would expose them with every test green. Fix in tests-fix: in `tests/test_kanban_isolation.py`, call `board.list_runs("user", <card of B>, owner=<A>)` for each pair (proche/admin, admin/proche, proche/autre). Expect `CardNotFound` with the same message as an unknown id, and replay the mutation above (F-016).
- [minor] [hardening] app/kanban/board.py:251 (`_owner_id`): the human methods, including the new `list_runs`, and `serve_deliverable` still take `owner: int | None = None`, which means the administrator. `web.api` always passes `owner=`, and mutation 1 proves the tests catch an omission on the deliverable route. The default stays a trap for future routes. Remove it in the hardening ticket already planned (architecture, "Ticket 05", items 3 and 5).
- [minor] [hardening] app/web/api.py:201: `GET /api/cards/{id}` returns each run whole, including `session_id` (the Claude SDK session id). Only the owner sees it, and it opens nothing from outside. If the front does not need it, an explicit list of exposed fields would shrink the surface.
- [minor] [hardening] app/web/api.py:93: deeply nested JSON under 256 Kio (for example `[[[[…`) raises `RecursionError`, not `ValueError`. It ends in 500 with an `ERROR` trace instead of 422. The cost stays bounded by the 256 Kio limit, and nothing leaks.

## Open questions
1. Should the `list_runs` test go in the core (`test_kanban_isolation.py`) or through the seam `create_app`? Recommendation: in the core. No route calls `list_runs` alone yet, so the exposed entry cannot reach it (F-014 applies to refusals the adapter can convert, and here the read route is already tested). Add an HTTP case as soon as a route exposes the runs alone.
2. When should the `owner=None` default go away? Recommendation: in the hardening ticket before the final security review, as reviews 06-1 and 06-2 already advised.
