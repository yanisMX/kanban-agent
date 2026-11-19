#!/usr/bin/env bash
# Partie serveur du déploiement. Ne se lance pas à la main : ~/bin/kanban-deploy (deploy-hook.sh)
# l'exécute par stdin, après avoir vérifié que <sha> est un commit de origin/main.
set -euo pipefail

sha="$1"
short="${sha:0:7}"
fail() { echo "deploy : $*" >&2; exit 1; }

cd ~/kanban-agent

# Un seul déploiement à la fois (GitHub Actions et make deploy peuvent se croiser).
exec 9>"$HOME/.kanban-deploy.lock"
flock -n 9 || fail "refus, un autre déploiement est en cours"

# La prod doit rester exactement un commit : un clone modifié à la main est refusé.
if [ -n "$(git status --porcelain)" ]; then
  git status --short >&2
  fail "refus, modifications locales sur le serveur"
fi

previous="$(git rev-parse HEAD)"
echo "deploy : ${previous:0:7} -> $short"
git checkout --quiet --detach "$sha"
docker compose up -d --build

# Vérification de bout en bout, par HTTPS (Caddy compris). Pas de retour arrière automatique :
# la panne peut venir d'ailleurs que du code (Caddy, DNS, certificat).
domain="$(grep '^DOMAIN=' .env | cut -d= -f2-)"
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
