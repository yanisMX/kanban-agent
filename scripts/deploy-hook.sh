#!/usr/bin/env bash
# Point d'entrée unique du déploiement sur le serveur, installé une fois dans ~/bin/kanban-deploy.
#
# - Clé SSH de GitHub Actions : commande forcée dans authorized_keys, le SHA arrive
#   dans SSH_ORIGINAL_COMMAND. Cette clé ne peut rien lancer d'autre que ce script.
# - make deploy (Mac) : ssh agent "~/bin/kanban-deploy <sha>".
#
# Il ne fait confiance à rien de ce qu'il reçoit : SHA complet exigé, commit de origin/main
# seulement. Il exécute ensuite scripts/server-deploy.sh tel qu'il est DANS ce commit.
set -euo pipefail

sha="${1:-${SSH_ORIGINAL_COMMAND:-}}"
if [[ ! "$sha" =~ ^[0-9a-f]{40}$ ]]; then
  echo "deploy : SHA complet attendu (40 caractères hexadécimaux)" >&2
  exit 2
fi

cd ~/kanban-agent
git fetch --quiet origin
if ! git merge-base --is-ancestor "$sha" origin/main; then
  echo "deploy : refus, ${sha:0:7} n'est pas dans origin/main" >&2
  exit 1
fi

# Lu depuis Git et passé par stdin : le script ne peut pas être remplacé pendant qu'il tourne
# (le checkout modifie les fichiers du dossier, pas ce flux).
git show "$sha:scripts/server-deploy.sh" | bash -s -- "$sha"
