Status: pass

Feature socle, ticket final. Every acceptance criterion of tickets 00 and 01 passes. The working tree is unchanged. `docs/features/socle/spec.md` does not exist, so I took the criteria from the two tickets (`tickets/00-socle.md` and `tickets/01-documenter-existant.md`).

Ticket 00, tooling:
1. PASS: `make lint` runs ruff format --check, ruff check, mypy, lint-imports, then gitleaks, in that order. Evidence: the `Makefile` recipe and the real run. mypy is strict (`pyproject.toml`).
2. PASS: `make test` runs pytest. Evidence: 11 passed.
3. PASS: `make check` is `check: lint test`, and it stops at the first red gate.
   - `make check` exits 0 with the order lint, then test.
   - I ran a scratch Makefile with the same `check: lint test` shape and a failing `lint` (`false`). It printed `make: *** [lint] Error 1`, exited 2, and never ran `test`. I never ran `make check` itself on a failing gate.
4. PASS: the import-linter contract "Le code applicatif n importe aucun outil de test" is KEPT (1 kept, 0 broken).
5. PASS: gitleaks is configured in `.gitleaks.toml`.
   - A scratch folder with a fake GitHub token gave "leaks found: 1".
   - `test_gitleaks_detects_a_fake_secret` and `test_gitleaks_accepts_a_clean_folder` pass.
   - The repo scan reports "no leaks found".
6. PASS: `.github/workflows/ci.yml` triggers on `push` and `pull_request` and runs `make check`.
7. PASS: `uv.lock` exists, and CI runs `uv sync --locked`.
8. PASS: there is no coverage threshold. `grep -i "cov\|fail_under"` on `pyproject.toml` and `Makefile` finds nothing, and `test_no_coverage_threshold` passes.

Ticket 01, documentation:
1. PASS: the "Modules" table in `docs/architecture.md` lists `app/main.py`, `app/static/index.html`, `app/__init__.py`, `tests/test_socle.py`, the tooling and the deployment files, each with its responsibility. It also lists the routes.
2. PASS: "Invariants" lists the invariants with their control, or "Non vérifié".
3. PASS: "Limites" lists the debts and the areas without tests. The document has all 10 sections.

Non-regression: `make check` passes in full (ruff, mypy, import-linter, gitleaks, 11 pytest tests).

Non-blocking findings, all already recorded in `docs/features/socle/reviews/00-1.md` and `docs/features/socle/reviews/final-security.md`:
- `.gitleaks.toml:15`: the `\.env$` allowlist is not anchored, so a file such as `deploy/prod.env` would skip the scan. Recommended fix: `'''(^|/)\.env$'''` plus a test.
- `test_check_stops_at_the_first_red_gate` only reads the Makefile text. It does not run a failing gate.
- `ci.yml` has no `permissions:` block, no checksum on the gitleaks download, and pins actions by tag instead of by commit SHA.
- Several security invariants are marked "Non vérifié". They are not caused by this feature.
- The "Menaces" section of `docs/features/socle/architecture.md` is still the template text.

Open questions, with my recommended answer:
- Should the `.gitleaks.toml` anchoring be fixed before the merge? Yes, because it is a one-line change plus one test.
- Should "Menaces" be filled in even when no trust boundary is crossed? Yes, with at least one line. Raise it at the retrospective.
