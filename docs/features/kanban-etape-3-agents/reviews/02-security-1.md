# Review 02, security cycle 1

Status: clean

## Sécurité
- [minor] [hardening] app/kanban/sqlite_store.py:168 and app/kanban/board.py (`schedule`, `start_run`): `spent_since` compares `started_at` as text. `schedule` converts `since` to UTC, but `_iso` writes `self._clock()` as given, so a clock that is not in UTC stores times in another zone and skews the daily spend (asset: daily budget, M11). Fix: convert `clock()` with `.astimezone(UTC)` in `Board` (or in `_iso`). Same point as the minor in review 02-1. Not blocking today because the `Clock` contract requires UTC and the only clock in use is `datetime.now(UTC)`.
- [minor] [hardening] app/kanban/sqlite_store.py `spent_since`: runs migrated from v1 may have a `started_at` with no time zone or that cannot be parsed, and the text comparison handles them in an arbitrary order. No practical impact, since v1 runs cost 0, but the spend relies on every date being written in `isoformat()` with `+00:00`.
- [minor] [bypass] app/kanban/board.py `finish_run`: the outcome-type check (`run.kind != _OUTCOME_KIND[outcome]`) runs before the cancellation downgrade. A cancelled run closed with the wrong outcome type is refused and stays `running`. The cancellation is not lost: the card stays to-do, cannot go back in progress, and startup cleanup closes the run `cancelled`. Same point as review 02-1. Fix: swap the order, as the architecture says, or record the choice under « Changements d'architecture ».
- [minor] [bypass] app/kanban/board.py `finish_run`: a caller can pass `status="cancelled"` (or `rate_limited`) without a cancellation request. The card then stays in progress with no badge and is picked up again by `schedule`. This only affects the orchestrator, which is internal and outside MCP, so there is no path from outside. Ticket 05/06 should check that the orchestrator only sends `cancelled` after a cancellation it has seen.

## Open questions
1. Should `Board` convert `clock()` to UTC before every write? Recommended: yes, in ticket 05 or 06, when the orchestrator injects its clock, with a test using a `+02:00` clock against the daily spend.
2. Should the cancellation downgrade in `finish_run` run before the outcome-type check? Recommended: yes, so a cancellation always wins (story 50), as the architecture says.
