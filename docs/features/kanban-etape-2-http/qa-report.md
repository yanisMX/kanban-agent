# Rapport d'acceptation — kanban-etape-2-http

Status: pass

Pass pour tout ce qui se vérifie avant le déploiement. Les critères 15 et 20 (production) ne sont pas vérifiés : le serveur public n'est pas encore déployé.

Vérifications : `make check` (lint, mypy, contrats d'import, gitleaks, 365 tests) vert ; un vrai uvicorn lancé sur `127.0.0.1:8765` avec une base temporaire et quatre jetons aléatoires, sondé par curl.

## Par critère
1. **Sans `Authorization` → 401 : pass.** curl en direct : 401. `tests/test_server.py::test_mcp_without_token_is_refused` passe.
2. **Jeton Bearer inconnu → 401 : pass.** curl en direct avec `Bearer nope` et avec un schéma `Basic` : 401 tous deux. Le test du jeton inconnu passe.
3. **401 depuis localhost : pass.** curl en direct vers `127.0.0.1` et `localhost` sans jeton valide : 401. Le test localhost passe.
4. **Jeton `worker`, client officiel, `add_comment` signé `worker` : pass.** `tests/test_server_e2e.py` démarre un vrai serveur et passe. Le client ad hoc du testeur a échoué sur un import (`streamablehttp_client` s'appelle désormais `streamable_http_client` dans le SDK installé) et n'a pas servi pour ce critère.
5. **Deux jetons, deux auteurs : pass par les tests, pas rejoué en direct.** Les suites qui le couvrent (gardien, http, bout en bout) passent.
6. **Mêmes six outils et même refus qu'en stdio : pass par les tests, pas rejoué en direct.** `tools/list` en direct par HTTP renvoie les descriptions françaises ; les tests de parité de `test_kanban_http.py` et `test_kanban_mcp.py` passent.
7. **Hosts : pass.** En direct avec le jeton `user` : `Host: 2-29-182-174.sslip.io` → liste des outils ; `Host: 127.0.0.1:8000` → liste des outils ; `Host: evil.example` → 421 « Invalid Host header ».
8. **Jeton manquant ou vide → refus de démarrer : pass.** `test_invalid_token_configuration_refuses_startup_without_values` couvre les cas manquant et vide et vérifie le nom de la variable dans le message.
9. **Jeton de moins de 32 caractères → refus : pass.** Même test paramétré, qui vérifie aussi qu'aucune valeur n'apparaît dans le message.
10. **Jeton en double → refus : pass.** Même test paramétré, même vérification d'absence de valeur.
11. **Rotation : pass.** `test_rotated_token_replaces_the_old_one` passe.
12. **Exécutions interrompues nettoyées au démarrage : pass.** `test_interrupted_run_is_failed_when_the_composed_app_starts` passe.
13. **Routes de l'API inchangées : pass.** `GET /health` en direct : 200. Les tests publics, protégés et « un jeton `/mcp` n'ouvre pas l'API » passent, ainsi que tous les autres tests existants.
14. **Mode stdio : pass.** Les tests de l'étape 1 (`test_kanban_*`, mcp, gardien) font partie des 365 tests verts.
15. **Carte qui survit à `docker compose up -d --build` en production : non vérifiable.** `curl -X POST https://2-29-182-174.sslip.io/mcp` renvoie 404 : `/mcp` n'est pas encore en ligne. Attendu avant le déploiement et le smoke test de l'intégrateur. Le compose déclare bien le volume `kanban-data`.
16. **Volume dédié, propriété d'`app` : pass.** `Dockerfile` : `mkdir -p /work /data` et `chown app:app` ; `docker-compose.yml` monte `kanban-data` sur `/data` avec `KANBAN_DB=/data/kanban.db`. Les tests de déploiement passent.
17. **Contenu du README : pass.** Commande `.backup`, `claude mcp add --transport http --scope user`, bloc `.mcp.json` avec `${KANBAN_TOKEN_USER}`, génération et rotation des jetons (`openssl rand -hex 32`), modèle d'authentification sans exception localhost et avec protection du Host.
18. **Aucun jeton réel, gitleaks passe : pass.** gitleaks « no leaks found », `git status` propre.
19. **`make check` passe : pass.** En local seulement ; l'exécution de la CI n'a pas été vérifiée.
20. **Production à travers Caddy, Claude Code liste les cartes : non vérifiable.** Même raison que 15 : `/mcp` renvoie 404 sur l'hôte public. À vérifier après déploiement.

## Remarques (mineures, déjà connues de `final-security.md`)
- Pas de test du 403 sur une Origin non autorisée.
- Pas de test que l'image garde `USER app`.
- Un GET sur `/mcp` n'est pas bloqué.
- Les erreurs inattendues hors métier ne sont pas converties en `ToolError` générique.

## Questions ouvertes
1. Les critères 15 et 20 restent-ils ouverts jusqu'au déploiement ? Recommandé : oui. L'intégrateur lance le smoke test de production après déploiement, avec `Host: 2-29-182-174.sslip.io` et le jeton `user` : créer une carte, `up -d --build`, relire la carte.
2. Le test du 403 sur Origin doit-il être ajouté maintenant ? Recommandé : non, dans le ticket de durcissement de l'étape 3, comme le propose `final-security.md`.
