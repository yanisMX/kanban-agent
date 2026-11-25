# Security review 03, cycle 1

Status: clean

I reviewed the security of ticket 03 from c9058f1~1 to HEAD. The only source file changed is `/Users/yanismohamed/dev/kanban-agent/app/kanban/board.py`. Status: clean.

I traced every entry point that reaches the new rules:
- **Entry points:**
  - `move_card` through MCP over HTTP (user token only) and over stdio (`KANBAN_ACTOR`).
  - `finish_run` and `recover_interrupted_runs`. These are only called by the orchestrator and at startup; neither is exposed through MCP.
  - `update_card` and `create_card`, checked so that `retouch_count` cannot be injected.
- **Threats checked (the core side):**
  - **R1:** `done` is refused to every actor except `user`. The check runs before the transaction, so no path skips it.
  - **R2:** the cap of 2 retouches is enforced in the core. Only `move_card` resets `retouch_count`. The orchestrator never calls `move_card`, and the judge has no tools. `retouch_count` is not in `_EDITABLE`, and `create_card` always sets it to 0.
  - **R3:** `satisfied` and `needs_fixes` are reserved to the `reviewer` actor, on a `review` run, with status `success`. The comment is required for `needs_fixes`, and its length is limited.
  - **R12:** a judge failure moves the card to "En revue" without a badge and never to "Terminé". A `rate_limited` run leaves the card where it is.
  - **R13:** a cancellation turns the closing into `cancelled`, with no outcome, no comment and no retouch counted.
  - **R14:** at restart, an interrupted review is closed `failed`, its card moves to "En revue", and the fixed comment is signed `reviewer`.
- **Tests:** each of these rules has a test in `/Users/yanismohamed/dev/kanban-agent/tests/test_kanban_review.py`, by direct call, stdio and HTTP (F-014). The reviewer replayed F-016 mutations on the cap, the `done` check, the reset and the badge. I ran `test_kanban_review.py`, `test_kanban_runs.py` and `test_kanban_stage.py`: 87 passed. The working tree is unchanged.

## Sécurité
- [minor] [hardening] app/kanban/board.py:498-509: `finish_run` without an outcome still lets any actor close a `review` run with a failure status, which moves the card to "En revue" without a badge. This is the same as step 3. There is no realistic attack path, because `finish_run` is not exposed through MCP and only the orchestrator calls it with the profile's actor. Fix if wanted: reserve the closing of a `review` run to `reviewer`. (The review 03-1 already noted this.)
- [minor] [hardening] app/kanban/board.py:333-334: over stdio, any `KANBAN_ACTOR` can reject a card from `in_review` to `in_progress`, which resets `retouch_count` and starts a new paid cycle. R2 accepts this explicitly (same behaviour as `test_kanban_stage.py` in step 3). The daily cap and the limit of 3 rejections (`too_many_rejections`) bound the cost.

## Open questions
None.
