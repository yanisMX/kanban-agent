# Revue de sécurité 05-1

Status: clean

Ticket 05 revu pour la sécurité, de a5a7eaf~1 à HEAD. Cinq fichiers changés : `Dockerfile`, `docker-compose.yml`, `requirements.txt`, `.env.example`, `tests/test_deploy.py`. Le ticket couvre les menaces M9, M14 et M15 du modèle de menaces, chacune avec son contrôle et son test :
- **M9 (fuite de jeton par le dépôt)** : gitleaks ne trouve aucune fuite, et `.env.example` laisse les quatre `KANBAN_TOKEN_*` vides : un fichier copié sans valeurs refuse de démarrer.
- **M14 (base perdue au déploiement)** : le volume nommé `kanban-data` est monté sur `/data` et déclaré au niveau racine.
- **M15 (base dans le dossier de travail des agents)** : `KANBAN_DB=/data/kanban.db` est fixé sous `environment:`, prioritaire sur `env_file`, et le chemin est distinct de `/work`. `tests/test_deploy.py` vérifie tout cela (15 tests passent).

Autres vérifications des fichiers de déploiement :
- Le service `agent` ne publie toujours aucun port.
- Le `CMD` lance `app.server:create_app --factory` sans `--workers` : un seul processus écrit dans SQLite.
- `create_app()` lit `os.environ`, ce qui donne `DOMAIN` (venu d'`env_file`) pour les Hosts autorisés ; la vérification des jetons a lieu au démarrage, le service échoue donc fermé.
- `--forwarded-allow-ips` reste à sa valeur par défaut, qui ne fait pas confiance au conteneur Caddy. Le gardien ignore de toute façon l'adresse du client.
- L'image ne copie que `app/` : aucun secret ni fichier `.db` n'y est intégré.

Aucune finding bloquante.

## Sécurité
- [minor] [hardening] tests/test_deploy.py : aucun test ne vérifie que l'image garde `USER app` (critère 16 de la spec, « utilisateur non-root »). Si le `Dockerfile` repassait en root, l'agent de l'API avec `Bash` tournerait en root sur le volume `kanban-data`, et les tests resteraient verts. Correctif : un test qui vérifie qu'une ligne `USER app` précède `CMD`.
- [minor] [hardening] docker-compose.yml / Dockerfile : `/data/kanban.db` est lisible et modifiable par le même utilisateur `app` que l'agent de `POST /run`, qui a `Bash`. Un agent détourné peut donc contourner le tableau, et lire les quatre `KANBAN_TOKEN_*` dans son environnement. Le modèle de menaces accepte et documente ce risque (question ouverte 4), et un ticket de durcissement est prévu avant l'étape 3. Aucune action dans ce ticket.
- [minor] [hardening] requirements.txt : `claude-agent-sdk`, `fastapi` et `uvicorn` n'ont pas de borne de version, l'image peut donc différer du `uv.lock` testé (chaîne d'approvisionnement). Limite connue et acceptée ; passage de l'image à `uv.lock` prévu dans une fonctionnalité à part.

**Questions ouvertes :** aucune.
