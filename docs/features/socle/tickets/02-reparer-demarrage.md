# 02: Réparer le démarrage de l'API

Status: in-progress
Blocked by: None
Spec stories: —
Security boundary: no
Kind: tooling

## What to build
L'API démarre de nouveau, et un test de démarrage le garantit : `make check` échoue désormais si `app.main` ne s'importe plus. Dans le même ticket, l'exception `.env` de gitleaks ne vise plus que les fichiers nommés exactement `.env`.

Origine : `docs/features/socle/integration-report.md` (intégration bloquée, `FastAPIError` à l'import, causée par l'annotation `-> FileResponse | PlainTextResponse` de `read_job_file` ajoutée au ticket 00) et `docs/features/socle/reviews/final-security.md` (exception `\.env$` non ancrée).

## Acceptance criteria
- [ ] `app.main` s'importe avec seulement `AGENT_TOKEN` défini, sans `FastAPIError`
- [ ] Un test de démarrage, passant par `TestClient`, vérifie que `GET /` répond 200, que `GET /health` répond 200, et que `POST /run` sans token répond 401
- [ ] La route `GET /jobs/{job_id}/files/{file_path:path}` ne génère plus de modèle de réponse à partir de son annotation de retour (par exemple `response_model=None`), et mypy strict reste vert
- [ ] Le comportement des routes est inchangé : même vérification du token, même plafond de budget, même garde contre la traversée de chemin
- [ ] L'exception de `.gitleaks.toml` n'ignore que les fichiers nommés exactement `.env`, à la racine ou dans un sous-dossier : un secret factice placé dans `sub/prod.env` est détecté, et un secret factice dans `.env` reste ignoré
- [ ] Aucun test ne fait d'appel réseau ni d'appel réel au Claude Agent SDK
- [ ] `make check` est vert

## Seams under test
- L'application FastAPI vue par `TestClient` : codes HTTP de `/`, `/health` et `/run`.
- `make lint` / gitleaks sur des dossiers temporaires, observé par le code de sortie et la sortie, comme les tests gitleaks du ticket 00.

## Notes
- Correctif proposé pour la route : `response_model=None` dans le décorateur `@app.get(...)`, en gardant l'annotation pour mypy.
- Exception gitleaks proposée : `'''(^|/)\.env$'''`.
- La configuration est lue à l'import de `app.main` : le test définit les variables d'environnement nécessaires (`AGENT_TOKEN` factice) avant l'import, sans jamais lire le vrai `.env`.
- Hors périmètre, reste en remarques mineures : `permissions:` de la CI, somme de contrôle de gitleaks, contenu de la section « Menaces ».
