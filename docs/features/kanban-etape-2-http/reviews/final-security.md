# Revue de sécurité finale — kanban-etape-2-http

Status: clean

Aucun problème bloquant dans le diff complet de la fonctionnalité (`git diff main...HEAD`) : `app/kanban/guard.py`, `app/kanban/http_app.py`, `app/kanban/mcp_server.py`, `app/server.py`, `Dockerfile`, `docker-compose.yml`, `requirements.txt`, `.env.example`, `pyproject.toml`, `README.md`. Chaque point d'entrée (E1 Internet `/mcp`, E2 localhost, E3 arguments d'outil, E4 configuration, E5 fichier de la base) est suivi de la requête jusqu'à son usage.
- Le gardien est la seule route vers MCP. Il répond 401 avant tout code MCP et ne fait pas confiance à l'adresse du client.
- L'acteur ne vient que du jeton, par le scope et `actor_of`. Sans acteur, l'appel d'outil échoue.
- Requêtes sans état avec `json_response`. Seuls les `Host` configurés sont acceptés.
- Le serveur refuse de démarrer sur une mauvaise configuration de jetons, et le message ne contient aucune valeur de jeton.
- Le README et `.env.example` ne contiennent que des marqueurs.

Les menaces M1 à M17 ont chacune leur contrôle, et chacune son test, sauf celles marquées « Revue » (revue seulement) dans le modèle de menaces et les manques listés ci-dessous. `make check` vert (365 passed, gitleaks compris), arbre inchangé.

## Sécurité
- [minor] [missing-mitigation] tests/test_kanban_http.py, tests/test_server.py : la vérification d'Origin de M8 (`allowed_origins`, app/kanban/http_app.py:36-40, 403) n'a pas de test à l'entrée exposée ; seul `Host` (421) est testé. Le contrôle du `Host` bloque déjà seul le DNS rebinding : l'Origin est de la défense en profondeur. Correctif : un test sur `create_app`, requête authentifiée avec `Origin: https://evil.example`, 403 attendu.
- [minor] [missing-mitigation] app/kanban/http_app.py:21-29 : le fournisseur d'acteur `_http_actor` échoue fermé (sans contexte ou sans acteur → `UnknownActor`), mais seule une revue le vérifie ; aucune couture publique ne l'atteint. Correctif : noter « revue seulement » à côté de M1/M7 dans l'`architecture.md` de la fonctionnalité.
- [minor] [cost] app/kanban/http_app.py:43-48 : un `GET /mcp` authentifié ouvre un flux SSE que le SDK garde ouvert jusqu'à la déconnexion du client. Inutile en mode sans état. Seul un porteur de jeton valide peut en ouvrir, et le `read_timeout` de 15 min de Caddy le borne. Correctif (durcissement de l'étape 3) : répondre 405 au GET devant MCP.
- [minor] [hardening] app/kanban/guard.py:54-56 : `BearerGuard.__init__` ne vérifie pas les jetons reçus. Construit avec un jeton vide, il accepterait `Authorization: Bearer `. Aujourd'hui `load_tokens` est toujours appelé d'abord, donc impossible. Correctif : refuser les jetons vides ou en double dans `__init__`.
- [minor] [hardening] app/kanban/guard.py:27-50 : `load_tokens` ne vérifie pas que les `KANBAN_TOKEN_*` diffèrent d'`AGENT_TOKEN`. En cas de réutilisation, une seule fuite ouvrirait l'API et le tableau. Correctif (facultatif) : refuser aussi un jeton égal à `AGENT_TOKEN` quand il est défini.
- [minor] [hardening] tests/test_deploy.py : aucun test ne vérifie que l'image garde `USER app` avant `CMD` (Dockerfile:25). Un retour en root laisserait les tests verts, avec l'agent `Bash` en root sur `kanban-data`.
- [minor] [hardening] tests/test_server.py:61-81 : les refus de l'application composée ne sont testés que sur `POST /mcp`. Les sondes sur d'autres méthodes et variantes de chemin (`/mcp/.`, `//mcp`, `/MCP`, `/mcp/`) montrent qu'elles sont refusées ou n'atteignent jamais MCP. Un test paramétré figerait M17 contre un futur changement de routage.
- [minor] [hardening] app/kanban/mcp_server.py : les erreurs inattendues qui ne sont pas des `KanbanError` (SQLite par exemple) reviennent dans l'enveloppe générique du SDK « Error executing tool X: <exception> », qui atteint désormais des clients distants, authentifiés seulement. Correctif avant l'étape 3 : les transformer en `ToolError` générique.
- [minor] [hardening] Dockerfile, docker-compose.yml : l'agent `Bash` de `POST /run` tourne sous le même utilisateur `app` dans le même processus. Il peut lire les quatre `KANBAN_TOKEN_*` et écrire `/data/kanban.db` directement. Risque accepté et documenté dans le modèle de menaces et le README ; ticket de durcissement prévu avant l'étape 3 (question ouverte 4).
- [minor] [hardening] requirements.txt : `claude-agent-sdk`, `fastapi`, `uvicorn` (et `starlette` dans pyproject.toml) n'ont pas de borne de version, l'image peut dériver du `uv.lock` testé. Limite connue et acceptée ; passage de l'image à `uv.lock` dans une fonctionnalité à part.

**Questions ouvertes :**
1. Le test du 403 sur Origin (M8) doit-il être ajouté maintenant, par un cycle `tests-fix`, ou dans le ticket de durcissement de l'étape 3 ? Recommandé : dans le ticket de durcissement, avec le 405 sur `GET /mcp` et le retrait des `KANBAN_TOKEN_*` et `AGENT_TOKEN` de l'environnement de l'agent. Le contrôle du `Host`, testé, arrête déjà le DNS rebinding.
