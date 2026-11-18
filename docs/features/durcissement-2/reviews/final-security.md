Status: clean

## Sécurité
- [minor] [hardening] app/kanban/sqlite_store.py:111: `_run` still reads `ended_at` strictly. A `running` row whose `ended_at` is non-empty and unreadable (E3, local file) would still stop `create_server` at startup cleanup. The spec only covers `started_at`, so this is out of scope. Fix if wanted at step 2: read `ended_at` leniently for `running` rows too, or ignore `ended_at` while `status = 'running'`.
- [minor] [hardening] app/kanban/sqlite_store.py:121-124: `_lenient_datetime` turns any unreadable value into `None` without logging it. The bad value does stay in the database, because `save_run` does not rewrite `started_at`, so there is no attack path. Only the trace of the anomaly at runtime is lost. A log line on stderr (never stdout, which carries the protocol) would make it visible.
- [minor] [hardening] app/kanban/board.py:82-85: carried over from 01-security-1 and still open. `_clip` only catches `ValueError`. An object whose `__str__` raises something else would let a non-business exception through. JSON values and today's Python callers cannot trigger this. Catch `Exception` before `start_run`/`finish_run` are exposed at step 3.
- [minor] [tests] tests/test_kanban_dates.py: no test runs `finish_run` on a run whose `started_at` is unreadable. The architecture says this path works, and the code does not use that date, but nothing covers it before E4 is opened at step 3 (same point as review 03-1).

## Questions ouvertes
1. When `start_run`/`finish_run` are exposed to orchestrators at step 3, should the refusals also be tested through that adapter (F-014)? Recommended answer: yes, write it as an acceptance criterion in the step 3 ticket that creates the adapter.
