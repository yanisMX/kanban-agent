# kanban-agent

[![CI](https://github.com/yanisMX/kanban-agent/actions/workflows/ci.yml/badge.svg)](https://github.com/yanisMX/kanban-agent/actions/workflows/ci.yml)

> Le badge s'affiche quand le dépôt est public ; tant qu'il est privé, l'image reste vide pour un visiteur non connecté. La CI (`make check` : formatage, lint, types stricts, contrats d'imports, recherche de secrets, puis `pytest`) tourne à chaque push et à chaque pull request.

Un **Kanban agentique** : un tableau dont les cartes décrivent des demandes de travail, réalisées plus tard par des agents spécialisés. Le dépôt contient deux choses :

1. **Le serveur MCP Kanban** (`app/kanban/`, étape 1) : le tableau, ses règles et sa porte d'entrée MCP, utilisables aujourd'hui depuis Claude Code.
2. **L'API agent sur Hetzner** (`app/main.py`) : le socle d'origine, une API HTTP qui fait tourner un agent Claude dans un conteneur. Le serveur MCP n'en dépend pas et ne la modifie pas.

La langue du domaine (carte, statut, déplacement, rejet, Échec, acquittement, verrou, acteur…) est fixée par [`GLOSSARY.md`](GLOSSARY.md).

---

## Serveur MCP Kanban

Un serveur [MCP](https://modelcontextprotocol.io) local, lancé en **stdio** par Claude Code, qui expose un tableau Kanban stocké dans **SQLite**. Depuis Claude Code, on crée une carte Rapport, on la liste, on la lit, on la modifie, on la déplace et on la commente, en langage naturel. Les règles du tableau sont appliquées par le serveur : une valeur hors liste, un déplacement interdit ou une action sur une carte verrouillée reçoit un **refus** avec un message qui explique quoi faire, et rien n'est écrit.

Aucun agent n'est déclenché à cette étape : on construit le tableau, ses règles et sa porte d'entrée.

### Les 6 outils

| Outil | Rôle |
|---|---|
| `list_cards(status?, role?)` | Liste les cartes, par identifiant croissant, avec filtres facultatifs sur le statut et le rôle (lecture seule). |
| `get_card(id)` | Lit une carte et son fil de commentaires, dans l'ordre chronologique (lecture seule). |
| `create_card(role, title, description, params, workflow_override?, max_budget_usd?)` | Crée une carte, placée « À faire ». |
| `update_card(id, changes)` | Modification des champs éditables : `title`, `description`, `params` (fusionnés champ à champ puis revalidés), `workflow_override`, `max_budget_usd`. Jamais le statut. |
| `move_card(id, status)` | Déplacement selon la machine à états ; un déplacement interdit renvoie les statuts possibles. |
| `add_comment(id, body)` | Ajoute un commentaire, signé de l'acteur de la connexion. |

Il n'y a volontairement **aucun outil de suppression**, ni d'ouverture ou de clôture d'exécution : un client MCP ne peut ni détruire de données, ni lever un verrou, ni falsifier l'historique des exécutions.

**Paramètres d'une carte Rapport** (`role = "report"`), tous obligatoires :

| Champ | Valeurs |
|---|---|
| `task_type` (type de tâche) | `create_report`, `benchmark`, `market_study`, `case_study` |
| `subject`, `goal`, `audience` | texte, 1 à 1 000 caractères |
| `depth` | `summary`, `in_depth` |
| `output_format` | `md`, `pdf`, `docx` |

Le titre fait au plus 200 caractères, la description, la surcharge de workflow et un commentaire au plus 10 000 ; le budget `max_budget_usd`, s'il est fourni, est strictement positif et fini (vide = limite du serveur).

### La machine à états

Une carte a un **statut** parmi `todo` (À faire), `in_progress` (En cours), `needs_info` (Besoin de précisions), `in_review` (En revue) et `done` (Terminé). Le **déplacement** est le seul moyen de changer de statut :

```
todo         -> in_progress
in_progress  -> needs_info | in_review
needs_info   -> todo | in_progress
in_review    -> done                    approbation
in_review    -> in_progress             rejet : une correction de plus
```

- **Rejet et Échec.** Chaque rejet (« En revue » → « En cours ») incrémente `revision_count`. Une carte admet deux corrections : le troisième rejet est accepté, mais il pose le badge **Échec** avec la raison `too_many_rejections`.
- **Échec.** L'Échec est un badge, pas une colonne. Ses raisons sont codifiées : `error`, `budget_exceeded`, `max_turns`, `too_many_rejections`, `interrupted`. Une carte en Échec refuse tout déplacement sauf l'**acquittement** vers `todo` ou `in_progress`, qui efface le badge et remet le compteur à zéro. Avant d'acquitter, on peut relever son budget ou corriger ses paramètres.
- **Modification.** Permise seulement « À faire », « Besoin de précisions » ou en Échec.
- **Verrou.** Une carte qui a une exécution en cours refuse tout déplacement et toute modification. Au démarrage, le serveur fait le **nettoyage** : toute exécution restée en cours passe en échec et sa carte prend le badge Échec `interrupted`, pour qu'aucune carte ne reste verrouillée pour toujours.
- `done` est terminal. Toute autre demande reçoit un refus.

### Architecture : un cœur pur, deux adaptateurs minces

```
Claude Code / MCP Inspector
        │  JSON-RPC sur stdio (arguments produits par un LLM : non fiables)
        ▼
app/kanban/mcp_server.py      adaptateur MCP : identité lue au lancement, 6 outils, refus → erreurs d'outil
        │
        ▼
app/kanban/board.py           cœur : Board (validation, machine à états, Échec, verrou, acteur)
app/kanban/model.py           types : modèles Pydantic des cartes, commentaires, exécutions
app/kanban/errors.py          erreurs métier, messages en français
        │  port Store / Transaction
        ▼
app/kanban/sqlite_store.py    adaptateur SQLite : schéma, WAL, transactions, SQL paramétré
        │
        ▼
fichier SQLite (KANBAN_DB)
```

Toutes les règles vivent dans le **cœur**, qui ne connaît ni MCP, ni SQLite, ni le système de fichiers. Les prochaines portes d'entrée (API HTTP, interface web, orchestrateurs d'agents) réutiliseront le même cœur, donc les mêmes règles et les mêmes messages.

Garanties, et ce qui les vérifie :

| Garantie | Vérifiée par |
|---|---|
| Le cœur est pur : il n'importe ni `sqlite3`, ni `os`, ni `mcp`, ni aucun adaptateur. | Contrat import-linter (`make lint`). |
| L'acteur vient de la connexion (`KANBAN_ACTOR`, fixé au lancement), jamais d'un argument : aucun outil n'accepte d'auteur. Sans acteur connu, le serveur refuse de démarrer. | Tests de l'adaptateur MCP. |
| Toute règle qui vérifie puis écrit (verrou, transition, compteur) tient dans une seule transaction d'écriture (`BEGIN IMMEDIATE`) ; un refus n'écrit rien. Deux ouvertures d'exécution simultanées sur une carte n'en créent qu'une. | Tests sur base fichier, deux connexions concurrentes. |
| Requêtes SQL paramétrées uniquement ; contraintes `CHECK` et index unique en défense en profondeur. | Tests du cœur (titre piégé relu à l'identique). |
| Les cartes et commentaires persistent entre deux lancements ; la base est en mode WAL. | Tests sur base fichier. |
| Rien n'est écrit sur la sortie standard, qui porte le protocole ; seules les erreurs métier traversent vers le modèle, sans SQL ni chemin ni trace. | Revue de sécurité. |

Les tests passent par les interfaces publiques : `Board` sur une base en mémoire (une base neuve par test), `open_board` sur un fichier temporaire, et `create_server` pour l'adaptateur MCP, appelé en mémoire sans stdio.

### Lancer et tester

Prérequis : Python 3.11 ou plus, [uv](https://docs.astral.sh/uv/), et pour `make check` [gitleaks](https://github.com/gitleaks/gitleaks). Depuis la racine du dépôt :

```bash
uv sync                  # installe les dépendances
uv run pytest            # tous les tests
make check               # les contrôles de la CI, dans le même ordre
```

Configuration, par variables d'environnement :

| Variable | Rôle |
|---|---|
| `KANBAN_ACTOR` | **Obligatoire.** L'acteur de la connexion : `user`, `triage`, `worker` ou `reviewer`. Depuis Claude Code, c'est `user`. |
| `KANBAN_DB` | Facultatif. Chemin du fichier SQLite ; par défaut `~/.kanban-agent/kanban.db`, hors du dépôt. Le dossier est créé s'il manque. |

Sans `KANBAN_ACTOR`, le serveur refuse de démarrer, écrit la raison sur la sortie d'erreur et sort avec le code 1 :

```bash
uv run python -m app.kanban
# Acteur inconnu : None. Acteurs connus : user, triage, worker, reviewer.
```

### Inspecter le serveur avec MCP Inspector

[MCP Inspector](https://github.com/modelcontextprotocol/inspector) (Node.js requis) lance le serveur et affiche ses outils dans le navigateur. Avec une base d'essai, pour ne pas toucher au vrai tableau :

```bash
npx @modelcontextprotocol/inspector \
  -e KANBAN_ACTOR=user -e KANBAN_DB=/tmp/kanban-essai.db \
  -- uv run --directory "$PWD" python -m app.kanban
```

Dans l'onglet **Tools**, *List Tools* affiche exactement les 6 outils, chacun avec sa description.

### Brancher le serveur sur Claude Code

Depuis la racine du dépôt, une seule fois :

```bash
claude mcp add kanban --scope user \
  -e KANBAN_ACTOR=user \
  -e KANBAN_DB="$HOME/.kanban-agent/kanban.db" \
  -- "$(command -v uv)" run --directory "$PWD" python -m app.kanban
```

- `--scope user` rend le tableau disponible dans toutes les sessions Claude Code ; sans cette option, il ne l'est que dans le dossier courant.
- `KANBAN_ACTOR=user` fixe l'identité de la connexion : chaque commentaire sera signé `user`. Le modèle ne peut pas la changer.
- `KANBAN_DB` fixe le chemin de la base (ici, la valeur par défaut, écrite explicitement).
- `"$(command -v uv)"` et `"$PWD"` sont remplacés par des chemins absolus à l'enregistrement, pour que Claude Code trouve `uv` et le dépôt quel que soit le dossier où il est lancé.

Vérifier : `claude mcp list` doit indiquer `kanban` connecté ; dans une session, `/mcp` montre ses 6 outils. Puis, en langage naturel :

> Crée une carte benchmark « Hébergeurs VPS européens », au format PDF, pour choisir un hébergeur, à destination de l'équipe technique, en version résumée. Liste les cartes, passe-la en cours, ajoute le commentaire « Comparer aussi les prix IPv4 », puis passe-la en Terminé.

Le dernier déplacement est refusé : depuis « En cours », seuls « Besoin de précisions » et « En revue » sont possibles, et Claude Code l'explique avec le message du serveur.

Chaque session Claude Code lance son propre processus serveur ; tous partagent le même fichier de base. Les fichiers `*.db` et leurs fichiers WAL sont ignorés par Git.

---

## Agent Claude sur Hetzner (Docker + SSH)

Une petite API qui fait tourner un agent **Claude Agent SDK** dans un conteneur Docker, derrière
**Caddy** (HTTPS automatique), déployée sur un serveur **Hetzner Cloud** que tu pilotes en SSH.

```
Internet ──HTTPS──▶ Caddy :443 ──réseau Docker interne──▶ agent :8000 (FastAPI + Agent SDK)
                                                              │
                                                              ├─ /work/<job_id>/   fichiers créés par l'agent
                                                              └─ appelle api.anthropic.com
```

### Contenu du projet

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

### Étape 1 — Tester en local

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

### Étape 2 — Créer une clé SSH (une seule fois, sur ton laptop)

```bash
ssh-keygen -t ed25519 -C "ton-email"
cat ~/.ssh/id_ed25519.pub      # la clé PUBLIQUE, c'est elle que tu donnes à Hetzner
```

La clé privée (`id_ed25519`, sans `.pub`) ne quitte jamais ton laptop.

---

### Étape 3 — Créer le serveur sur Hetzner Cloud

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

### Étape 4 — Première connexion et sécurisation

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

### Étape 5 — Installer Docker sur le serveur

```bash
curl -fsSL https://get.docker.com | sudo sh
sudo usermod -aG docker deploy
exit                      # puis reconnecte-toi pour que le groupe docker soit pris en compte
ssh agent
docker run --rm hello-world
```

---

### Étape 6 — Envoyer le projet

**Option simple (pour commencer)** — depuis ton laptop, dans le dossier parent du projet :

```bash
scp -r agent-hetzner agent:~/
```

(`.env` n'est pas un problème ici : tu vas le créer directement sur le serveur.)

**Option propre (ensuite)** — pousse le projet sur un repo GitHub privé, puis sur le serveur :
`git clone git@github.com:toi/agent-hetzner.git`. Pour un repo privé, ajoute une *deploy key*
(clé SSH générée sur le serveur, en lecture seule) dans les réglages du repo.

---

### Étape 7 — Configurer et lancer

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

### Au quotidien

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

### Sécurité et coûts : à lire

- **Limite de dépense** : fixe une limite mensuelle dans la console Anthropic. `MAX_BUDGET_USD`
  plafonne chaque tâche, mais pas le nombre de tâches.
- **Le token est ta seule protection** sur `/run` : long, aléatoire, jamais dans le code ni sur GitHub.
- **L'agent a l'outil `Bash`** dans le conteneur. Il peut donc lire ses propres variables
  d'environnement, y compris `ANTHROPIC_API_KEY`. Acceptable pour un projet perso avec toi comme
  seul utilisateur ; pour ouvrir le service à d'autres, retire `Bash` de `allowed_tools` dans
  `app/main.py`, ou passe au modèle « proxy qui injecte la clé » de la doc *Secure deployment*.
- Le dossier `/work` grossit à chaque tâche : purge-le de temps en temps
  (`docker compose exec agent sh -c 'rm -rf /work/*'`).

### Pour aller plus loin

1. Déploiement automatique : une GitHub Action qui se connecte en SSH et lance
   `git pull && docker compose up -d --build` à chaque push.
2. Streaming : renvoyer les messages de l'agent au fil de l'eau (Server-Sent Events / WebSocket).
3. Un conteneur **par tâche** (modèle éphémère) pour une isolation totale.
4. Persister les sessions avec un `SessionStore` pour reprendre une conversation.
5. Observabilité : variables OpenTelemetry (`CLAUDE_CODE_ENABLE_TELEMETRY=1`, etc.).

Doc de référence : <https://code.claude.com/docs/en/agent-sdk/hosting>
