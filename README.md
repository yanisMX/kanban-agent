# kanban-agent

[![CI](https://github.com/yanisMX/kanban-agent/actions/workflows/ci.yml/badge.svg)](https://github.com/yanisMX/kanban-agent/actions/workflows/ci.yml)

> Le badge s'affiche quand le dépôt est public ; tant qu'il est privé, l'image reste vide pour un visiteur non connecté. La CI (`make check` : formatage, lint, types stricts, contrats d'imports, recherche de secrets, puis `pytest`) tourne à chaque push et à chaque pull request.

Un **Kanban agentique** : un tableau dont les cartes décrivent des demandes de travail, réalisées plus tard par des agents spécialisés. Le dépôt contient deux choses :

1. **Le tableau Kanban** (`app/kanban/`) : le tableau, ses règles et deux portes d'entrée MCP, avec les mêmes six outils.
   - En **stdio**, sur le poste (étape 1) : Claude Code lance le serveur, l'identité est fixée par `KANBAN_ACTOR`.
   - En **HTTP**, en ligne sous `/mcp` (étape 2) : chaque requête est authentifiée par un jeton, et l'identité se déduit du jeton.
2. **L'API agent sur Hetzner** (`app/main.py`) : le socle d'origine, une API HTTP qui fait tourner un agent Claude dans un conteneur.

En production, un seul processus sert les deux : `app/server.py` monte le tableau sous `/mcp` et l'API sur toutes les autres routes. L'API et le tableau ne s'importent pas l'un l'autre. Seule cette racine les assemble.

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

## Le tableau en ligne : MCP HTTP et authentification (étape 2)

Le même tableau, avec le même cœur et les mêmes six outils, est joignable en HTTPS à `https://2-29-182-174.sslip.io/mcp`. Il tourne sur le serveur Hetzner, dans le conteneur de l'API, derrière Caddy. Les agents de l'étape 3 tourneront sur ce serveur : il leur faut un tableau partagé, à une adresse réseau, et une identité **prouvée** plutôt que **déclarée**.

```
Claude Code (Mac) ──HTTPS──▶ Caddy :443 ──▶ agent :8000  app/server.py (un seul processus uvicorn)
                                              ├─ /mcp  ─▶ gardien (jeton → acteur, sinon 401)
                                              │            └─▶ SDK MCP (Host, Origin) ─▶ 6 outils ─▶ cœur ─▶ /data/kanban.db
                                              └─ le reste ─▶ API agent (app/main.py), inchangée
futurs agents (étape 3) ──http://127.0.0.1:8000/mcp──▶ même gardien, même règle
```

### Le modèle d'authentification

- **Un jeton par acteur.** Quatre jetons, rangés dans `.env` : `KANBAN_TOKEN_USER`, `KANBAN_TOKEN_TRIAGE`, `KANBAN_TOKEN_WORKER`, `KANBAN_TOKEN_REVIEWER`. Chaque requête envoie `Authorization: Bearer <jeton>`.
- **L'acteur est déduit du jeton, et de rien d'autre.** Aucun outil n'a de paramètre d'auteur. Le serveur ne lit aucun en-tête maison ni aucun champ du corps pour savoir qui agit. Un commentaire ajouté avec le jeton `worker` est signé `worker`, et un client ne peut pas se faire passer pour un autre en le déclarant.
- **Un gardien unique, avant le protocole.** Un middleware ASGI (`app/kanban/guard.py`) se place devant `/mcp`. Sans jeton, avec un jeton inconnu ou avec un autre schéma que `Bearer`, il répond lui-même `401 {"detail": "Jeton manquant ou invalide."}`. Il le fait sans lire le corps ni appeler le SDK MCP : un anonyme n'atteint jamais le code du protocole. Le jeton reçu est comparé en temps constant (`hmac.compare_digest`) à chacun des quatre, et chaque cause de refus reçoit la même réponse.
- **Aucune exception pour localhost.** Une requête venue de `127.0.0.1` sans jeton valide reçoit 401, comme une autre. Le gardien ignore l'adresse d'origine et `X-Forwarded-For`. Ainsi, un processus du conteneur ou une requête piégée (SSRF) n'obtient aucun privilège : le serveur ne joue pas le « député confus ». Les agents de l'étape 3 passeront par `http://127.0.0.1:8000/mcp`, chacun avec son propre jeton.
- **Protection du `Host` (DNS rebinding).** Pour une requête authentifiée, le SDK MCP n'accepte que deux en-têtes `Host` : la valeur de `DOMAIN` (ici `2-29-182-174.sslip.io`, transmise telle quelle par Caddy) et `127.0.0.1:8000`. Tout autre `Host` reçoit 421, y compris `localhost:8000`. Une `Origin` de navigateur autre que `https://<DOMAIN>` ou `http://127.0.0.1:8000` reçoit 403. Un site malveillant ne peut donc pas viser le serveur sous un autre nom.
- **Sans état.** Le transport tourne en `stateless_http=True` : chaque requête est authentifiée seule, et aucune session n'est gardée côté serveur. Une identité ne peut pas déborder d'une requête sur la suivante.
- **Refus de démarrer.** Le serveur refuse de démarrer si une configuration de jetons est dangereuse : un jeton manque ou est vide, fait moins de 32 caractères, ou est partagé par deux acteurs (un jeton désignerait alors deux identités). Le message nomme les variables en cause, jamais leur valeur :

  ```
  app.kanban.guard.TokenConfigError: Configuration des jetons refusée : KANBAN_TOKEN_WORKER fait moins de 32 caractères ; KANBAN_TOKEN_TRIAGE et KANBAN_TOKEN_REVIEWER ont la même valeur.
  ```

Au démarrage, le serveur nettoie aussi les exécutions restées en cours, au nom de `user`. Les règles du tableau (machine à états, verrou, validation, messages) sont exactement celles du stdio : les deux modes partagent les mêmes outils, écrits une seule fois.

**Choix écartés, et pourquoi.**

| Option | Pourquoi non |
|---|---|
| OAuth 2.1 (prévu par la spécification MCP) | Il faudrait un serveur d'autorisation pour un seul utilisateur et quatre acteurs connus d'avance. Le `TokenVerifier` du SDK suppose OAuth, et son API n'est pas stable. |
| Une identité déclarée (`KANBAN_ACTOR`, un en-tête `X-Actor`) | Sur un réseau, une identité déclarée peut être usurpée. Le stdio la garde parce que le processus appartient à l'utilisateur. |
| Un jeton unique pour tous les acteurs | Le fil d'une carte ne dirait plus qui a écrit quoi. À l'étape 3, l'identité décidera de ce que font des agents payants. |
| Une confiance accordée à localhost | Tout processus du conteneur, y compris l'agent `Bash` de `/run`, deviendrait `user` sans rien prouver. |
| Des jetons en base, émis et révoqués en ligne | Cela ajoute une surface d'attaque, alors que quatre jetons fixes suffisent. La rotation passe par `.env` et un redémarrage. |

### Générer les jetons (sur le serveur)

Chaque jeton est une valeur aléatoire de 64 caractères hexadécimaux, générée par `openssl rand -hex 32`. Dans le dossier du projet, sur le serveur, après `cp .env.example .env` (les quatre lignes `KANBAN_TOKEN_*=` y sont vides) :

```bash
# Serveur, dans ~/kanban-agent : remplit les quatre jetons sans les afficher
for v in USER TRIAGE WORKER REVIEWER; do
  sed -i "s/^KANBAN_TOKEN_$v=.*/KANBAN_TOKEN_$v=$(openssl rand -hex 32)/" .env
done
chmod 600 .env
docker compose up -d --build
```

Un `.env` aux jetons vides, trop courts ou en double fait refuser le démarrage. Avec `restart: unless-stopped`, le conteneur redémarre alors en boucle. La raison se lit dans `docker compose logs agent`.

Ne commite jamais `.env` : il est ignoré par Git, et gitleaks fait partie de `make check`. Le dépôt ne contient que des marqueurs (`<jeton user>`, `${KANBAN_TOKEN_USER}`), jamais un jeton réel.

### Changer un jeton (rotation)

Si un jeton a fuité, régénère-le dans `.env`, puis recrée le conteneur. Les jetons ne sont lus qu'au démarrage :

```bash
# Serveur, dans ~/kanban-agent : exemple pour le jeton user
sed -i "s/^KANBAN_TOKEN_USER=.*/KANBAN_TOKEN_USER=$(openssl rand -hex 32)/" .env
docker compose up -d       # recrée le conteneur avec le nouveau .env
```

`docker compose restart` **ne relit pas** `.env`. Il faut `docker compose up -d`, qui voit le changement et recrée le conteneur. Après le redémarrage, l'ancien jeton reçoit 401 et le nouveau est accepté. Mets ensuite à jour les clients qui utilisaient ce jeton : pour le jeton `user`, refais le branchement de Claude Code ci-dessous.

### Brancher Claude Code sur le tableau de production (sur le Mac)

Récupère le jeton `user` dans une variable du shell, sans l'afficher ni le laisser dans l'historique :

```bash
# Mac : copie le jeton user du serveur dans la variable KANBAN_TOKEN_USER
export KANBAN_TOKEN_USER="$(ssh agent "grep '^KANBAN_TOKEN_USER=' ~/kanban-agent/.env | cut -d= -f2-")"
```

Puis enregistre le serveur, une seule fois :

```bash
# Mac
claude mcp add --transport http --scope user kanban https://2-29-182-174.sslip.io/mcp \
  --header "Authorization: Bearer $KANBAN_TOKEN_USER"
```

Le shell remplace `$KANBAN_TOKEN_USER` par le jeton à l'enregistrement. On peut aussi taper le jeton à la place de `<jeton user>` dans `--header "Authorization: Bearer <jeton user>"`, mais il resterait dans l'historique du shell. `--scope user` range la configuration dans `~/.claude.json`, hors de tout dépôt, pour toutes les sessions Claude Code. Vérifier : `claude mcp list` doit indiquer `kanban` connecté, et `/mcp` dans une session montre les six outils. Les commentaires écrits par Claude Code sont signés `user`.

Ce serveur porte le même nom (`kanban`) que le serveur stdio de l'étape 1. Pour passer de l'un à l'autre, retire d'abord l'ancien avec `claude mcp remove kanban --scope user`. Fais de même après une rotation du jeton `user`.

**Variante sans secret dans un fichier.** Le bloc ci-dessous décrit le même serveur pour un fichier `.mcp.json`, mais lit le jeton dans la variable d'environnement `KANBAN_TOKEN_USER` au lancement de Claude Code :

```json
{
  "mcpServers": {
    "kanban": {
      "type": "http",
      "url": "https://2-29-182-174.sslip.io/mcp",
      "headers": { "Authorization": "Bearer ${KANBAN_TOKEN_USER}" }
    }
  }
}
```

Copie ce bloc dans un fichier `.mcp.json` à la racine du projet où tu veux le tableau, et lance `claude` depuis un shell où `KANBAN_TOKEN_USER` est définie. Le fichier ne contient aucun secret : il peut être partagé ou commité, pas le jeton. Ce dépôt ne fournit ni `.mcp.json` ni fichier d'exemple, seulement ce bloc : un `.mcp.json` ici serait chargé d'office par Claude Code dans chaque session ouverte dans le dépôt.

**Vérifier à la main** (Mac) : sans jeton, le serveur répond 401. Avec le jeton, il liste les six outils :

```bash
curl -i https://2-29-182-174.sslip.io/mcp -X POST -H "Content-Type: application/json" -d '{}'
curl https://2-29-182-174.sslip.io/mcp \
  -H "Authorization: Bearer $KANBAN_TOKEN_USER" \
  -H "Content-Type: application/json" -H "Accept: application/json, text/event-stream" \
  -d '{"jsonrpc": "2.0", "id": 1, "method": "tools/list"}'
```

### La base : un volume à part, et sa sauvegarde

En production, la base vit dans `/data/kanban.db` (`KANBAN_DB`). `/data` est le volume Docker nommé `kanban-data`, qui appartient à l'utilisateur non-root `app` du conteneur. Elle survit à `docker compose up -d --build` et à `docker compose down`, mais pas à `docker compose down -v`. Elle est rangée hors de `/work`, le dossier où travaillent les agents.

La sauvegarde est manuelle. `.backup` de `sqlite3` (installé dans l'image) produit une copie cohérente, même en mode WAL et même serveur démarré, ce que ne garantit pas la copie brute du fichier :

```bash
# Serveur, dans ~/kanban-agent : copie cohérente dans le volume, puis hors du conteneur
F="kanban-$(date +%F-%H%M).db"
docker compose exec agent sqlite3 /data/kanban.db ".backup /data/$F"
docker compose cp "agent:/data/$F" "./$F"
docker compose exec agent rm "/data/$F"
```

```bash
# Mac : rapatrier la copie hors du serveur
scp "agent:~/kanban-agent/kanban-*.db" ~/sauvegardes/
```

Les fichiers `*.db` sont ignorés par Git. Une sauvegarde contient tout le tableau, mais aucun jeton.

Pour restaurer une copie (sur le serveur), arrête le service, écrase la base par la copie avec `.restore`, puis relance. Au redémarrage, le serveur nettoie les exécutions restées en cours :

```bash
# Serveur, dans ~/kanban-agent
docker compose stop agent
docker compose run --rm --no-deps -v "$PWD/kanban-AAAA-MM-JJ-HHMM.db:/restore.db:ro" \
  agent sqlite3 /data/kanban.db ".restore /restore.db"
docker compose up -d
```

### Lancer le serveur HTTP en local (sans Docker)

```bash
export AGENT_TOKEN=... KANBAN_DB=/tmp/kanban-essai.db
export KANBAN_TOKEN_USER=$(openssl rand -hex 32) KANBAN_TOKEN_TRIAGE=$(openssl rand -hex 32) \
       KANBAN_TOKEN_WORKER=$(openssl rand -hex 32) KANBAN_TOKEN_REVIEWER=$(openssl rand -hex 32)
uv run uvicorn app.server:create_app --factory --host 127.0.0.1 --port 8000
```

Vise `http://127.0.0.1:8000/mcp`, et non `localhost:8000` : ce `Host` n'est pas autorisé. Les tests (`make check`, et la CI) couvrent le gardien seul, l'application composée (refus de démarrer, `Host`, rotation, nettoyage, routes de l'API inchangées) et un test de bout en bout. Ce dernier démarre un vrai uvicorn et s'y connecte avec le client MCP officiel et le jeton `worker`.

### Risques acceptés à cette étape

Le projet n'a qu'un utilisateur. Ces risques sont connus et assumés :

- **L'agent `Bash` de `POST /run` voit les jetons.** Il tourne dans le même conteneur et sous le même utilisateur que le tableau. Il peut donc lire les quatre `KANBAN_TOKEN_*` dans son environnement, et lire ou écrire `/data/kanban.db` directement. Le volume séparé écarte la base du dossier de travail, sans l'interdire à un agent détourné. Le risque est de même nature que celui, déjà accepté, sur `ANTHROPIC_API_KEY` et `AGENT_TOKEN`. **Un ticket de durcissement est prévu avant l'étape 3** : il retirera `KANBAN_TOKEN_*` et `AGENT_TOKEN` de l'environnement de l'agent.
- Le jeton `user` est rangé en clair dans `~/.claude.json` sur le Mac.
- Rien ne limite le débit sur `/mcp` : un attaquant peut essayer des jetons sans frein. Avec 256 bits d'aléa par jeton, l'essai est vain.
- Une `Origin` de navigateur non autorisée (MCP Inspector sur `http://localhost:6274`, par exemple) est refusée en 403. Claude Code n'envoie pas d'`Origin`.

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
| `app/server.py` | La racine : l'API et le tableau (`/mcp`) dans un seul processus, lancé par `uvicorn app.server:create_app --factory` |
| `Dockerfile` | Image Python, utilisateur non-root, healthcheck |
| `docker-compose.yml` | L'agent (non exposé) + Caddy (seul à écouter sur 80/443) ; volume `kanban-data` pour la base du tableau |
| `Caddyfile` | Reverse proxy + certificat HTTPS automatique |
| `.env.example` | Les variables à remplir (clé API, token, domaine, plafonds, jetons du tableau) |

Garde-fous déjà en place : token obligatoire sur `/run`, `max_turns` et `max_budget_usd` par tâche,
un dossier de travail par tâche, conteneur non-root, limite de RAM/CPU, agent jamais exposé en direct.

---

### Étape 1 — Tester en local

Prérequis : Docker Desktop (ou Docker Engine) installé.

```bash
cp .env.example .env
# Édite .env : ANTHROPIC_API_KEY, AGENT_TOKEN (openssl rand -hex 32), DOMAIN=localhost,
# et les quatre KANBAN_TOKEN_* (openssl rand -hex 32 chacun, sinon le serveur refuse de démarrer)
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

Le serveur est un **clone Git** du dépôt : il va chercher le code lui-même, rien n'est copié depuis
ton laptop. Pour un dépôt privé, il s'authentifie avec une **clé de déploiement** : une clé SSH
générée sur le serveur, en **lecture seule**, valable pour ce seul dépôt. Si le serveur est
compromis, elle ne permet ni d'écrire dans le dépôt ni d'atteindre tes autres dépôts.

```bash
# Serveur : une clé dédiée à GitHub, sans phrase de passe (le serveur l'utilise seul)
ssh-keygen -t ed25519 -f ~/.ssh/github_deploy -N "" -C "deploy@kanban-agent"
printf 'Host github.com\n  IdentityFile ~/.ssh/github_deploy\n  IdentitiesOnly yes\n' >> ~/.ssh/config
ssh-keyscan github.com >> ~/.ssh/known_hosts   # compare les empreintes à celles publiées par GitHub
```

```bash
# Laptop : enregistre la clé publique comme deploy key (lecture seule par défaut)
ssh agent 'cat ~/.ssh/github_deploy.pub' | gh repo deploy-key add - --repo toi/kanban-agent --title serveur
```

```bash
# Serveur
git clone git@github.com:toi/kanban-agent.git ~/kanban-agent
```

Le projet Compose porte un nom fixe (`name: agent-hetzner` dans `docker-compose.yml`) : les volumes
(`agent-hetzner_kanban-data`, certificats…) ne dépendent donc pas du nom du dossier.

#### Déploiement automatique (GitHub Actions)

Après chaque CI verte sur un push de `main`, `.github/workflows/deploy.yml` se connecte au serveur
et déploie **ce commit précis**. L'utilisateur `deploy` est dans le groupe `docker`, ce qui équivaut
à root : la clé confiée à GitHub est donc bridée par une **commande forcée**. Elle ne peut lancer que
`~/bin/kanban-deploy`, qui exige un SHA complet de `origin/main`. Pas de shell, pas de tunnel.

```bash
# Serveur : le point d'entrée du déploiement (à refaire seulement si scripts/deploy-hook.sh change)
mkdir -p ~/bin
git -C ~/kanban-agent fetch -q origin
git -C ~/kanban-agent show origin/main:scripts/deploy-hook.sh > ~/bin/kanban-deploy
chmod 755 ~/bin/kanban-deploy
```

```bash
# Laptop : une clé dédiée à GitHub Actions, bridée côté serveur, puis les 3 secrets du dépôt
ssh-keygen -q -t ed25519 -f /tmp/gha_deploy -N "" -C "github-actions-deploy"
echo "restrict,command=\"/home/deploy/bin/kanban-deploy\" $(cat /tmp/gha_deploy.pub)" \
  | ssh agent 'cat >> ~/.ssh/authorized_keys'
gh secret set DEPLOY_SSH_KEY < /tmp/gha_deploy
ssh-keygen -F IP_DU_SERVEUR | grep -v '^#' | gh secret set DEPLOY_KNOWN_HOSTS
echo "deploy@IP_DU_SERVEUR" | gh secret set DEPLOY_HOST
rm /tmp/gha_deploy /tmp/gha_deploy.pub     # la clé privée ne vit plus que chez GitHub
```

`DEPLOY_KNOWN_HOSTS` fige l'empreinte du serveur : si une machine se fait passer pour lui, la
connexion est refusée au lieu de lui livrer la clé.

---

### Étape 7 — Configurer et lancer

```bash
ssh agent
cd ~/kanban-agent
cp .env.example .env
nano .env
```

Dans `.env` :

- `ANTHROPIC_API_KEY` : ta clé (crée-en une dédiée à ce serveur dans la console Anthropic).
- `AGENT_TOKEN` : `openssl rand -hex 32`.
- `DOMAIN` : ton domaine si tu en as un (avec un enregistrement DNS `A` vers l'IP du serveur),
  **sinon** l'IP avec des tirets + `.sslip.io`, ex. `203-0-113-42.sslip.io`.
  sslip.io résout ce nom vers ton IP, ce qui permet à Caddy d'obtenir un vrai certificat HTTPS.
  C'est aussi le seul `Host` public accepté par le tableau sous `/mcp`.
- `KANBAN_TOKEN_USER`, `KANBAN_TOKEN_TRIAGE`, `KANBAN_TOKEN_WORKER`, `KANBAN_TOKEN_REVIEWER` : un jeton
  par acteur du tableau, voir [Générer les jetons](#générer-les-jetons-sur-le-serveur).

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

| Action | Commande (dans `~/kanban-agent`) |
|---|---|
| Voir les logs | `docker compose logs -f agent` |
| État des conteneurs | `docker compose ps` |
| Redéployer après une modif | automatique après une CI verte sur `main` ; à la main : `make deploy` sur le laptop |
| Revenir à une version | sur le laptop : `make deploy REF=<commit>` |
| Arrêter | `docker compose down` |
| Voir les fichiers d'une tâche | `docker compose exec agent ls /work/<job_id>` |
| Sauvegarder le tableau | voir [La base : un volume à part, et sa sauvegarde](#la-base--un-volume-à-part-et-sa-sauvegarde) |
| Changer un jeton du tableau | modifier `.env`, puis `docker compose up -d` (pas `restart`) |
| Ressources utilisées | `docker stats` |
| Nettoyer les vieilles images | `docker image prune -f` |

Les volumes (`/work`, sessions, base du tableau, certificats) survivent à `down` / `up`.
`docker compose down -v` les **supprime**, tableau compris : à éviter sauf pour repartir de zéro.

---

### Sécurité et coûts : à lire

- **Limite de dépense** : fixe une limite mensuelle dans la console Anthropic. `MAX_BUDGET_USD`
  plafonne chaque tâche, mais pas le nombre de tâches.
- **Le token est ta seule protection** sur `/run` : long, aléatoire, jamais dans le code ni sur GitHub.
- **L'agent a l'outil `Bash`** dans le conteneur. Il peut donc lire ses propres variables
  d'environnement, y compris `ANTHROPIC_API_KEY` et les jetons `KANBAN_TOKEN_*` du tableau. Acceptable pour un projet perso avec toi comme
  seul utilisateur ; pour ouvrir le service à d'autres, retire `Bash` de `allowed_tools` dans
  `app/main.py`, ou passe au modèle « proxy qui injecte la clé » de la doc *Secure deployment*.
- Le dossier `/work` grossit à chaque tâche : purge-le de temps en temps
  (`docker compose exec agent sh -c 'rm -rf /work/*'`).

### Pour aller plus loin

1. Approbation avant la prod : un *environment* GitHub avec relecteur obligatoire sur le job de déploiement.
2. Streaming : renvoyer les messages de l'agent au fil de l'eau (Server-Sent Events / WebSocket).
3. Un conteneur **par tâche** (modèle éphémère) pour une isolation totale.
4. Persister les sessions avec un `SessionStore` pour reprendre une conversation.
5. Observabilité : variables OpenTelemetry (`CLAUDE_CODE_ENABLE_TELEMETRY=1`, etc.).

Doc de référence : <https://code.claude.com/docs/en/agent-sdk/hosting>
