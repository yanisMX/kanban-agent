Status: ready

## Notes
- Rebase and conflicts: the branch is up to date with local `main`. Local `main` is 2 commits behind `origin/main` (deploy by Git: `scripts/deploy.sh`, Makefile, README, `tests/test_deploy.py`, `docs/architecture.md` line 1). `git merge-tree` reports a clean merge with no conflict.
- `make check` is green: ruff, mypy, lint-imports and gitleaks pass, and pytest reports 415 passed.
- CI: the branch `feature/durcissement-3` has not been pushed (`git ls-remote` is empty), so there is no CI run for it. This is a note, not a block. The latest runs on `main` are green (3 of 3 checked). CI will run on the push below.
- Docs: `docs/architecture.md` now describes the code as it is. Modules, invariants, security section, limits and journal updated for the four tickets. The feature's own "Changements d'architecture" section was empty, and the code matches the plan with no deviation. `docs/CHANGELOG.md` has a new entry.
- Smoke test: `create_app(env)` in a `TestClient` with a public Host and the four tokens. `POST /mcp tools/list` returned 200. `DELETE /mcp` returned 405 with `Allow: POST`. `GET /mcp` without a token returned 401. `/health` returned 200. `get_card` 999 returned `Error executing tool get_card: Carte inconnue : 999.` with `isError`. A `KANBAN_TOKEN_USER` equal to `AGENT_TOKEN` raised `TokenConfigError` with no value shown.
- Findings: none blocking. The minor findings from `final-security.md` are carried into the "Limites" section of `docs/architecture.md`.

## Commandes proposées (après accord de l'utilisateur)
```
git push -u origin feature/durcissement-3
gh run watch --branch feature/durcissement-3   # wait for green CI
git checkout main && git pull --ff-only origin main
git merge --no-ff feature/durcissement-3 -m "Merge feature/durcissement-3"
make check
git push origin main
```
`docs/architecture.md` was also changed on `origin/main` (line 1 only). The merge is clean, but the "Status" line is changed on both sides, so check it after the merge.

## Questions ouvertes
1. Add a test comparing the token-name lists in `app/main.py` and `guard.py` before step 3, as a small ticket? Recommended: yes.
2. Pin `claude_agent_sdk` and `mcp` in `requirements.txt`? Recommended: yes, during the step 3 hardening.
3. After deployment, check 405 on `GET /mcp` and startup with the real `.env` (spec notes). Recommended: a manual step.
