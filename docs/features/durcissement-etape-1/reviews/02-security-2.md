Status: clean

## Sécurité
- [minor] [cost] `app/kanban/board.py:339-343`: in `finish_run`, a very large integer `cost_usd` (`10**400`) or a `duration_ms` above 2^63 passes validation. The SQLite write inside the transaction then raises `OverflowError` instead of `InvalidInput`. The transaction rolls back and nothing is written: my probe could still close the run normally afterwards. `finish_run` is not exposed over MCP, so this cannot be reached today. It becomes reachable at stage 3 (orchestrators). Fix: check upper bounds on cost and duration before the transaction opens.
- [minor] [hardening] `app/kanban/mcp_server.py:96`: the `create_card` tool now rejects a badly typed budget with the SDK's Pydantic message, not the core's `InvalidInput` text. That message includes the input value, but Pydantic shortens it (about 540 characters at most in my probe), so spec criterion 1 still holds. Only the error format differs from the other refusals.
- [minor] [hardening] `app/kanban/model.py:50`: `max_budget_usd` has no upper bound, so `10**300` is accepted as `1e300`. The spec excludes this from scope (a database `CHECK` is deferred to stage 2). I note it only so it is carried forward.

## Questions ouvertes
1. Should the upper bounds on `cost_usd` and `duration_ms` in `finish_run` get their own ticket before stage 3? Recommended answer: yes, a small ticket in the stage 2/3 backlog. Do not reopen ticket 02.
