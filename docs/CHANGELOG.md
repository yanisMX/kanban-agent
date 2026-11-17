# Journal du projet

## 2026-11-17 : socle

- Ticket 00 : outillage `make check` (ruff, mypy strict, import-linter, gitleaks, pytest), CI GitHub Actions, `uv.lock`.
- Ticket 01 : `docs/architecture.md` décrit l'existant (modules, invariants, limites).
- Ticket 02 : correction du démarrage de `app.main` (`response_model=None` sur `read_job_file`), ajout de `tests/test_startup.py`, ancrage de l'exception `.env` de gitleaks.
- Reste ouvert (non bloquant) : `permissions:` et épinglage dans `ci.yml`, section « Menaces » du socle, invariants de sécurité sans test.
