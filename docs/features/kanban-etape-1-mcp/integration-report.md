Status: ready

- The branch `feature/kanban-etape-1-mcp` is up to date with `main`: `main` is an ancestor of it, with 33 commits ahead. `make check` is green (211 tests passed, lint and gitleaks clean).
- CI could not be read: `gh` is not authenticated (`gh auth login` is needed). The remote `origin` exists. This is a note, not a block. The CI status is unchecked, so look at the Actions tab before or after the merge.
- Smoke test passed over real stdio (`uv run python -m app.kanban`, throwaway database, MCP client). The tool list was exactly the 6 expected tools. `create_card` with valid params succeeded. `todo` to `in_progress` succeeded. `in_progress` to `done` was refused with "Transitions possibles : needs_info, in_review". An invalid `params` was refused with "params.goal : Field required".
- The feature's section "Changements d'architecture" is empty, because the code matches the plan. I still carried the feature into `docs/architecture.md`: modules, the 6 tools and the configuration, invariants, data, threats and accepted risks, tests, decisions, limits and the journal. The `docs/CHANGELOG.md` entry is dated 2026-11-18.

Proposed commands, after the user agrees:
```
git checkout main
git merge --no-ff feature/kanban-etape-1-mcp
git push origin main
```
Run `git push origin feature/kanban-etape-1-mcp` first if you want the CI to run on the branch.
