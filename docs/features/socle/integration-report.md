Status: blocked

## Summary
- The branch is up to date with `main`. `make check` is green locally (ruff, mypy, lint-imports, gitleaks, 11 pytest tests).
- CI could not be read. `gh` is not installed and `origin` is a GitHub remote with only `origin/main` fetched. I count this as a note, not a blocker.
- The smoke test FAILED. `app.main` cannot be imported. I ran `AGENT_TOKEN=x uv run python -c "import app.main"` through a `TestClient`.
  - It raises `fastapi.exceptions.FastAPIError: Invalid args for response field! ... starlette.responses.FileResponse | starlette.responses.PlainTextResponse is a valid Pydantic field type`.
  - It fails at `/Users/macdeisra/dev/kanban-agent/app/main.py:293-294`, in `def read_job_file(...) -> FileResponse | PlainTextResponse`.
  - Ticket 00 added that return annotation to satisfy mypy strict. The original code had no annotation, so this is a regression and the service would crash at startup (including in the Docker image).
  - `make check` does not catch it because no test imports `app.main`.
- Suggested fix, for a new ticket: add `response_model=None` to the `@app.get("/jobs/{job_id}/files/{file_path:path}", ...)` decorator. Alternatively, return `Response`. Add a regression test that imports `app.main` and calls `/health` (rule F-001).
- Other routes may be affected too, since I did not get past the import. The new test should cover `/`, `/health` and the 401 on `/run`.
- I did not carry the "Changements d'architecture" into `docs/architecture.md`, and I did not create `docs/CHANGELOG.md` (it does not exist). Both would describe a state that does not run. Redo them in the integration pass of the fix ticket.
- The architecture changes to carry over later:
  - the tooling files (`pyproject.toml`, `uv.lock`, `.gitleaks.toml`, CI, `Makefile`);
  - the import-linter contract;
  - the annotations in `app/main.py`, to be corrected once the fix is in;
  - the gitleaks allowlist.
- Already-known non-blocking findings (QA report, reviews): the `.gitleaks.toml` `\.env$` allowlist is not anchored; `ci.yml` has no `permissions:` block; the "Menaces" section is still the template text.

## Proposed commands
Merge and push commands: none to run. Do not merge this branch.

## Open questions
1. Open a fix ticket for the `read_job_file` annotation, with a test that imports `app.main` (recommended: yes, before any merge).
2. Fix the `.gitleaks.toml` anchoring (`'''(^|/)\.env$'''`) in the same ticket (recommended: yes, one line plus one test).
3. Re-run the CI check once `gh` is installed or a remote run exists (recommended: yes, on the fixed branch).
