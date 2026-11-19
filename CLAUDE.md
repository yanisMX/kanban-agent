# kanban-agent — instructions pour Claude

Kanban agentique : déplacer une carte lance un agent (Claude Agent SDK) qui réalise la tâche et lit ou écrit le tableau par MCP. Présentation, installation et choix techniques : `README.md` ; architecture : `docs/architecture.md` ; vocabulaire : `GLOSSARY.md` ; règles de code : `docs/standards.md`.

## Règles

- **`.env` contient des secrets** : ne jamais l'afficher, le commiter ni le copier ailleurs. Un jeton s'utilise sans être affiché, par exemple avec `$(ssh agent 'grep ^NOM= ~/kanban-agent/.env | cut -d= -f2-')` dans une commande.
- Préciser toujours où se lance une commande : sur le **Mac** (en local) ou sur le **serveur** (`ssh agent`).
- Pousser, fusionner, déployer ou supprimer une branche seulement après le oui explicite de l'utilisateur.
- `make check` (lint, types, contrats d'import, tests, gitleaks) doit être vert avant tout commit.

## Usine logicielle

Les fonctionnalités se construisent avec l'usine `agentic-factory` (`/factory-run <fonctionnalité>`), dans une session Claude Code ouverte à la racine du dépôt. Ne jamais modifier `state.json`, la ligne `Status:` d'un ticket, les tests d'un commit rouge, ni `.git/`.

## Production

- Serveur Hetzner, alias `ssh agent` (utilisateur `deploy`), projet dans `~/kanban-agent`, derrière Caddy (HTTPS automatique). Le nom de domaine public est la variable `DOMAIN` du `.env` du serveur.
- `~/kanban-agent` est un **clone Git** du dépôt (clé de déploiement en lecture seule), en HEAD détaché sur le commit déployé. Chaque CI verte sur `main` déploie automatiquement (`.github/workflows/deploy.yml`) : fusionner dans `main`, c'est déployer. À la main : `make deploy` sur le Mac ; revenir en arrière : `make deploy REF=<commit>`. Les deux passent par `~/bin/kanban-deploy` (`scripts/deploy-hook.sh`), seule commande permise à la clé SSH de GitHub Actions. Ne jamais modifier le clone à la main ni y copier de fichiers avec `scp` : le script refuse un clone modifié.
- Le projet Compose s'appelle `agent-hetzner` (`name:` dans `docker-compose.yml`) : ses volumes `agent-hetzner_*` ne dépendent pas du nom du dossier. Ne pas retirer ce `name:`.
- La base du Kanban vit dans le volume `kanban-data` : ne jamais lancer `docker compose down -v`, qui le supprime. Sauvegarde : `sqlite3 /data/kanban.db ".backup <copie>"`.

## Notes personnelles

@~/dev/notes/kanban-agent.md
