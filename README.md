# Agent Claude sur Hetzner (Docker + SSH)

Une petite API qui fait tourner un agent **Claude Agent SDK** dans un conteneur Docker, derrière
**Caddy** (HTTPS automatique), déployée sur un serveur **Hetzner Cloud** que tu pilotes en SSH.

```
Internet ──HTTPS──▶ Caddy :443 ──réseau Docker interne──▶ agent :8000 (FastAPI + Agent SDK)
                                                              │
                                                              ├─ /work/<job_id>/   fichiers créés par l'agent
                                                              └─ appelle api.anthropic.com
```

## Contenu du projet

| Fichier | Rôle |
|---|---|
| `app/main.py` | L'API : `POST /run` lance un agent dans un dossier isolé, `GET /health` |
| `Dockerfile` | Image Python, utilisateur non-root, healthcheck |
| `docker-compose.yml` | L'agent (non exposé) + Caddy (seul à écouter sur 80/443) |
| `Caddyfile` | Reverse proxy + certificat HTTPS automatique |
| `.env.example` | Les variables à remplir (clé API, token, domaine, plafonds) |

Garde-fous déjà en place : token obligatoire sur `/run`, `max_turns` et `max_budget_usd` par tâche,
un dossier de travail par tâche, conteneur non-root, limite de RAM/CPU, agent jamais exposé en direct.

---

## Étape 1 — Tester en local

Prérequis : Docker Desktop (ou Docker Engine) installé.

```bash
cp .env.example .env
# Édite .env : ANTHROPIC_API_KEY, AGENT_TOKEN (openssl rand -hex 32), DOMAIN=localhost
docker compose up --build
```

Dans un autre terminal (`-k` car en local Caddy utilise un certificat auto-signé) :

```bash
curl -k https://localhost/health

curl -k https://localhost/run \
  -H "Authorization: Bearer TON_AGENT_TOKEN" \
  -H "Content-Type: application/json" \
  -d '{"prompt": "Crée un fichier fizzbuzz.py et exécute-le"}'
```

Tu dois recevoir un JSON avec `status`, `result`, `cost_usd` et la liste `files`.
Sans le bon token → `401`. C'est voulu.

---

## Étape 2 — Créer une clé SSH (une seule fois, sur ton laptop)

```bash
ssh-keygen -t ed25519 -C "ton-email"
cat ~/.ssh/id_ed25519.pub      # la clé PUBLIQUE, c'est elle que tu donnes à Hetzner
```

La clé privée (`id_ed25519`, sans `.pub`) ne quitte jamais ton laptop.

---

## Étape 3 — Créer le serveur sur Hetzner Cloud

Dans la console Hetzner Cloud → crée un projet → **Add Server** :

1. **Location** : Falkenstein ou Nuremberg (Allemagne), proches de la France.
2. **Image** : Ubuntu 24.04.
3. **Type** : un petit serveur **x86** (Shared vCPU, 2 vCPU / 4 Go de RAM suffit pour débuter).
   Préfère x86 aux serveurs ARM pour ce premier projet : le binaire Claude Code embarqué par le SDK
   et certaines dépendances sont plus sûrs sur x86.
4. **SSH keys** : colle ta clé publique. (Pas de mot de passe root par e-mail = plus sûr.)
5. **Firewalls** : crée un firewall avec les règles entrantes :
   - TCP 22 (SSH) — idéalement limité à ton IP
   - TCP 80 et 443 (HTTP/HTTPS, pour Caddy)
   - ICMP (ping, optionnel)
6. Crée le serveur et note son **adresse IPv4**.

> ⚠️ Utilise bien le **firewall Hetzner** (dans la console) plutôt que seulement `ufw` :
> Docker modifie lui-même iptables et un port publié par Docker passe **à travers** `ufw`.

---

## Étape 4 — Première connexion et sécurisation

```bash
ssh root@IP_DU_SERVEUR
```

Sur le serveur :

```bash
# Mises à jour
apt update && apt upgrade -y
apt install -y unattended-upgrades       # mises à jour de sécurité automatiques

# Un utilisateur à toi, avec sudo, qui reprend ta clé SSH
adduser deploy                           # choisis un mot de passe (pour sudo)
usermod -aG sudo deploy
rsync --archive --chown=deploy:deploy ~/.ssh /home/deploy
```

**Dans un NOUVEAU terminal**, vérifie que ça marche avant de continuer :

```bash
ssh deploy@IP_DU_SERVEUR
```

Puis, une fois connecté en `deploy`, interdis la connexion root et par mot de passe :

```bash
sudo nano /etc/ssh/sshd_config
#   PermitRootLogin no
#   PasswordAuthentication no
sudo systemctl restart ssh
```

> Garde ta session ouverte pendant que tu testes : si tu t'es trompé, tu peux encore corriger.
> En dernier recours, la console Hetzner a une console web (bouton `>_`).

Astuce : sur ton laptop, ajoute dans `~/.ssh/config` :

```
Host agent
    HostName IP_DU_SERVEUR
    User deploy
```

Ensuite `ssh agent` suffit.

---

## Étape 5 — Installer Docker sur le serveur

```bash
curl -fsSL https://get.docker.com | sudo sh
sudo usermod -aG docker deploy
exit                      # puis reconnecte-toi pour que le groupe docker soit pris en compte
ssh agent
docker run --rm hello-world
```

---

## Étape 6 — Envoyer le projet

**Option simple (pour commencer)** — depuis ton laptop, dans le dossier parent du projet :

```bash
scp -r agent-hetzner agent:~/
```

(`.env` n'est pas un problème ici : tu vas le créer directement sur le serveur.)

**Option propre (ensuite)** — pousse le projet sur un repo GitHub privé, puis sur le serveur :
`git clone git@github.com:toi/agent-hetzner.git`. Pour un repo privé, ajoute une *deploy key*
(clé SSH générée sur le serveur, en lecture seule) dans les réglages du repo.

---

## Étape 7 — Configurer et lancer

```bash
ssh agent
cd ~/agent-hetzner
cp .env.example .env
nano .env
```

Dans `.env` :

- `ANTHROPIC_API_KEY` : ta clé (crée-en une dédiée à ce serveur dans la console Anthropic).
- `AGENT_TOKEN` : `openssl rand -hex 32`.
- `DOMAIN` : ton domaine si tu en as un (avec un enregistrement DNS `A` vers l'IP du serveur),
  **sinon** l'IP avec des tirets + `.sslip.io`, ex. `203-0-113-42.sslip.io`.
  sslip.io résout ce nom vers ton IP, ce qui permet à Caddy d'obtenir un vrai certificat HTTPS.

```bash
chmod 600 .env                 # seul toi peux lire le fichier
docker compose up -d --build   # -d : tourne en arrière-plan, même après déconnexion
docker compose logs -f         # Ctrl+C pour quitter les logs (le service continue)
```

Teste **depuis ton laptop** (plus besoin de `-k`, le certificat est valide) :

```bash
curl https://203-0-113-42.sslip.io/health

curl https://203-0-113-42.sslip.io/run \
  -H "Authorization: Bearer TON_AGENT_TOKEN" \
  -H "Content-Type: application/json" \
  -d '{"prompt": "Écris un script qui liste les 10 premiers nombres premiers"}'
```

🎉 Ton agent tourne maintenant 24h/24, laptop éteint ou non.

---

## Au quotidien

| Action | Commande (dans `~/agent-hetzner`) |
|---|---|
| Voir les logs | `docker compose logs -f agent` |
| État des conteneurs | `docker compose ps` |
| Redéployer après une modif | `docker compose up -d --build` |
| Arrêter | `docker compose down` |
| Voir les fichiers d'une tâche | `docker compose exec agent ls /work/<job_id>` |
| Ressources utilisées | `docker stats` |
| Nettoyer les vieilles images | `docker image prune -f` |

Les volumes (`/work`, sessions, certificats) survivent à `down` / `up`.
`docker compose down -v` les **supprime** : à éviter sauf pour repartir de zéro.

---

## Sécurité et coûts : à lire

- **Limite de dépense** : fixe une limite mensuelle dans la console Anthropic. `MAX_BUDGET_USD`
  plafonne chaque tâche, mais pas le nombre de tâches.
- **Le token est ta seule protection** sur `/run` : long, aléatoire, jamais dans le code ni sur GitHub.
- **L'agent a l'outil `Bash`** dans le conteneur. Il peut donc lire ses propres variables
  d'environnement, y compris `ANTHROPIC_API_KEY`. Acceptable pour un projet perso avec toi comme
  seul utilisateur ; pour ouvrir le service à d'autres, retire `Bash` de `allowed_tools` dans
  `app/main.py`, ou passe au modèle « proxy qui injecte la clé » de la doc *Secure deployment*.
- Le dossier `/work` grossit à chaque tâche : purge-le de temps en temps
  (`docker compose exec agent sh -c 'rm -rf /work/*'`).

## Pour aller plus loin

1. Déploiement automatique : une GitHub Action qui se connecte en SSH et lance
   `git pull && docker compose up -d --build` à chaque push.
2. Streaming : renvoyer les messages de l'agent au fil de l'eau (Server-Sent Events / WebSocket).
3. Un conteneur **par tâche** (modèle éphémère) pour une isolation totale.
4. Persister les sessions avec un `SessionStore` pour reprendre une conversation.
5. Observabilité : variables OpenTelemetry (`CLAUDE_CODE_ENABLE_TELEMETRY=1`, etc.).

Doc de référence : <https://code.claude.com/docs/en/agent-sdk/hosting>
