#!/usr/bin/env bash
# Partie serveur du déploiement. Ne se lance pas à la main : /home/deploy/bin/kanban-deploy
# (scripts/deploy-hook.sh) l'exécute par stdin, verrou pris, .env écrit, et <sha> vérifié
# comme commit de origin/main.
set -euo pipefail

sha="$1"
short="${sha:0:7}"
fail() { echo "deploy : $*" >&2; exit 1; }

cd ~/kanban-agent

# La prod doit rester exactement un commit : un clone modifié à la main est refusé.
# (.env est ignoré par Git : il n'apparaît pas ici.)
if [ -n "$(git status --porcelain)" ]; then
  git status --short >&2
  fail "refus, modifications locales sur le serveur"
fi

domain="$(sed -n 's/^DOMAIN=//p' .env)"
[ -n "$domain" ] || fail "refus, DOMAIN absent du .env"

previous="$(git rev-parse HEAD)"
echo "deploy : ${previous:0:7} -> $short"
git checkout --quiet --detach "$sha"
docker compose up -d --build

# Vérification de bout en bout, par HTTPS (Caddy compris). Pas de retour arrière automatique :
# la panne peut venir d'ailleurs que du code (Caddy, DNS, certificat).
for _ in $(seq 1 30); do
  if curl -fsS --max-time 5 "https://$domain/health" >/dev/null 2>&1; then
    echo "deploy : $short en production, /health répond"
    # Sondes du pare-feu, lancées dans le conteneur agent. Pas de retour arrière automatique.
    if ! probes="$(timeout 60 docker compose exec -T agent python -I - deploy < scripts/egress_probe.py)"; then
      failed="$(printf '%s' "$probes" | grep -oE '"[A-Za-z_]+": \{"ok": false' | cut -d'"' -f2 | tr '\n' ' ' || true)"
      [ -n "$failed" ] || fail "les sondes du pare-feu n'ont pas pu s'exécuter ($short tourne quand même)"
      fail "sonde du pare-feu en échec : $failed($short tourne quand même)"
    fi
    echo "deploy : sondes du pare-feu passées"
    # Le dernier commit déployé avec succès : le point d'entrée refuse ensuite tout commit plus ancien.
    printf '%s\n' "$sha" > "$HOME/.kanban-deployed.new"
    mv "$HOME/.kanban-deployed.new" "$HOME/.kanban-deployed"
    # Le point d'entrée vit hors du clone : il se met à jour depuis le commit déployé,
    # par un renommage atomique (le script en cours d'exécution garde l'ancien fichier).
    install -m 755 scripts/deploy-hook.sh "$HOME/bin/kanban-deploy.new"
    mv "$HOME/bin/kanban-deploy.new" "$HOME/bin/kanban-deploy"
    echo "deploy : point d'entrée à jour"
    exit 0
  fi
  sleep 2
done
echo "deploy : /health ne répond pas après 60 s (${previous:0:7} tournait avant)." >&2
echo "deploy : pour revenir en arrière, git revert sur main puis push : la CI verte redéploie." >&2
exit 1
