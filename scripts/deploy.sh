#!/usr/bin/env bash
# Déploiement manuel depuis le Mac : make deploy [REF=<commit>]
# (le déploiement automatique, lui, part de .github/workflows/deploy.yml).
#
# Vérifie les deux portes côté Mac, puis appelle le point d'entrée du serveur,
# ~/bin/kanban-deploy (scripts/deploy-hook.sh), qui revérifie et déploie.
set -euo pipefail

HOST="${DEPLOY_HOST:-agent}"   # alias SSH du serveur
REF="${1:-origin/main}"

fail() { echo "deploy : $*" >&2; exit 1; }

git fetch --quiet origin
sha="$(git rev-parse --verify --quiet "${REF}^{commit}")" || fail "commit inconnu : $REF"
short="${sha:0:7}"

# Porte 1 : seul un commit de main part en production, pas une branche non fusionnée.
git merge-base --is-ancestor "$sha" origin/main \
  || fail "refus : $short n'est pas dans origin/main (pousse et fusionne d'abord)"

# Porte 2 : la CI doit être verte sur ce commit précis (SHA complet : un SHA court ne trouve rien).
ci="$(gh run list --commit "$sha" --workflow ci.yml --limit 1 --json conclusion -q '.[0].conclusion // ""')"
[ "$ci" = "success" ] || fail "refus : CI de $short = '${ci:-absente ou en cours}' (attendu : success)"

ssh "$HOST" "~/bin/kanban-deploy $sha"
