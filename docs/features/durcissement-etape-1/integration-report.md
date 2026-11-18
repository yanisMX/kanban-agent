Status: ready

## Notes
- The branch is up to date with main (main is an ancestor of HEAD, 24 commits ahead). `make check` is green: ruff, mypy, lint-imports and gitleaks pass, and 249 tests pass.
- CI could not be read. `gh` is not authenticated (`gh auth login` is needed), so this is a note and not `blocked`. Please check the GitHub Actions run for `feature/durcissement-etape-1` yourself, or after `gh auth login`.
- Docs: I carried the 2 architecture changes into `docs/architecture.md`: the `StrictFloat | StrictInt | None` budget type, and the UTC reading of naive dates in `_parse_datetime`. I also added 3 invariants, updated the test count from 211 to 249, listed the minor leftovers in Limites, and added a Journal line. I added a `docs/CHANGELOG.md` entry.
- Smoke test: I ran `python -m app.kanban` with a real MCP stdio client against a fresh SQLite file, with `KANBAN_ACTOR=user`.
  - `list_tools` returns exactly 6 tools.
  - `create_card` with a valid report card and `max_budget_usd=True` is refused (is_error).
  - `update_card` with a 200-character unknown field gives a message clipped at 50 characters followed by `…`.
  - `list_cards` works.
  - The smoke script and database are in the scratchpad. The tree contains only my 2 doc edits.

## Proposed commands (after the user agrees)
```
git checkout main
git merge --no-ff feature/durcissement-etape-1
git push origin main
```

## Open questions
1. Should the minor hardening items (cap on the unknown-field list in `update_card`, upper bounds on cost and duration in `finish_run`, `_clip` in `start_run`/`finish_run`, a non-ISO `started_at`) get their own backlog ticket? Recommended answer: yes, one small ticket, and do not reopen this feature.
2. The CI status is unverified. Recommended answer: run `gh auth login`, or open the Actions page, and confirm it is green before the merge.
