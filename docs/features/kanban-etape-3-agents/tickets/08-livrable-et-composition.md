# 08: Route du livrable et orchestrateur démarré avec le serveur

Status: in-progress
Blocked by: 04, 07
Spec stories: 2, 36, 37, 55
Security boundary: yes

## What to build
L'application composée sert `/health`, `/mcp` et `GET /cards/{id}/deliverable`, et démarre l'orchestrateur dans son cycle de vie, avec le lanceur du SDK en production ou un faux lanceur en test (sections `deliverable_http.py`, `http_app.py` et `server.py` de l'architecture). La route est derrière le gardien des jetons, n'accepte que `GET`, ne lit aucun chemin, et sert le livrable en pièce jointe avec son type. Le tableau, l'orchestrateur et la route partagent la même instance de `Board`. L'ancienne API reste montée jusqu'au ticket 09.

## Acceptance criteria
- [ ] Sans jeton valide, la route répond 401, avant tout 404 ou 405
- [ ] Avec le jeton `user`, elle renvoie le livrable en pièce jointe avec son type, `nosniff` et `no-store`, ou 404 si la carte ou le livrable n'existe pas ; `POST` reçoit 405
- [ ] Une carte passée « En cours » par `/mcp` est traitée par l'orchestrateur du serveur
- [ ] Une configuration invalide (limites, prompts, schéma) empêche le serveur de démarrer, sans valeur de secret dans le message
- [ ] Le serveur MCP stdio ne démarre aucun orchestrateur

## Seams under test
Seam 7 de l'architecture : `create_app(env, runner=faux, clock=...)` dans un `TestClient` avec le Host public ; `create_server(env)` pour le stdio.

## Notes
Critères 1, 17, 30 de la spec. Menaces M9, M10.
