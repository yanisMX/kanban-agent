# Architecture du projet

Status: draft (mis à jour le 2026-11-19 : serveur MCP Kanban, étapes 1 et 2, et les trois durcissements avant l'étape 3)

Document court, lu au démarrage par chaque agent. Il décrit le système **tel qu'il est** ; l'intégrateur y reporte les changements de chaque fonctionnalité au merge.

## Vue d'ensemble

Une API HTTP qui fait tourner un agent Claude (Claude Agent SDK) pour un seul utilisateur, son propriétaire. L'utilisateur envoie une consigne (`prompt`) ; le service crée une **tâche** (`job`) avec son propre dossier de travail, y lance l'agent avec des outils de fichiers et `Bash`, puis renvoie le résultat, soit à la fin (JSON), soit au fil de l'eau (Server-Sent Events). Une page web statique sert de client.

Déploiement : un conteneur `agent` (une seule application Starlette, `app.server:create_app`, lancée par uvicorn, port 8000, non exposé) derrière un conteneur `caddy` (seul exposé, 80/443, HTTPS automatique), sur un serveur Hetzner, via `docker compose`.

```
navigateur / curl ──HTTPS──▶ caddy :443 ──réseau Docker──▶ agent :8000 (app.main)
                                                            ├─ /work/<job_id>/  (volume agent-work)
                                                            └─ api.anthropic.com (via le CLI du SDK)
```

Le dépôt contient aussi, depuis l'étape 1 du Kanban, un **serveur MCP Kanban** local (`app/kanban/`), indépendant de l'API : Claude Code le lance en stdio ; il expose six outils sur un tableau stocké dans SQLite. Aucun agent n'y est déclenché à cette étape.

Depuis l'étape 2, le même tableau est aussi servi **en MCP HTTP** sur `/mcp`, dans le même processus que l'API : un jeton par acteur (`KANBAN_TOKEN_*`) fixe l'identité de l'appelant. Le mode stdio reste en place.

```
Claude Code ──HTTPS──▶ caddy ──▶ app/server.py (create_app)
                                  ├─ /mcp ─▶ guard.BearerGuard ─▶ http_app (MCP sans état, Hosts autorisés) ─▶ build_server ─▶ Board ─▶ /data/kanban.db
                                  └─ /     ─▶ app.main:app (API, inchangée)
```

```
Claude Code ──stdio (JSON-RPC)──▶ app/kanban/mcp_server.py ──▶ board.py (cœur) ──port Store──▶ sqlite_store.py ──▶ fichier SQLite
```

## Modules

| Module | Responsabilité | Interface publique |
|--------|----------------|--------------------|
| `app/main.py` | Tout le service : configuration lue dans l'environnement à l'import, authentification, création des tâches, options de l'agent (`agent_options` met `AGENT_TOKEN` et les quatre `KANBAN_TOKEN_*` à `""` dans `options.env` ; liste `_HIDDEN_TOKEN_VARIABLES`, dupliquée de `guard.py` à cause du contrat d'import), traduction des messages du SDK en événements SSE, routes HTTP, lecture des fichiers produits. | Les routes HTTP ci-dessous (`read_job_file` déclare `response_model=None`, son retour étant une union de réponses Starlette) ; l'objet `app` (FastAPI) lancé par uvicorn. |
| `app/static/index.html` | Client web en une page (HTML + JS sans dépendance) : saisie du jeton et de la consigne, lecture du flux SSE par `fetch`, affichage des événements en cartes, aperçu des fichiers. | Servi par `GET /` ; consomme `POST /run/stream` et `GET /jobs/{id}/files/{path}`. |
| `app/__init__.py` | Paquet vide. | — |
| `app/kanban/model.py` | Cœur : littéraux (statuts, rôles, acteurs, raisons d'échec) et modèles Pydantic (`ReportParams`, cartes, commentaires, exécutions). | Types. |
| `app/kanban/errors.py` | Cœur : erreurs métier (`KanbanError` et sous-classes, dont `UnknownActor`, `InvalidInput`). | Exceptions. |
| `app/kanban/board.py` | Cœur : `Board` (validation, machine à états, verrou pendant une exécution, acteur vérifié à chaque appel), ports `Store`/`Transaction` (Protocol), `parse_actor`. Sans entrée-sortie. | `Board.create_card/list_cards/get_card/update_card/move_card/add_comment`, `start_run/finish_run/recover_interrupted_runs` (non exposées en MCP). |
| `app/kanban/sqlite_store.py` | Adaptateur SQLite : schéma (`user_version = 1`), WAL, `BEGIN IMMEDIATE`, SQL paramétré ; toutes les dates (cartes, commentaires, exécutions) passent par `_parse_datetime` (privée) : sans fuseau, lues comme UTC ; seule `runs.started_at` est lue avec tolérance (`_lenient_datetime`) : une valeur illisible donne `None`. | `open_board(path \| ":memory:")`. |
| `app/kanban/mcp_server.py` | Adaptateur MCP (SDK `mcp` 2.3, `MCPServer`) : `build_server(board, actor_of)` enregistre les six outils une fois pour stdio et HTTP (l'acteur vient d'un fournisseur, appelé dans chaque outil) ; `create_server` lit `KANBAN_ACTOR` et `KANBAN_DB`, nettoie les exécutions interrompues, enregistre 6 outils (`max_budget_usd` de `create_card` typé `StrictFloat | StrictInt | None` : le SDK ne convertit plus `True` ni `"2"` ; schéma publié `anyOf: [number, integer, null]`), traduit `KanbanError` en `ToolError` par un gestionnaire privé `_tool_errors` commun aux six outils : toute autre exception est journalisée (`logger.exception`, niveau `ERROR`, pile comprise) et le client reçoit `Erreur interne du serveur.` (exception non chaînée ; le SDK ajoute le préfixe `Error executing tool <nom>: `). | `build_server(board, actor_of)`, `create_server(env)`, `main()` ; `python -m app.kanban` (`__main__.py`). |
| `app/kanban/guard.py` | Gardien ASGI pur (sans `mcp` ni `fastapi`) : `load_tokens` lit et valide les quatre jetons, `BearerGuard` répond 401 avant tout le reste ou dépose l'acteur dans le scope, `actor_of` le relit. Jetons comparés en octets, en temps constant, aux quatre ; `load_tokens` refuse un jeton égal à `AGENT_TOKEN` (lu dans l'`env` reçu, ignoré s'il est absent ou vide) ; `BearerGuard` refuse de se construire avec un jeton vide ; schéma `Bearer` insensible à la casse ; aucune exception pour localhost. | `load_tokens(env)`, `TokenConfigError`, `BearerGuard(app, tokens)`, `actor_of(scope)`. |
| `app/kanban/http_app.py` | Adaptateur MCP HTTP : `/mcp` gardé puis limité à `POST` (liste blanche `_post_only` : toute autre méthode reçoit 405 avec `Allow: POST`, après le 401 du gardien et avant le SDK), sans état (`stateless_http`, réponses JSON), Hosts et origines autorisés depuis `DOMAIN` (sans `DOMAIN`, seul `127.0.0.1:8000`) ; ouvre `KANBAN_DB` ; au démarrage, nettoie les exécutions interrompues au nom de `user`. | `create_kanban_app(env)`. |
| `app/server.py` | Racine de composition : monte `/mcp` (tableau) et `/` (`app.main.app`, importée localement) dans une seule application ; lit les jetons une fois (un redémarrage relit `.env`). Au sommet des imports. | `create_app(env=None)`, lancée par `uvicorn app.server:create_app --factory`. |
| `tests/test_kanban_*.py` | 6 fichiers (cartes, mises à jour, déplacements, commentaires, exécutions, adaptateur MCP) et `test_kanban_contracts.py` (contrats d'import). Passent par `Board` et `create_server`. | — |
| `tests/test_kanban_guard.py`, `test_kanban_http.py`, `test_server.py`, `test_server_e2e.py`, `test_deploy.py` | Gardien, MCP HTTP, application composée, bout en bout (vrai uvicorn, client MCP officiel), fichiers de déploiement. | — |
| `tests/test_token_separation.py`, `test_agent_env.py`, `test_kanban_methods.py`, `test_kanban_internal_errors.py` | Durcissement 3 : jetons distincts et non vides, environnement de l'agent `/run` et `Dockerfile` en `USER app`, méthodes de `/mcp`, erreurs imprévues des outils. | — |
| `tests/test_socle.py` | Tests de l'outillage de contrôle (ticket 00 du socle). | — |
| `tests/test_startup.py` | Tests de démarrage : `app.main` s'importe, `/health`, `/`, 401 sans jeton sur `/run` (ticket 02 du socle). | — |
| Outillage | `Makefile` (`check` = `lint` puis `test`), `pyproject.toml` (ruff, mypy strict, pytest, import-linter), `uv.lock`, `.gitleaks.toml`, `.github/workflows/ci.yml`. | `make lint`, `make test`, `make check`, `make format`. |
| Déploiement | `Dockerfile` (python 3.12-slim, utilisateur `app` non-root, healthcheck sur `/health`), `docker-compose.yml` (limites 2 Go / 1,5 CPU, volumes `agent-work` et `claude-state`), `Caddyfile` (reverse proxy, `read_timeout 15m`), `.env.example`. Étape 2 : volume `kanban-data:/data` (propriété de `app`, `KANBAN_DB=/data/kanban.db`), paquet `sqlite3` dans l'image, `CMD uvicorn app.server:create_app --factory`, `mcp` et `pydantic` dans `requirements.txt`, quatre `KANBAN_TOKEN_*` vides dans `.env.example`. | Seule voie : après une CI verte sur un push de `main`, `.github/workflows/deploy.yml` (`contents: read`, aucune action tierce) appelle par SSH `/home/deploy/bin/kanban-deploy` (`scripts/deploy-hook.sh`, commande forcée de sa clé) avec le SHA ; stdin porte le jeton éphémère du job et le `.env` construit depuis les secrets. Le point d'entrée vérifie le SHA (commit de `origin/main`), prend le verrou `flock`, lit le dépôt avec le jeton, n'accepte que les noms de `.env.example`, écrit `.env` en 600, puis exécute `scripts/server-deploy.sh` du commit visé : clone non modifié, `git checkout --detach`, `docker compose up -d --build`, `/health`. Serveur neuf : `deploy/cloud-init.yml`. Projet Compose nommé `agent-hetzner` (`name:`), indépendant du dossier. |

Outils MCP (exactement six, aucun paramètre d'auteur) : `list_cards(status?, role?)`, `get_card(id)`, `create_card(role, title, description, params, workflow_override?, max_budget_usd?)`, `update_card(id, changes)`, `move_card(id, status)`, `add_comment(id, body)`. Configuration : stdio : `KANBAN_ACTOR` (obligatoire : `user`, `triage`, `worker` ou `reviewer`), `KANBAN_DB` (défaut `~/.kanban-agent/kanban.db`) ; HTTP : `KANBAN_TOKEN_USER/_TRIAGE/_WORKER/_REVIEWER` (obligatoires, 32 caractères au moins, distincts ; sinon refus de démarrer, message sans valeur), `DOMAIN`, `KANBAN_DB`.

Routes de `app/main.py` :

| Route | Jeton | Rôle |
|-------|-------|------|
| `GET /` | non | Sert `static/index.html`. |
| `GET /health` | non | `{"ok": true}`. |
| `POST /run` | oui | Lance l'agent, attend la fin, renvoie `job_id`, `status`, `result`, `cost_usd`, `turns`, `files`. 500 si l'agent échoue avant un résultat. |
| `POST /run/stream` | oui | Lance l'agent, renvoie un flux `text/event-stream` (voir Flux). |
| `GET /jobs/{job_id}/files/{file_path}` | oui | Renvoie un fichier texte du dossier de la tâche. 400 si `job_id` invalide, 404 hors du dossier ou absent, 413 au-delà de 200 000 octets. |

Fonctions internes notables (non exposées, mais seams naturels pour de futurs tests) : `require_token`, `effective_budget`, `agent_options`, `new_job`, `list_files`, `sse`, `tool_result_text`, `to_events`.

## Invariants

| Invariant | Contrôle |
|-----------|----------|
| Le code de `app` n'importe aucun outil de test (`pytest`). | Contrat import-linter, `make lint`. |
| Types stricts sur `app` et `tests`. | mypy `strict = true`, `make lint`. |
| Aucun secret dans le dépôt (`.env` ignoré par Git). | gitleaks, `make lint` ; `.gitignore`. |
| `make check` s'arrête à la première porte rouge, sans seuil de couverture. | `tests/test_socle.py`. |
| Le service refuse de démarrer sans `AGENT_TOKEN`. | `tests/test_startup.py` ; lecture (lecture `os.environ["AGENT_TOKEN"]` à l'import). |
| Toute route sauf `/` et `/health` exige `Authorization: Bearer <AGENT_TOKEN>`, comparé en temps constant. | Partiel : `tests/test_startup.py` vérifie le 401 de `POST /run` sans jeton ; le reste non vérifié. |
| Le budget d'une tâche ne dépasse jamais `MAX_BUDGET_USD`, quelle que soit la demande du client. | Non vérifié (`effective_budget`). |
| Chaque tâche a son propre dossier `WORK_ROOT/<job_id>` (`job_id` = 12 caractères hexadécimaux). | Non vérifié. |
| La lecture de fichier ne sort jamais du dossier de la tâche (chemin résolu, liens symboliques compris). | Non vérifié. |
| Les sorties d'outils envoyées au navigateur sont tronquées à 2 000 caractères. | Non vérifié. |
| Le client web insère le contenu venu de l'agent par `textContent`, jamais `innerHTML`. | Non vérifié (revue seulement). |
| L'agent ne reçoit que `Read, Write, Edit, Glob, Grep, Bash`, sans `CLAUDE.md` ni réglages du serveur (`setting_sources=[]`). | Non vérifié. |
| Si le client SSE se déconnecte, l'agent est annulé. | Non vérifié. |
| L'agent n'est pas exposé directement : seul Caddy publie des ports. | Non vérifié (`docker-compose.yml`). |
| Le cœur du Kanban (`model`, `errors`, `board`) n'importe aucune entrée-sortie (`sqlite3`, `os`, `subprocess`, `socket`, `mcp`, `fastapi`, `claude_agent_sdk`). | Contrat import-linter, `make lint`. |
| `app.main` et `app.kanban` ne s'importent pas ; `sqlite_store` n'importe pas `mcp`. | Contrats import-linter, `make lint`. |
| L'acteur vient de `KANBAN_ACTOR` au démarrage, jamais d'un argument d'outil ; absent ou inconnu, le serveur refuse de démarrer (F-007). | `tests/test_kanban_mcp.py`, `tests/test_kanban_comments.py`. |
| Les six outils MCP sont exactement la liste ci-dessus : ni suppression, ni opération d'exécution. | `tests/test_kanban_mcp.py`. |
| Un statut ne change que par `move_card` selon la table de transitions ; `update_card` refuse `status`, `failed`, `revision_count` et tout champ inconnu. Le 3e rejet est accepté et marque la carte en échec `too_many_rejections`. | `tests/test_kanban_moves.py`, `tests/test_kanban_update.py`. |
| Vérifier puis écrire se fait dans une transaction unique ; au plus une exécution `running` par carte (index unique partiel). | `tests/test_kanban_runs.py`. |
| Les messages d'erreur du cœur sont bornés : valeur citée tronquée à 50 caractères (`…`), au plus 10 erreurs de validation listées puis « … N autres erreurs omises ». | `tests/test_kanban_bounded_messages.py`. Couvre aussi `kind` de `start_run`, `status`/`cost_usd`/`duration_ms` de `finish_run` et la liste des champs inconnus de `update_card` (10 noms au plus, puis « … N autres omis »). `_clip` ne lève jamais pour un entier de plus de 4 300 chiffres. | idem, `tests/test_kanban_run_bounds.py`, `tests/test_kanban_unknown_fields.py`. |
| `max_budget_usd` est un nombre fini positif : booléens et chaînes refusés (`InvalidInput`) à `create_card` et `update_card`. `finish_run` refuse `cost_usd`/`duration_ms` booléens ou de mauvais type et `session_id` de plus de 200 caractères, sans rien écrire. | `tests/test_kanban_strict_types.py`. |
| Le nettoyage au démarrage accepte une date `runs.started_at` sans fuseau (lue comme UTC) ou illisible (`Run.started_at` vaut alors `None`, durée enregistrée `0`, valeur laissée en base) et marque l'exécution `interrupted`. Les dates des cartes et commentaires sont lues comme celles des exécutions (sans fuseau = UTC). | `tests/test_kanban_naive_dates.py`, `tests/test_kanban_dates.py`. |
| `finish_run` refuse (`InvalidInput`, avant toute écriture) un `cost_usd` > 1 000 et un `duration_ms` > 604 800 000 (7 jours), y compris `10**400` et `2**63`. Les bornes sont acceptées. | `tests/test_kanban_run_bounds.py`. |
| En HTTP, l'acteur vient du jeton, jamais d'un argument (F-007) ; sans jeton valide, 401 avant MCP, depuis toute adresse (localhost compris) ; jetons absents, vides, de moins de 32 caractères ou en double : refus de démarrer. | `tests/test_kanban_guard.py`, `test_kanban_http.py`, `test_server.py`, `test_server_e2e.py`. |
| Les six outils et les refus sont identiques en stdio et en HTTP (un seul `build_server`). | `tests/test_kanban_http.py`, `test_kanban_mcp.py`. |
| Le gardien n'importe ni `mcp`, ni `fastapi`, ni les adaptateurs ; `app.server` est au sommet (ni `app.main` ni `app.kanban` ne l'importent). | Contrats import-linter, `make lint`. |
| Aucun `ports:` sur `agent`, conteneur non-root, base dans un volume dédié. | `tests/test_deploy.py`. |
| Les jetons du tableau sont distincts de `AGENT_TOKEN` et non vides (refus de démarrer, message sans valeur) ; l'agent `/run` reçoit les cinq variables de jetons à `""` ; `/mcp` n'accepte que `POST` (405 sinon, 401 d'abord) ; une erreur imprévue d'un outil donne un message générique et une trace `ERROR` dans les journaux ; le dernier `USER` du `Dockerfile` est `app` ; un `Origin` inconnu reçoit 403. | `tests/test_token_separation.py`, `test_agent_env.py`, `test_kanban_methods.py`, `test_kanban_internal_errors.py`. |
| Rien n'est écrit sur la sortie standard du serveur MCP (elle porte le protocole). | Revue seulement. |

## Flux

**`POST /run`** : `require_token` → validation `Task` (Pydantic : `prompt` 1 à 10 000 caractères, `max_budget_usd` > 0 facultatif, sinon 422) → `new_job` crée `WORK_ROOT/<job_id>` → `query(prompt, agent_options(...))` itéré jusqu'au `ResultMessage` → réponse JSON avec `list_files`.

**`POST /run/stream`** : mêmes étapes d'entrée, puis un producteur (`pump_agent`, tâche asyncio) dépose les messages du SDK dans une `asyncio.Queue`, suivis d'une sentinelle `DONE` ; un consommateur (`event_stream`) les traduit par `to_events` et les émet en SSE. Ordre des événements : `job` → `init` → (`text` | `tool_use` | `tool_result`)* → `result` → `files` → `done`. Une erreur du SDK donne `error` si aucun `result` n'est encore parti. Un commentaire `: ping` part après 15 s de silence. À la fermeture du générateur (fin ou déconnexion), le producteur est annulé.

**`GET /jobs/{id}/files/{path}`** : `require_token` → regex du `job_id` → résolution du chemin → refus hors dossier ou non-fichier → refus au-delà de la taille → texte (`errors="replace"`).

**Client web** : jeton gardé dans `localStorage` ; `fetch` + `ReadableStream` (EventSource ne permet pas l'en-tête `Authorization`) ; bouton Stop = `AbortController`, qui déclenche l'annulation côté serveur.

## Données

- **API agent** : aucune base de données. Seul état persistant : les dossiers `/work/<job_id>/` (volume `agent-work`) et l'état du CLI Claude dans `/home/app/.claude` (volume `claude-state`). Aucune métadonnée de tâche n'est conservée : ni consigne, ni résultat, ni coût, ni date.
- Configuration par variables d'environnement (`.env`) : `ANTHROPIC_API_KEY`, `AGENT_TOKEN` (obligatoire), `DOMAIN`, `WORK_ROOT` (`/work`), `MAX_TURNS` (20), `MAX_BUDGET_USD` (0,50), `MODEL` (vide = défaut du SDK).
- Formes : `Task {prompt: str, max_budget_usd: float | None}` ; événement SSE `event: <nom>\ndata: <JSON UTF-8>\n\n`.
- **Kanban** : fichier SQLite (`KANBAN_DB`), tables `cards`, `comments`, `runs`, contraintes `CHECK` et index unique `one_running_run_per_card` en défense en profondeur ; pas de suppression. Dates en ISO 8601 UTC, `params` en JSON validé par le cœur à chaque écriture.
- Kanban en production : `/data/kanban.db` dans le volume `kanban-data`, jetons dans `.env`.
- Pas de migration (Kanban : `user_version = 1`, aucune migration écrite).

## Sécurité

- **Actifs** : `ANTHROPIC_API_KEY` (argent), `AGENT_TOKEN` (accès au service), budget Anthropic, fichiers des tâches, serveur.
- **Points d'entrée** : les 5 routes HTTP via Caddy ; la consigne, qui pilote un agent doté de `Bash` ; SSH sur le serveur (hors code).
- **Frontières de confiance** : Internet → Caddy (TLS) ; Caddy → agent (réseau Docker interne) ; requête HTTP → agent LLM (la consigne et tout contenu lu par l'agent sont non fiables) ; agent → conteneur (Bash) ; serveur → navigateur (contenu produit par l'agent).
- **Protections en place** : jeton porteur unique comparé en temps constant ; plafond `MAX_TURNS` et `MAX_BUDGET_USD` par tâche, le client ne peut que le baisser ; dossier par tâche ; garde contre la traversée de chemin et taille max à la lecture ; conteneur non-root avec limites RAM/CPU ; agent non publié ; outils de l'agent en liste blanche ; `textContent` côté client ; annulation de l'agent à la déconnexion.
- **Risques connus et acceptés** (projet mono-utilisateur) :
  - L'agent a `Bash` dans le conteneur : il peut lire ses variables d'environnement, donc `ANTHROPIC_API_KEY` **et** `AGENT_TOKEN`, et les dossiers des autres tâches. Le cloisonnement « reste dans ton dossier » n'est qu'une consigne du system prompt, pas une contrainte.
  - Accès réseau sortant non restreint depuis le conteneur (exfiltration possible par injection de consigne).
  - Aucune identité au-delà du jeton partagé : pas d'utilisateurs, pas de révocation fine, pas de journal d'accès applicatif.
  - Pas de limite de débit ni de concurrence : le budget est plafonné par tâche, pas par période.
  - Jeton stocké dans le `localStorage` du navigateur ; aucune en-tête CSP ni de sécurité ajoutée par l'application ou Caddy.
  - `GET /jobs/...` : un `job_id` connu suffit avec le jeton ; pas de propriétaire de tâche.

**Kanban (étape 1).** Actifs : intégrité du tableau, authenticité des auteurs de commentaires, historique des exécutions. Entrées : arguments des outils MCP (produits par un LLM, non fiables), variables `KANBAN_ACTOR`/`KANBAN_DB`, fichier SQLite lisible par les processus locaux de l'utilisateur. Protections : SQL paramétré, filtres validés, identité figée au démarrage et échec fermé, liste fermée de champs modifiables, table de transitions fermée, transaction `BEGIN IMMEDIATE`, longueurs maximales, budget fini et positif, seules les `KanbanError` traversent vers le client. Risques acceptés : chaque session Claude Code lance son propre serveur qui nettoie au démarrage (inoffensif tant qu'aucune exécution réelle n'existe) ; l'identité protège contre le LLM, pas contre l'utilisateur local ; texte des cartes non filtré (injection pour les futurs agents, étape 3) ; `list_cards` non paginé ; fichier créé avec l'umask par défaut.

**Kanban (étape 2, HTTP).** Frontière nouvelle : Internet → `/mcp`. Protections : gardien devant MCP (401 uniforme), quatre jetons distincts comparés en temps constant, aucun passe-droit localhost, Host et origine contrôlés par le SDK (421 pour un Host inconnu), corps limité à 4 Mio, jetons jamais journalisés ni cités dans un message. Durcissement 3 : jetons distincts de `AGENT_TOKEN`, variables de jetons masquées à l'agent `/run`, `/mcp` en `POST` seulement, erreurs imprévues génériques, 403 sur `Origin` testé. Risques acceptés : l'agent de l'API (`Bash`) lit encore `/proc/<pid>/environ` (même utilisateur : le masquage ne bat que `env` et `printenv`) et peut écrire dans `/data/kanban.db` (isolation réelle à l'étape 3) ; `ANTHROPIC_API_KEY` reste visible ; pas de limite de débit sur `/mcp` ; le masquage dépend de l'ordre de fusion `os.environ` puis `options.env` du SDK `claude_agent_sdk` (non épinglé) ; les noms de variables sont dupliqués entre `app/main.py` et `guard.py`, sans test qui les compare ; le journal repose sur `logging.lastResort`.

## Tests

- `tests/test_startup.py` (import de `app.main`, `/health`, `/`, 401 sur `/run`) et `tests/test_socle.py`, qui teste l'outillage (`make -n`, gitleaks sur dossiers temporaires, contenu de `pyproject.toml`, `Makefile`, CI).
- Presque aucun test de `app/main.py` (démarrage seulement) ni du client web.
- Seams disponibles pour les tests futurs : l'application FastAPI via `fastapi.testclient.TestClient` (`httpx` est en dépendance de dev) ; `query` du SDK, importé dans `app.main`, est le point à remplacer par un faux pour ne pas appeler l'API Anthropic. Contrainte : `app.main` lit `AGENT_TOKEN` à l'import, donc les tests doivent le définir avant l'import.
- Kanban : 365 tests au total (tout le dépôt), passant par `Board` (construit par `open_board(":memory:")` ou sur fichier) et par `create_server(env)` avec `list_tools`/`call_tool` en mémoire.
- Commande : `make check` (ruff format, ruff check, mypy, lint-imports, gitleaks, puis pytest), identique en local et en CI (GitHub Actions, à chaque push et pull request).

## Décisions

- FastAPI + Claude Agent SDK dans un seul module, pour un projet personnel démarré par un tutoriel de déploiement (voir `README.md`).
- Caddy en frontal pour le TLS automatique ; l'agent n'est joignable que par le réseau Docker.
- SSE via `fetch` plutôt qu'`EventSource`, pour pouvoir envoyer l'en-tête `Authorization`.
- File asyncio entre producteur et consommateur, pour émettre des pings sans interrompre l'agent.
- Outillage de l'usine (ticket 00 du socle) : `uv` pour le développement, `make check` à 5 portes, mypy strict, import-linter, gitleaks.
- Configuration de l'outillage : `pythonpath = ["."]` dans pytest ; exception gitleaks `.env` ancrée (`(^|/)\.env$`).
- Kanban : cœur pur et port `Store` à un seul adaptateur (pour F-006 et pour exprimer « vérifier puis écrire » comme une transaction), SQLite en WAL, MCP stdio local ; dépendances `mcp>=2.3,<3` et `pydantic>=2` explicites. `requirements.txt` (image Docker) inchangé : le serveur tourne sur le poste. Étape 2 : une seule application Starlette (`app.server`) qui monte l'API et `/mcp`, fabrique `create_app` plutôt qu'un objet `app` (importable sans jetons), MCP sans état avec réponses JSON, jeton par acteur plutôt que `KANBAN_ACTOR` en HTTP, `Mount("/")` pour l'API inchangée. Décisions Q1 à Q10 : `docs/features/kanban-etape-2-http/decisions.md`. Aucun ADR à ce jour.

## Limites

- **Zones sans tests** : tout `app/main.py` (authentification, plafond de budget, création de tâche, traduction `to_events`, troncature, flux SSE, ping, annulation, garde de traversée de chemin, codes 400/404/413) et tout `app/static/index.html`.
- **Cœur et adaptateurs mêlés** : `app/main.py` mélange logique, entrées-sorties (fichiers, SDK, HTTP) et configuration globale lue à l'import ; la règle F-006 (cœur pur) n'est pas encore appliquée et aucun contrat import-linter ne la vérifie.
- **Configuration à l'import** : constantes de module issues de l'environnement, difficiles à faire varier en test.
- **Deux sources de dépendances** : l'image Docker installe `requirements.txt`, non figé, alors que le développement utilise `pyproject.toml` + `uv.lock` ; l'image peut diverger de ce qui est testé.
- **Python** : l'image utilise 3.12, `pyproject.toml` cible 3.11 minimum.
- **Stockage** : `/work` grossit sans purge ; aucune trace des tâches passées (pas d'historique, pas de coût cumulé).
- **`POST /run`** : pas d'annulation si le client se déconnecte ; seule limite de durée, le `read_timeout` de 15 min de Caddy.
- **Sécurité** : voir les risques acceptés de la section Sécurité ; ils deviennent bloquants dès que le service s'ouvre à d'autres utilisateurs.
- **Durcissement restant (mineur, avant l'étape 3)** : `_run` lit encore `ended_at` strictement (une ligne `running` à `ended_at` illisible arrêterait le démarrage) ; `_lenient_datetime` ne journalise rien ; `_clip` n'attrape que `ValueError` (passer à `Exception` avant d'exposer `start_run`/`finish_run`) ; `finish_run` sur une exécution à `started_at` illisible n'a pas de test ; un budget mal typé envoyé par MCP est refusé par le message Pydantic du SDK, non par `InvalidInput`. À l'étape 3, tester aussi les refus de `start_run`/`finish_run` par l'adaptateur des orchestrateurs (F-014).
- **Durcissement 3, restant (mineur)** : test comparant les listes de noms de jetons de `app/main.py` et `guard.py` ; épingler `claude_agent_sdk` (et `mcp`) ; `HEAD` et `OPTIONS` hors des tests du 405 ; `return` de `list_cards` hors de `_tool_errors` ; jeton fait d'espaces accepté ; contrôle `AGENT_TOKEN` lu dans l'`env` reçu, non `os.environ`.
- **Kanban** : étapes 1 et 2 (tableau, règles, MCP stdio et HTTP authentifié) ; aucun agent déclenché, pas de permissions par acteur (étape 3). Critères 15 et 20 de l'étape 2 (carte qui survit à `docker compose up -d --build`, Claude Code à travers Caddy) à vérifier après déploiement. Deux processus serveur sur un même fichier (stdio et HTTP) peuvent se marcher dessus au nettoyage de démarrage ; sauvegarde du fichier à la main (`.backup`, voir README). Le passage du dépôt en public reste une décision séparée (`gitleaks git` sur l'historique d'abord).

## Journal

- 2026-11-17 : socle intégré (outillage `make check`, documentation de l'existant, correction du démarrage). Voir `docs/CHANGELOG.md`.
- 2026-11-18 : Kanban étape 1 intégré (serveur MCP stdio + SQLite, 6 outils).
- 2026-11-18 : durcissement de l'étape 1 intégré (messages bornés, types stricts, dates sans fuseau).
- 2026-11-18 : durcissement 2 intégré (bornes de `finish_run`, messages bornés de `start_run`/`finish_run`, champs inconnus plafonnés, dates lues d'une seule façon).
- 2026-11-18 : Kanban étape 2 intégré (MCP en HTTP authentifié par jeton, une seule application, volume `kanban-data`). Déploiement et critères 15 et 20 restent à faire.
- 2026-11-19 : durcissement 3 intégré (jetons distincts et non vides, agent `/run` sans jetons, `/mcp` en `POST` seulement, erreurs imprévues génériques). Vérifications de production à faire après déploiement : 405 sur `GET /mcp`, démarrage avec le vrai `.env`.
