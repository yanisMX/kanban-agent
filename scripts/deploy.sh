#!/usr/bin/env bash
# Déploie un commit de main sur le serveur. Se lance sur le Mac : make deploy [REF=<commit>]
#
# Le serveur est un clone Git (clé de déploiement en lecture seule) : il se place
# sur le commit exact, puis reconstruit les conteneurs. Rien n'est copié depuis le Mac.
set -euo pipefail

HOST="${DEPLOY_HOST:-agent}"       # alias SSH du serveur
DIR="${DEPLOY_DIR:-kanban-agent}"  # dossier du clone, relatif au home du serveur
REF="${1:-origin/main}"

fail() { echo "deploy : $*" >&2; exit 1; }

# 1. Le commit à déployer, résolu sur le Mac.
git fetch --quiet origin
sha="$(git rev-parse --verify --quiet "${REF}^{commit}")" || fail "commit inconnu : $REF"
short="${sha:0:7}"

# 2. Porte 1 : seul un commit de main part en production, pas une branche non fusionnée.
git merge-base --is-ancestor "$sha" origin/main \
  || fail "refus : $short n'est pas dans origin/main (pousse et fusionne d'abord)"

# 3. Porte 2 : la CI doit être verte sur ce commit précis.
ci="$(gh run list --commit "$sha" --workflow ci.yml --limit 1 --json conclusion -q '.[0].conclusion // ""')"
[ "$ci" = "success" ] || fail "refus : CI de $short = '${ci:-absente ou en cours}' (attendu : success)"

# 4. Le commit qui tourne avant, pour pouvoir revenir en arrière.
previous="$(ssh "$HOST" "git -C ~/$DIR rev-parse HEAD")"
echo "deploy : ${previous:0:7} -> $short"

# 5. Sur le serveur : refus si quelqu'un a modifié le clone à la main, puis bascule.
ssh "$HOST" bash -s -- "$DIR" "$sha" <<'REMOTE'
set -euo pipefail
cd ~/"$1"
if [ -n "$(git status --porcelain)" ]; then
  echo "deploy : refus, modifications locales sur le serveur :" >&2
  git status --short >&2
  exit 1
fi
git fetch --quiet origin
git checkout --quiet --detach "$2"
docker compose up -d --build
REMOTE

# 6. Vérification de bout en bout, par HTTPS (Caddy compris). En cas d'échec : pas de
#    retour arrière automatique, la panne peut venir d'ailleurs que du code.
domain="$(ssh "$HOST" "grep '^DOMAIN=' ~/$DIR/.env | cut -d= -f2-")"
for _ in $(seq 1 30); do
  if curl -fsS --max-time 5 "https://$domain/health" >/dev/null 2>&1; then
    echo "deploy : $short en production, /health répond"
    exit 0
  fi
  sleep 2
done
echo "deploy : /health ne répond pas après 60 s." >&2
echo "deploy : pour revenir en arrière : make deploy REF=$previous" >&2
exit 1
