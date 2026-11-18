Status: clean

## Sécurité
- [minor] [hardening] app/kanban/board.py:206-211: `update_card` clips each unknown field name to 50 characters, but it lists all of them. My probe sent 1,001 unknown keys through `changes` and got a 6,060-character message. That is linear in the input and the server is local stdio, so this is not a realistic denial of service. It does go against the spirit of criterion 2 (at most 10 items listed). Fix: list the first 10 unknown names, then "… N autres omis", as `_describe` does.
- [minor] [cost] app/kanban/board.py:339-344: still open from 02-security-2. A huge integer `cost_usd` (`10**400`) or a `duration_ms` above 2^63 passes validation. It then fails with `OverflowError` in SQLite instead of `InvalidInput`, and the transaction rolls back. `finish_run` is not reachable over MCP today; it will be at stage 3. Fix: check upper bounds before the transaction opens.
- [minor] [hardening] app/kanban/board.py:304, :335, :340, :342, :345: `start_run` (`kind`) and `finish_run` (`status`, `cost_usd`, `duration_ms`) still copy the received value into the message without `_clip`. They are not exposed over MCP today. Fix before stage 3: wrap them in `_clip`.
- [minor] [hardening] app/kanban/sqlite_store.py:115-118: a `started_at` that is not ISO at all still raises `ValueError` at startup (E3, the database file). This is outside criterion 5, and the file is only writable by the local user. Add it to the stage 2 backlog.
- [minor] [hardening] app/kanban/mcp_server.py:96: a badly typed budget is refused by the MCP SDK's Pydantic message, not by the core's `InvalidInput` text. Pydantic shortens the input value itself, so criterion 1 still holds; only the format differs.

## Questions ouvertes
1. Should the stage 3 hardening (upper bounds on cost and duration, `_clip` in `start_run` and `finish_run`, a cap on the list of unknown fields) get its own ticket? Recommended answer: yes, one small ticket in the stage 2/3 backlog. Do not reopen this feature.
