# Security review 06, cycle 2

Status: clean

Security review of ticket 06, cycle 2, over the whole ticket diff (4943141~1..HEAD), looking most closely at the changes since 06-security-1 (9f6bca1..HEAD). The blocker from security-1 is fixed. `test_list_runs_on_a_card_of_another_account_is_refused_as_an_unknown_card` in tests/test_kanban_isolation.py covers the ownership check of `Board.list_runs`. I replayed the mutation (removing `_owned` from `list_runs`) in a scratch copy, and all 3 cases fail. I traced every `/api` card route in app/web/api.py:
- `owner=` always comes from the session (`account_of`).
- The `Origin` check runs before the body is read, for POST, PATCH and DELETE. PUT gets 405.
- Identity fields are refused at the top level of the body. Inside `params` they are refused by `extra="forbid"`: probed, 422.
- The body is capped at 256 KiB, and deeply nested JSON now gets 422 and has a test.
- An id of 2**63 or more is a 404, the SQL uses parameters, and unexpected errors give a generic 500.
I ran the tests in the foreground and read the result: 296 passed (`test_api_cards.py`, `test_kanban_isolation.py`, `test_deliverable.py`, `test_api_session.py`, `test_api_admin.py`). No task is still running. I did not rerun the full `make check`; review 06-4 ran it green (1802 passed).

## Sécurité
- [minor] [hardening] app/web/api.py:279 (routes `{card_id:int}`): a card id of more than 4,300 digits (for example `GET /api/cards/` followed by 5,000 nines) makes the Starlette converter `int()` raise `ValueError` during routing, before `_handled`. The answer is a plain-text 500 `Internal Server Error`, outside the error contract (`{"error": "not_found"}` expected). I confirmed it with a probe through `create_app(..., verifier=FakeVerifier)`. Nothing leaks, and the HTTP header limit bounds the cost. Fix: use a `{card_id}` path converter limited to 19 digits, or catch the error in a handler, then answer 404 `not_found`.
- [minor] [hardening] Still open from 06-1, 06-2, 06-security-1, 06-3 and 06-4: in app/kanban/board.py:251, `_owner_id` makes `owner: int | None = None` mean the administrator. This default applies to the human methods of `Board`, including `list_runs`, and to `serve_deliverable` in app/orchestrator/deliverable_http.py. `web.api` always passes `owner=`, and the parameterized test of criterion 14 (A = proche, B = admin) catches a route that leaves it out. The default is still a trap for future routes, and C12 says "aucune méthode humaine sans propriétaire".
- [minor] [hardening] Still open from 06-security-1: app/web/api.py:201, `GET /api/cards/{id}` returns each run whole, including `session_id`. Only the owner can see it.

## Open questions
1. When should the `owner=None` default go away? Recommendation: in the hardening ticket before the final security review, as every earlier review advised. C12 in the threat model is only fully met once it is gone.
2. Should the 5,000-digit id be fixed in this ticket? Recommendation: no. It is minor (no leak, bounded cost). Handle it in the same hardening ticket, with a test through the exposed entry (F-014).
