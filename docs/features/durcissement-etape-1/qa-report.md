Status: pass

All 6 acceptance criteria pass, observed through Board and create_server calls. `make check` is green: gitleaks found no leaks and 249 tests passed. Working tree is unchanged. The minor findings from final-security.md remain open and do not block acceptance.

## Per criterion (evidence from probes run in the scratchpad)
1. pass. An unknown field name of 200 "x" gives `Champ non modifiable ou inconnu : xxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxx…` (50 characters then "…"). A `status` filter of 200 "y" gives `'yyyy…(50)…'`. Validation error paths go through `_clip` in `_describe`.
2. pass. `create_card` with 30 unknown keys gives a message with 10 errors, followed by "… N autres erreurs omises".
3. pass. `max_budget_usd` of `True`, `False` and `"2"` gives `InvalidInput` ("Input should be a valid number") on both `create_card` and `update_card`. The integer `2` is accepted on both.
4. pass. `finish_run` gives `InvalidInput` for these cases:
   - `cost_usd=True`
   - `duration_ms=1.5`
   - `duration_ms=True`
   - `session_id` of 201 characters (a non-string `session_id` is also refused)

   After each refusal the run is still `running` and the card is not failed, so nothing was written. A `session_id` of exactly 200 characters is accepted.
5. pass. I set `started_at='2020-01-01T10:00:00'` (no timezone) on a running run in a file database. `create_server(...)` started without error. The card then had `failed=True` and `failure_reason='interrupted'`. Calling `recover_interrupted_runs` directly returned a run with status `failed`.
6. pass. `make check` ran 249 tests, all passing.

## Findings (minor, not blocking; they repeat final-security.md)
- [minor] [hardening] `update_card` lists every unknown field name, clipped to 50 characters each but with no cap of 10 on the list (board.py:206-211).
- [minor] [hardening] `finish_run` does not check upper bounds on cost and duration, so a huge cost or duration would fail with an overflow in SQLite. `start_run` and `finish_run` also copy `kind`/`status` into messages without `_clip`. `finish_run` is not exposed over MCP yet.
- [minor] [hardening] A `started_at` that is not ISO at all still raises `ValueError` at startup. This is outside criterion 5.
- [minor] [format] A badly typed budget sent over MCP is refused by the SDK's Pydantic message instead of the core's `InvalidInput` text.

## Open questions
1. Should the stage 2/3 hardening (upper bounds, `_clip` in `start_run`/`finish_run`, a cap on the unknown-field list) get its own backlog ticket? Recommended answer: yes, one small ticket, and do not reopen this feature.
