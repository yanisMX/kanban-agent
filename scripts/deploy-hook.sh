#!/usr/bin/env bash
# Point d'entrée unique de GitHub Actions sur le serveur : /home/deploy/bin/kanban-deploy.
# Installé par deploy/cloud-init.yml (qui en contient une copie identique, vérifiée par les tests).
#
# Seul appelant : GitHub Actions, par une clé SSH dont la commande forcée est ce script.
# SSH_ORIGINAL_COMMAND choisit l'une de trois commandes, sans aucun paramètre libre :
#   - backup : écrit sur stdout une copie cohérente de la base (workflow Backup) ;
#   - logs   : écrit sur stdout les 300 dernières lignes des conteneurs (workflow Logs) ;
#   - <SHA>  : déploie ce commit (workflow Deploy). Le reste de ce commentaire décrit ce cas.
# Il ne fait confiance à rien de ce qu'il reçoit :
#   - SSH_ORIGINAL_COMMAND : le SHA complet du commit à déployer ;
#   - stdin, ligne 1 : un jeton GitHub éphémère (lecture du dépôt, valable le temps du job) ;
#   - stdin, la suite : le .env, une ligne NOM=valeur par variable.
# Il exécute ensuite scripts/server-deploy.sh tel qu'il est DANS ce commit.
set -euo pipefail

REPO_URL="https://github.com/yanisMX/kanban-agent.git"
DIR="$HOME/kanban-agent"

fail() { echo "deploy : $*" >&2; exit 1; }

cmd="${SSH_ORIGINAL_COMMAND:-}"

case "$cmd" in
  backup)
    # Attend un éventuel déploiement en cours plutôt que d'échouer (la sauvegarde est planifiée).
    exec 9>"$HOME/.kanban-deploy.lock"
    flock -w 600 9 || fail "refus, un déploiement bloque la sauvegarde depuis 10 minutes"
    cd "$DIR"
    # .backup donne une copie cohérente même en WAL ; elle passe par /tmp du conteneur.
    docker compose exec -T agent sh -c \
      'sqlite3 /data/kanban.db ".backup /tmp/kanban-backup.db" && cat /tmp/kanban-backup.db; rc=$?; rm -f /tmp/kanban-backup.db; exit $rc'
    exit
    ;;
  logs)
    cd "$DIR"
    docker compose logs --tail 300 --no-color --timestamps
    exit
    ;;
esac

sha="$cmd"
[[ "$sha" =~ ^[0-9a-f]{40}$ ]] || fail "commande inconnue : backup, logs ou un SHA complet (40 caractères hexadécimaux)"

IFS= read -r token || fail "jeton GitHub absent"
# Le format des jetons GitHub évolue : on n'exige que des caractères visibles, sans espace ni
# caractère de contrôle. Le jeton ne passe jamais par un shell, seulement par base64.
[[ "$token" =~ ^[[:graph:]]{20,4096}$ ]] || fail "jeton GitHub mal formé (${#token} caractères)"
env_content="$(cat)"

# Un seul déploiement à la fois. Le verrou est hérité par server-deploy.sh.
exec 9>"$HOME/.kanban-deploy.lock"
flock -n 9 || fail "refus, un autre déploiement est en cours"

# Le jeton passe par l'environnement de git (GIT_CONFIG_*), jamais par la ligne de commande
# ni par un fichier : il n'est écrit nulle part sur le serveur.
auth="$(printf 'x-access-token:%s' "$token" | base64 -w0)"
git_auth() {
  GIT_CONFIG_COUNT=1 GIT_CONFIG_KEY_0=http.extraheader \
    GIT_CONFIG_VALUE_0="AUTHORIZATION: basic $auth" git "$@"
}

if [ ! -d "$DIR/.git" ]; then
  git_auth clone --quiet "$REPO_URL" "$DIR"   # premier déploiement d'un serveur neuf
fi
cd "$DIR"
git remote set-url origin "$REPO_URL"
git_auth fetch --quiet origin
git merge-base --is-ancestor "$sha" origin/main || fail "refus, ${sha:0:7} n'est pas dans origin/main"

# Deux fusions rapprochées lancent deux CI dont l'ordre d'arrivée varie : un commit plus ancien
# que celui en production n'est jamais redéployé (la prod reculerait sans erreur). Le même
# commit reste accepté (changement de secret), et un retour arrière passe par git revert,
# qui crée un commit plus récent.
deployed="$(cat "$HOME/.kanban-deployed" 2>/dev/null || true)"
if [[ "$deployed" =~ ^[0-9a-f]{40}$ && "$deployed" != "$sha" ]] \
  && git merge-base --is-ancestor "$sha" "$deployed"; then
  echo "deploy : ${sha:0:7} est antérieur au commit en production (${deployed:0:7}) : ignoré"
  exit 0
fi

# Le .env : seuls les noms déclarés dans le .env.example du commit visé sont acceptés.
allowed="$(git show "$sha:.env.example" | sed -n 's/^\([A-Z][A-Z0-9_]*\)=.*/\1/p')"
[ -n "$env_content" ] || fail "refus, .env vide"
while IFS= read -r line; do
  [[ "$line" =~ ^([A-Z][A-Z0-9_]*)=[^[:cntrl:]]*$ ]] || fail "refus, ligne de .env mal formée"
  grep -qx "${BASH_REMATCH[1]}" <<<"$allowed" || fail "refus, variable inconnue : ${BASH_REMATCH[1]}"
done <<<"$env_content"
umask 077
printf '%s\n' "$env_content" > .env.new
mv .env.new .env

# Lu depuis Git et passé par stdin : le script ne peut pas être remplacé pendant qu'il tourne.
git show "$sha:scripts/server-deploy.sh" | bash -s -- "$sha"
