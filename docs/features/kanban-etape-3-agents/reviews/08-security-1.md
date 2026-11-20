# Review 08, security cycle 1

Status: clean

## Sécurité
- [minor] [auth] /Users/yanismohamed/dev/kanban-agent/app/server.py:75: paths that miss the route pattern (`/cards/abc/deliverable`, `/cards/1/deliverable/`) fall through to `Mount("/")` (the old API) and get 404 without a token. "401 before 404" only holds for the declared pattern. No asset leaks, and this goes away when ticket 09 removes the mount (M16). Carried over from 08-1 and 08-2.
- [minor] [path] /Users/yanismohamed/dev/kanban-agent/app/orchestrator/card_files.py:73 with /Users/yanismohamed/dev/kanban-agent/app/orchestrator/deliverable_http.py:55: the deliverable is checked first (regular file, not a link, inside the folder) and `FileResponse` opens it later. A link created between the two would be followed. The agent has no tool that creates a link, so the risk is accepted under M2. Opening with `O_NOFOLLOW`, or checking the opened descriptor with `fstat`, would close it. Carried over.
- [minor] [hardening] /Users/yanismohamed/dev/kanban-agent/app/kanban/sqlite_store.py:249: `get_run(run_id)` has no range check, so an id ≥ 2**63 would still raise `OverflowError`. No entry point reaches it today, since `run_id` comes only from the orchestrator. The same guard as `get_card` would cover any future exposure.

## Open questions
None.
