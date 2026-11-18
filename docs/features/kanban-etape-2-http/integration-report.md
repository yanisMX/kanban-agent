# Rapport d'intégration — kanban-etape-2-http

Status: ready

## Notes
- La branche `feature/kanban-etape-2-http` est à jour avec `main` (`main` est un ancêtre de HEAD). `make check` vert : lint, mypy, import-linter, gitleaks et 365 tests.
- CI non lue : `gh run list --branch feature/kanban-etape-2-http` ne renvoie aucun run, la branche n'est pas encore poussée. Non bloquant ; à relire après le push (`gh run watch`).
- Smoke test sur un vrai uvicorn (`app.server:create_app --factory`, port 8791, jetons aléatoires, base temporaire) : `/health` → 200 ; `POST /mcp` sans jeton → 401 ; `tools/list` avec le jeton `user` → les outils ; `list_cards` avec le jeton `worker` → `{"cards": []}` ; `create_card` atteint le cœur (erreur de validation venue du domaine, arguments de test invalides, pas du transport). Smoke test de production (critères 15 et 20) à faire après le déploiement.
- « Changements d'architecture » de la fonctionnalité : vide ; le tableau « Fichiers touchés » et les interfaces décrivent tout. Reporté dans `docs/architecture.md`, relu contre le code : modules `guard`, `http_app`, `server` ; `build_server` ; nouveaux invariants, sécurité de `/mcp`, déploiement ; configuration, décisions, limites, journal.
- `docs/CHANGELOG.md` : nouvelle entrée.

## Commandes proposées (rien n'a été exécuté ; après accord de l'élève)
```
git push -u origin feature/kanban-etape-2-http
gh run watch   # vérifier la CI avant de fusionner
git checkout main && git merge --no-ff feature/kanban-etape-2-http && git push origin main
```
Déploiement, sur décision de l'élève, sur le serveur, après avoir rempli les quatre `KANBAN_TOKEN_*` dans `.env` (non lu ici) :
```
git pull && docker compose up -d --build
```
Smoke test de production ensuite : créer une carte via `POST https://2-29-182-174.sslip.io/mcp` avec `Host: 2-29-182-174.sslip.io` et le jeton `user` ; relancer `docker compose up -d --build` ; relire la carte (critères 15 et 20).

## Questions ouvertes
1. Les critères 15 et 20 restent-ils ouverts jusqu'au déploiement ? Recommandé : oui, comme l'indique `qa-report.md`.
2. La CI n'a pas pu être vérifiée (branche non poussée). Recommandé : pousser, attendre le vert, puis fusionner.
3. « Changements d'architecture » vide alors que « Fichiers touchés » couvre tout. Recommandé : aucune action, le diff correspond à la liste fermée.
