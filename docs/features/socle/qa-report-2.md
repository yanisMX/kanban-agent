Status: pass

`docs/features/socle/spec.md` does not exist. I took the criteria from tickets 00, 01 and 02, as the previous QA did. All of them pass. `make check` exits 0: ruff, mypy, import-linter (1 contract kept) and gitleaks (no leaks) are green, and 18 pytest tests pass.

Ticket 00, tooling:
1. PASS. `make lint` runs ruff format, ruff check, mypy, lint-imports, then gitleaks, in that order (Makefile read and run).
2. PASS. `make test` runs pytest.
3. PASS. `check: lint test` stops at the first red gate. I did not run `make check` itself on a failing gate. Cycle 1 verified it on a scratch Makefile of the same shape.
4. PASS. The contract "Le code applicatif n importe aucun outil de test" is KEPT.
5. PASS. gitleaks is configured in `.gitleaks.toml`. The gitleaks tests pass, and the repo scan reports "no leaks found".
6. PASS. `ci.yml` triggers on `push` and `pull_request` and runs `make check`.
7. PASS. `uv.lock` exists, and CI runs `uv sync --locked`.
8. PASS. No coverage threshold in `pyproject.toml` or the Makefile.

Ticket 01, documentation:
1. PASS. The "Modules" table in `docs/architecture.md` lists each module with its responsibility.
2. PASS. "Invariants" lists the invariants with their control or "Non vérifié".
3. PASS. "Limites" lists the debts and the untested areas.

Ticket 02, startup repair:
1. PASS. With `env -i AGENT_TOKEN=x uv run python -c "import app.main"`, the import prints `ok`, with no `FastAPIError`.
2. PASS. `tests/test_startup.py` uses `TestClient`. It checks that `GET /` and `GET /health` return 200 and that `POST /run` without a token returns 401. All 7 tests in the file pass.
3. PASS. `app/main.py:296` has `response_model=None`, and mypy strict is green.
4. PASS. The diff of `app/` since `aa9c172` only adds `response_model=None` to the decorator. The routes behave as before.
5. PASS. `.gitleaks.toml` has `(^|/)\.env$`.
   - The test for a secret in `sub/prod.env` expects a detection and passes.
   - The tests for a secret in `.env` and in a nested `.env` expect it to be ignored and pass.
6. PASS. The startup tests use `TestClient` with a dummy token. I saw no network call and no call to the Claude Agent SDK.
7. PASS. `make check` is green.

Non-regression: the full `make check` passes.

Minor findings, none blocking:
- `docs/architecture.md` does not yet mention `tests/test_startup.py` or the new test coverage. The feature `architecture.md` records the change, so the integrator must carry it into the project architecture.
- The "Menaces" section of the feature `architecture.md` is still the template text.
- `ci.yml` has no `permissions:` block, no checksum on the gitleaks download, and pins actions by tag.
- `gitleaks dir` scans only the working tree, not Git history.
- The security invariants marked "Non vérifié" have no tests. This existed before the feature.
- The raw SDK exception text is returned to the client. This existed before the feature.
- `.gitignore` ignores only the exact name `.env`.
- `test_startup.py` does not clear `WORK_ROOT`, `MAX_TURNS`, `MAX_BUDGET_USD` or `MODEL`.
- The `sub/prod.env` test checks only that the exit code is non-zero, not that a leak was reported.

Open questions:
1. Should the `docs/architecture.md` update (Tests, Limites, Modules) be done by the integrator? Recommended answer: yes, at the merge.
2. Should "Menaces" require at least one line even when no trust boundary is crossed? Recommended answer: yes, raise it at the retrospective.
