Status: clean

## Sécurité
- [minor] [hardening] `/Users/macdeisra/dev/kanban-agent/app/kanban/board.py:303`, `:334-342`: `start_run` (`kind`) and `finish_run` (`status`, `cost_usd`, `duration_ms`) still copy the received value into `InvalidInput` unclipped. Neither method is exposed over MCP, so no one can reach this today. It becomes an entry point with the step-3 orchestrators. Fix: wrap these values in `_clip` in ticket 02, which already changes `finish_run`.
- [minor] [hardening] `/Users/macdeisra/dev/kanban-agent/app/kanban/board.py:139`: `UnknownActor` copies `KANBAN_ACTOR` in full. The value comes from the environment set at startup, which is trusted, so there is no realistic attack path. Fix (for consistency with M9): `_clip(value)!r`.
- [minor] [hardening] `/Users/macdeisra/dev/kanban-agent/app/kanban/board.py:98`: `_clip(value)!r` clips before calling `repr`, so control characters expand (`\x00` becomes 4 characters) and the shown value can reach about 200 characters instead of 50. It stays bounded, so there is no cost problem. Fix if strict 50 is wanted: call `repr` first, then clip.
