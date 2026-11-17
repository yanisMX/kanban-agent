Status: ready

## Notes
- Branch `feature/socle` contains `main` (up to date). `make check` is green: ruff, mypy, import-linter, gitleaks, 18 pytest tests.
- CI not readable: `gh` is not installed, so this is a note, not a blocker. The remote is `origin` (GitHub); only `origin/main` is fetched.
- Smoke test passed on the integrated result, via TestClient with `AGENT_TOKEN=x`. `app.main` imports, which fixes the earlier crash. `/health` returns `{'ok': True}`, `/` returns 200, `POST /run` without a token returns 401, and `GET /jobs/<id>/files/x` with a token returns 404.
- `docs/architecture.md` now carries the feature's architecture changes: `tests/test_startup.py`, `response_model=None`, the partial auth invariant check, the test section, the decisions (pytest `pythonpath`, anchored gitleaks `.env` allowlist) and the log line. I created `docs/CHANGELOG.md`.

## Proposed commands
Merge and push commands for the main session, to run only after the user agrees. `factory advance` commits the doc changes first.
```
git checkout main && git merge --no-ff feature/socle && git push origin main
```
Check the CI run on GitHub before merging, since I could not read it.

## Open questions
1. Should the non-blocking items be fixed before the merge? They are the `permissions: contents: read` block and action pinning in `ci.yml`, the template-only "Menaces" section, and the security invariants still without tests. Recommended answer: no. Open tickets for them in the next feature, starting with a characterisation ticket on `app/main.py`.
2. Should CI be checked by hand, since `gh` is absent? Recommended answer: yes, look at the Actions page for `feature/socle` before the merge.
