# Rapport d'intégration — kanban-etape-3-agents

Status: ready

## Notes

- Up to date with main: `git merge-base --is-ancestor main HEAD` returns true (76 commits ahead, no conflict). `make check` is green: 859 passed in 166 s.
- CI is green on the branch. Both the latest `push` and `pull_request` runs of the CI workflow succeeded (runs 44828726708 and 44828731082). A later `gh` call hit the API rate limit, but the runs had already been read.
- Smoke test passed on a fresh database (the scratchpad `k.db` from an earlier session is a v1 database with orphan rows and refuses migration, so I did not use it). I started `uvicorn app.server:create_app --factory` on port 8765 with a user token; the results:
  - `/health` returned `{"ok":true}`.
  - `/mcp` without a token returned 401.
  - `/` returned 404 (the old page is gone).
  - `/cards/1/deliverable` returned 401 without a token and 404 "Livrable introuvable." with the token.
  - An authenticated `create_card` reached the board and was validated. It was rejected only because my test `params` were incomplete.
  - The orchestrator started and stopped cleanly with the lifespan, and the server log shows no error.
- I rewrote `docs/architecture.md` so it matches the code. The old `app.main`, page, `AGENT_TOKEN` and four-token rows are gone. It now describes the orchestrator modules, schema v2, the routes, the flows, the invariants and their tests, the security section with accepted risks, the limits and the journal. I also added a CHANGELOG entry for 2026-11-20.
- The "Changements d'architecture" items (profiles as `TypedDict`, `Stage`, v2 migration under lock, Lua filter and isolated directories, pandoc/Typst pins, removals and import-linter contracts) are carried into the modules and invariants. The spec's README criterion 33 is satisfied: `README.md` line 140 mentions personal use of the subscription token (QA question 4).

## Proposed commands (after the user agrees)

```
git switch main
git merge --no-ff feature/kanban-etape-3-agents
git push origin main
```

Pushing `main` triggers `deploy.yml` after CI. Before that deploy, the user must back up `/data/kanban.db`; the migration v1 to v2 is automatic and has no rollback. After the deploy, the `.env` on the server must no longer contain `AGENT_TOKEN` or `KANBAN_TOKEN_TRIAGE/_WORKER/_REVIEWER`. The user then deletes those GitHub secrets and the `MODEL` variable, and adds the `DAILY_BUDGET_USD` GitHub variable if the 3 $ default is not wanted.

## Findings

None blocking. The five minor findings from `final-security.md` are recorded in the "Limites" and "Sécurité" sections of `docs/architecture.md`.

## Open questions

1. Pin `claude-agent-sdk==0.2.183` in `requirements.txt` before deployment? Recommended: yes, as a one-line `Kind: tooling` ticket (F-012) before the merge or right after. This is not blocking.
2. Close the stacked-brace gap in the path guard, add a host check against SSRF for `WebFetch`, and cap `resets_at`? Recommended: a hardening ticket after the deploy.
3. Criterion 32 (a real Report card to PDF in production) cannot be verified here. Recommended: run it by hand right after the deploy.
