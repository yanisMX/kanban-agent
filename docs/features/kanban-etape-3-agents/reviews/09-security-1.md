# Review 09, security cycle 1

Status: clean

## Sécurité
- [minor] [missing-mitigation] docs/features/kanban-etape-3-agents/architecture.md:620 (M16): the mitigation promises "un contrat qui interdit de recréer `app.main` sans le signaler", but `pyproject.toml` adds no such contract. The only related test, `tests/test_kanban_contracts.py:250` (`test_no_contract_names_the_retired_api`), checks the opposite: that no contract names `app.main`. The asset (the old `/run` surface with `Bash`) is still protected, because `tests/test_retraits.py` asserts 404 on `/run`, `/run/stream`, `/jobs/…` and `/` with or without every token. Fix: change the M16 wording to "routes en 404 (seam 7)", or add a check that `app/main.py` does not exist.
- [minor] [hardening] app/orchestrator/sdk_runner.py:69: the agent's `env` masks only `KANBAN_TOKEN_USER`. The old `KANBAN_TOKEN_*` and `AGENT_TOKEN` stay in the server's environment until the next deploy rewrites `.env`, which happens right after this merge. They open nothing anymore (401 is tested), and the agent has neither `Bash` nor a path to `/proc`, so this is not exploitable.
- [minor] [hardening] app/server.py:82: the catch-all route returns a fixed JSON 404 for any unknown path, and 404 instead of 405 for a wrong method on `/health`. It discloses nothing and closes the old surface; this note is for the record only.

## Open questions
1. Should M16 keep "contrat qui interdit de recréer `app.main`"? Recommended answer: no. Change the M16 line to "Module et page supprimés, variable retirée ; `/run`, `/run/stream`, `/jobs/…` et `/` en 404 (seam 7)", which is what the code and tests actually guarantee. Do this at integration or the retrospective; it should not block the ticket.
2. Deployment order, for the integration report. Recommended answer: back up `/data/kanban.db` before deploying. After the deploy, check that `.env` on the server no longer contains `AGENT_TOKEN` or the three retired `KANBAN_TOKEN_*`, then delete those GitHub secrets and the `MODEL` variable.
