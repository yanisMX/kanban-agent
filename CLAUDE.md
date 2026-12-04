# kanban-agent — instructions pour Claude

Kanban agentique : déplacer une carte lance un agent (Claude Agent SDK) qui réalise la tâche et lit ou écrit le tableau par MCP. Présentation, installation et choix techniques : `README.md` ; architecture : `docs/architecture.md` ; vocabulaire : `GLOSSARY.md` ; règles de code : `docs/standards.md`.

## Règles

- **`.env` contient des secrets** : ne jamais l'afficher, le commiter ni le copier ailleurs. Les valeurs de production vivent dans les secrets GitHub du dépôt (le workflow de déploiement en fabrique le `.env` du serveur) : un secret s'écrit sans être affiché, par exemple `openssl rand -hex 32 | gh secret set NOM`. Le jeton `user` du Mac est dans le trousseau macOS (`security find-generic-password -s kanban-token-user -w`).
- Préciser toujours où se lance une commande : sur le **Mac** (en local), dans **GitHub Actions**, ou sur le **serveur**.
- Pousser, fusionner ou déployer seulement après le oui explicite de l'utilisateur.
- Une branche fusionnée dans `main`, avec la CI de `main` verte, se supprime aussitôt, en local (`git branch -d`) et sur GitHub, sans redemander. Supprimer une branche non fusionnée demande le oui explicite.
- `make check` (lint, types, contrats d'import, tests, gitleaks) doit être vert avant tout commit.

## Usine logicielle

Les fonctionnalités se construisent avec l'usine `agentic-factory` (`/factory-run <fonctionnalité>`), dans une session Claude Code ouverte à la racine du dépôt. Ne jamais modifier `state.json`, la ligne `Status:` d'un ticket, les tests d'un commit rouge, ni `.git/`.

## Production

- **La production ne se modifie que par le pipeline** : push sur `main`, CI verte, puis `.github/workflows/deploy.yml` déploie ce commit. Jamais de déploiement, de copie de fichiers ni d'édition du `.env` par `ssh`/`scp` depuis le Mac. Revenir en arrière : `git revert` sur `main`.
- Serveur Hetzner (utilisateur `deploy`), projet dans `~/kanban-agent`, derrière Caddy (HTTPS automatique). Adresse et empreinte : secrets `DEPLOY_HOST` et `DEPLOY_KNOWN_HOSTS` ; domaine : variable GitHub `DOMAIN`. Un serveur neuf s'installe avec `deploy/cloud-init.yml` (voir README, « Changer de serveur »).
- `~/kanban-agent` est un **clone Git** en HEAD détaché sur le commit déployé, lu avec le jeton éphémère du job (aucune clé GitHub sur le serveur). La clé SSH de GitHub Actions ne peut lancer que `/home/deploy/bin/kanban-deploy` (copie de `scripts/deploy-hook.sh`, aussi embarquée dans `deploy/cloud-init.yml` : les tests vérifient qu'elles sont identiques). Le déploiement refuse un clone modifié à la main.
- **Pare-feu de sortie** : le conteneur `agent` vit seul sur le réseau Docker `interne` (`internal: true`), sans route ni DNS externe. Sa seule sortie est le service `proxy` (`app/egress/proxy.py`, port 3128, non publié) : `CONNECT` vers 443 seul, adresses non globales refusées, une ligne de log par refus, lue par `gh workflow run logs.yml`. Proxy arrêté : rien ne sort. Ne jamais rattacher `agent` au réseau `default`, ni lui poser `dns:` ou un port. Chaque déploiement vérifie le pare-feu par des sondes (`scripts/egress_probe.py`) après `/health`. Inviter un proche n'est permis qu'une fois ce pare-feu déployé et son critère 23 vérifié (README, « Le pare-feu de sortie du conteneur »).
- Le projet Compose s'appelle `agent-hetzner` (`name:` dans `docker-compose.yml`) : ses volumes `agent-hetzner_*` ne dépendent pas du nom du dossier. Ne pas retirer ce `name:`.
- La base du Kanban vit dans le volume `kanban-data` : ne jamais lancer `docker compose down -v`, qui le supprime. Sauvegarde : `sqlite3 /data/kanban.db ".backup <copie>"`.

## Notes personnelles

@~/dev/notes/kanban-agent.md
