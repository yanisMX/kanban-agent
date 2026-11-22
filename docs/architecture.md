# Architecture du projet

Status: draft (mis à jour le 2026-11-22 : durcissement 4 ; étape 3 du Kanban, orchestrateur et agents ; l'API `/run` et la page web sont retirées)

Document court, lu au démarrage par chaque agent. Il décrit le système **tel qu'il est** ; l'intégrateur y reporte les changements de chaque fonctionnalité au merge.

## Vue d'ensemble

Un tableau Kanban pour un seul utilisateur, son propriétaire, servi en MCP HTTP, et un **orchestrateur** qui exécute des agents Claude (Claude Agent SDK) sur les cartes. L'utilisateur crée une carte « Rapport » avec Claude Code (via `/mcp`) et la déplace en « En cours » : l'orchestrateur lance d'abord un agent de **tri** (`triage`, sans outils : la carte est-elle prête, ou faut-il des questions ?), puis un agent de **réalisation** (`work`, outils de fichiers et web) qui écrit `rapport.md` dans le dossier de la carte ; le serveur le convertit au besoin en PDF ou Word et le sert en téléchargement. La carte passe en « À relire » ou en « Échec ». L'ancienne API `/run`, la page web et `AGENT_TOKEN` n'existent plus.

Déploiement : un conteneur `agent` (une seule application Starlette, `app.server:create_app`, lancée par uvicorn, port 8000, non exposé) derrière un conteneur `caddy` (seul exposé, 80/443, HTTPS automatique), sur un serveur Hetzner, via `docker compose`. L'image embarque pandoc et Typst (versions et SHA-256 épinglées).

```
Claude Code / curl ──HTTPS──▶ caddy ──▶ app/server.py (create_app)
                                         ├─ /health
                                         ├─ /mcp ─▶ guard.BearerGuard (jeton user) ─▶ http_app ─▶ build_server ─▶ Board ─▶ /data/kanban.db
                                         ├─ /cards/{id}/deliverable ─▶ BearerGuard ─▶ deliverable_http ─▶ LocalCardFiles
                                         └─ lifespan : Orchestrator.run_forever() ─▶ AgentRunner (SdkRunner) ─▶ API Anthropic
                                                        dossier par carte : /work/cards/<id>/ (volume agent-work)
```

```
Claude Code ──stdio (JSON-RPC)──▶ app/kanban/mcp_server.py ──▶ board.py (cœur) ──port Store──▶ sqlite_store.py ──▶ fichier SQLite
```

Le mode stdio (`python -m app.kanban`, acteur par `KANBAN_ACTOR`) reste en place ; il ne déclenche aucun agent.

## Modules

| Module | Responsabilité | Interface publique |
|--------|----------------|--------------------|
| `app/__init__.py` | Paquet vide. | — |
| `app/kanban/model.py` | Cœur : littéraux (statuts, rôles, acteurs, raisons d'échec, `Stage` = `triage`/`work`, issues d'exécution) et modèles Pydantic (`ReportParams`, cartes avec `stage`, commentaires, exécutions avec `budget_usd`, `cost_estimated`, `cancel_requested`, `Schedule`). | Types. |
| `app/kanban/errors.py` | Cœur : erreurs métier (`KanbanError` et sous-classes, dont `UnknownActor`, `InvalidInput`). | Exceptions. |
| `app/kanban/board.py` | Cœur : `Board` (validation, machine à états, phase `stage` posée par les déplacements, verrou pendant une exécution sauf annulation par `user`, acteur vérifié à chaque appel, horloge injectée), ports `Store`/`Transaction` (Protocol), `parse_actor`. Sans entrée-sortie. | `Board.create_card/list_cards/get_card/update_card/move_card/add_comment` (MCP), `start_run/finish_run(outcome=...)/recover_interrupted_runs/schedule` (orchestrateur ; `finish_run` ajoute les commentaires automatiques sous l'acteur du profil). |
| `app/kanban/sqlite_store.py` | Adaptateur SQLite : schéma `user_version = 2`, migration v1 → v2 sous `BEGIN IMMEDIATE` (version relue sous verrou ; base sans version mais avec tables : `SchemaVersionError`), WAL, SQL paramétré ; toutes les dates passent par `_parse_datetime` (sans fuseau = UTC) ; `runs.started_at` illisible lu comme `None`. | `open_board(path \| ":memory:", clock=None)`. |
| `app/kanban/mcp_server.py` | Adaptateur MCP (SDK `mcp` 2.3, `MCPServer`) : `build_server(board, actor_of)` enregistre les six outils une fois pour stdio et HTTP (l'acteur vient d'un fournisseur, appelé dans chaque outil) ; `create_server` lit `KANBAN_ACTOR` et `KANBAN_DB`, nettoie les exécutions interrompues, enregistre 6 outils (`max_budget_usd` de `create_card` typé `StrictFloat | StrictInt | None` : le SDK ne convertit plus `True` ni `"2"` ; schéma publié `anyOf: [number, integer, null]`), traduit `KanbanError` en `ToolError` par un gestionnaire privé `_tool_errors` commun aux six outils : toute autre exception est journalisée (`logger.exception`, niveau `ERROR`, pile comprise) et le client reçoit `Erreur interne du serveur.` (exception non chaînée ; le SDK ajoute le préfixe `Error executing tool <nom>: `). | `build_server(board, actor_of)`, `create_server(env)`, `main()` ; `python -m app.kanban` (`__main__.py`). |
| `app/kanban/guard.py` | Gardien ASGI pur (sans `mcp` ni `fastapi`) : `load_tokens` lit et valide le seul jeton `KANBAN_TOKEN_USER` (32 caractères au moins ; un ancien jeton d'agent présent dans l'environnement est ignoré, donc refusé en 401), `BearerGuard` répond 401 avant tout le reste ou dépose l'acteur dans le scope, `actor_of` le relit (seul `user`). Jeton comparé en octets, en temps constant ; schéma `Bearer` insensible à la casse ; aucune exception pour localhost. | `load_tokens(env)`, `TokenConfigError`, `BearerGuard(app, tokens)`, `actor_of(scope)`. |
| `app/kanban/http_app.py` | Adaptateur MCP HTTP : `/mcp` gardé puis limité à `POST` (405 sinon, après le 401), sans état, réponses JSON, Hosts et origines autorisés depuis `DOMAIN` ; ouvre `KANBAN_DB` ; nettoie au démarrage les exécutions interrompues ; expose le tableau (`app.state.board`) pour que la racine le partage avec l'orchestrateur. | `create_kanban_app(env, clock=None)`. |
| `app/server.py` | Racine de composition : lit une fois jetons, limites (`load_limits`), prompts (`load_prompts`) et `WORK_ROOT` ; monte `/health`, `/mcp` et `/cards/{id}/deliverable` (toute autre route : 404) ; le lifespan nettoie le tableau, démarre `Orchestrator.run_forever()` et l'arrête (`shutdown`) avant de fermer le tableau. Toute erreur de configuration empêche de démarrer, sans citer de secret. Au sommet des imports. | `create_app(env=None, *, runner=None, clock=None)` (`runner=None` : `SdkRunner`), lancée par `uvicorn app.server:create_app --factory`. |
| `app/orchestrator/ports.py`, `results.py`, `profiles.py` | Noyau pur de l'orchestrateur : `AgentRequest`/`AgentOutcome`, ports `AgentRunner`, `CardFiles`, `Converter`, `DeliveryError` ; `TriageResult` (`ready` sans question, `needs_info` avec 1 à 5) et `ReportResult` (revalidés par le serveur) ; `PROFILES` (`triage` : Haiku, aucun outil, 3 tours, 0,05 $, 60 s ; `work` : Sonnet, `Read/Write/Edit/Glob/Grep/WebSearch/WebFetch`, 20 tours, 0,50 $ abaissable par la carte, 600 s) et `load_limits` (`MAX_TURNS`, `MAX_BUDGET_USD`, `DAILY_BUDGET_USD`, `MAX_CONCURRENT_RUNS`). | Types, `load_limits(env)`. |
| `app/orchestrator/reconciler.py` | `Orchestrator` : `reconcile_once()` lit `Board.schedule`, traite les annulations, la pause de limite d'usage, la concurrence (une exécution à la fois) et le plafond quotidien (jour UTC), puis lance la prochaine carte (file par `id` croissant) : tri puis réalisation, revalidation du résultat, livrable `.md`, clôture avec issue ; coût, durée et identifiants bornés ; échecs (`error`, `timeout`, `budget`, `rate_limited`…) avec un commentaire automatique. Chaque exécution est une tâche asyncio bornée par `timeout`. | `Orchestrator(...).reconcile_once()`, `run_forever()`, `shutdown()`. |
| `app/orchestrator/prompts.py` et `prompts/` | Prompts versionnés dans le dépôt (règles communes, *Definition of Ready*, rôle, un workflow par type de rapport, tri) ; `load_prompts()` refuse de démarrer s'il en manque (`PromptsMissing`) ; `user_message` échappe le contenu de la carte (non fiable). | `load_prompts()`, `Prompts.system_prompt/user_message`. |
| `app/orchestrator/path_guard.py` | Garde de tous les appels d'outils de l'agent (hook `PreToolUse`) : refuse tout chemin ou motif `Glob`/`Grep` hors du dossier de la carte, `..`, chemins absolus, et tout motif contenant `{`, `}` ou `..` ; contrôle l'URL de `WebFetch` sans résolution DNS (`https` seul, pas d'identifiants, pas de `\` ni d'espace, IP littérales non globales refusées sous toutes leurs formes, noms sans point et `.localhost` refusés, messages fixes sans l'URL) ; tout outil hors liste blanche. | `check_tool_call(tool_name, tool_input, root)`. |
| `app/orchestrator/sdk_runner.py` | Seul adaptateur qui importe `claude_agent_sdk` : `build_options` par profil (outils en liste blanche, `setting_sources=[]`, aucun MCP, environnement sans jeton du tableau), traduction des messages en `AgentOutcome`, détection de la limite d'usage (`rate_limited`, `resets_at`). | `SdkRunner`, `build_options(request)`. |
| `app/orchestrator/card_files.py`, `conversion.py`, `no_images.lua` | `LocalCardFiles` : dossier par carte (`workdir`, `listing`, `deliver`, `deliverable`) ; `convert_report` : Markdown vers PDF (pandoc → Typst) ou Word (pandoc) dans des processus isolés (`--sandbox`, filtre Lua qui retire images, contenu brut et attributs `typst:*`/`tex:*`/`latex:*`/`html:*`, fixe des largeurs de colonnes proportionnelles au contenu et, pour Typst, rend les tableaux sécables par un bloc constant ajouté après le nettoyage, `--data-dir` et `HOME` vides, Typst `--root` sur la carte), bornés par `timeout`, écriture atomique. | `LocalCardFiles`, `convert_report(card_dir, fmt, timeout=...)`. |
| `app/orchestrator/deliverable_http.py` | Route `GET /cards/{id}/deliverable` : acteur `user` seul (401 sinon, 405 hors `GET`), 404 si carte ou livrable absent, pièce jointe typée, `nosniff`, `no-store` ; aucun paramètre de chemin lu. | `deliverable_app(board, files)`. |
| `tests/test_kanban_*.py`, `test_orchestrator_*.py`, `test_path_guard.py`, `test_sdk_runner.py`, `test_prompts.py`, `test_conversion.py`, `test_deliverable.py`, `test_retraits.py`, `test_server_orchestrator.py`, `orchestrator_fakes.py` | Tableau (cartes, phase, migration, annulation, issues, exécutions, MCP, contrats d'import) et orchestrateur (cycle, garde-fous, garde de chemins, prompts, conversion, livrable, retraits). Passent par `Board`, `create_server`, `Orchestrator.reconcile_once()` avec un faux runner et une horloge injectée (`orchestrator_fakes.py`), et par `create_app`. | — |
| `tests/test_kanban_guard.py`, `test_kanban_http.py`, `test_server.py`, `test_server_e2e.py`, `test_deploy.py` | Gardien, MCP HTTP, application composée, bout en bout (vrai uvicorn, client MCP officiel), fichiers de déploiement. | — |
| `tests/test_token_separation.py`, `test_agent_env.py` | Un seul jeton (`user`) ; aucune trace des anciens jetons dans `app`, `.env.example`, déploiement ; environnement des agents et `Dockerfile` en `USER app`. | — |
| `tests/test_socle.py` | Tests de l'outillage de contrôle (ticket 00 du socle). | — |
| `tests/test_startup.py` | Démarrage de `app.server` : `/health` et 401 sans jeton sur `/mcp` (ticket 02 du socle, adapté à l'étape 3). | — |
| Outillage | `Makefile` (`check` = `lint` puis `test`), `pyproject.toml` (ruff, mypy strict, pytest, import-linter), `uv.lock`, `.gitleaks.toml`, `.github/workflows/ci.yml` (pandoc et Typst installés aux versions épinglées). | `make lint`, `make test`, `make check`, `make format`. |
| Déploiement | `Dockerfile` (python 3.12-slim, utilisateur `app` non-root, healthcheck sur `/health`), `docker-compose.yml` (limites 2 Go / 1,5 CPU, volumes `agent-work` et `claude-state`), `Caddyfile` (reverse proxy, `read_timeout 15m`), `.env.example`. Étape 2 : volume `kanban-data:/data` (propriété de `app`, `KANBAN_DB=/data/kanban.db`), paquet `sqlite3` dans l'image, `CMD uvicorn app.server:create_app --factory`, `mcp` et `pydantic` dans `requirements.txt`, `KANBAN_TOKEN_USER`, `DAILY_BUDGET_USD`, `ANTHROPIC_API_KEY` ou `CLAUDE_CODE_OAUTH_TOKEN` dans `.env.example` ; étape 3 : pandoc et Typst épinglés (version et SHA-256) dans l'image, `AGENT_TOKEN`, `MODEL` et les jetons `triage`/`worker`/`reviewer` retirés de `.env.example` et de `deploy.yml`. | Seule voie : après une CI verte sur un push de `main`, `.github/workflows/deploy.yml` (`contents: read`, aucune action tierce) appelle par SSH `/home/deploy/bin/kanban-deploy` (`scripts/deploy-hook.sh`, commande forcée de sa clé) avec le SHA ; stdin porte le jeton éphémère du job et le `.env` construit depuis les secrets. Le point d'entrée vérifie le SHA (commit de `origin/main`), prend le verrou `flock`, lit le dépôt avec le jeton, n'accepte que les noms de `.env.example`, écrit `.env` en 600, puis exécute `scripts/server-deploy.sh` du commit visé : clone non modifié, `git checkout --detach`, `docker compose up -d --build`, `/health`. Serveur neuf : `deploy/cloud-init.yml`. Projet Compose nommé `agent-hetzner` (`name:`), indépendant du dossier. |

Outils MCP (exactement six, aucun paramètre d'auteur) : `list_cards(status?, role?)`, `get_card(id)`, `create_card(role, title, description, params, workflow_override?, max_budget_usd?)`, `update_card(id, changes)`, `move_card(id, status)`, `add_comment(id, body)`. Configuration : stdio : `KANBAN_ACTOR` (obligatoire), `KANBAN_DB` ; HTTP : `KANBAN_TOKEN_USER` (obligatoire, 32 caractères au moins ; sinon refus de démarrer, message sans valeur), `DOMAIN`, `KANBAN_DB`, `WORK_ROOT` (`/work`), `MAX_TURNS`, `MAX_BUDGET_USD`, `DAILY_BUDGET_USD` (3), `ANTHROPIC_API_KEY` ou `CLAUDE_CODE_OAUTH_TOKEN`.

Routes HTTP de `app/server.py` :

| Route | Jeton | Rôle |
|-------|-------|------|
| `GET /health` | non | `{"ok": true}`. |
| `POST /mcp` | `user` | Les six outils du tableau (autre méthode : 405). |
| `GET /cards/{id}/deliverable` | `user` | Télécharge `rapport.md`, `.pdf` ou `.docx` selon `output_format` de la carte (404 si absent). |

Toute autre route (`/`, `/run`, `/run/stream`, `/jobs/…`) répond 404.

## Invariants

| Invariant | Contrôle |
|-----------|----------|
| Le code de `app` n'importe aucun outil de test (`pytest`). | Contrat import-linter, `make lint`. |
| Types stricts sur `app` et `tests`. | mypy `strict = true`, `make lint`. |
| Aucun secret dans le dépôt (`.env` ignoré par Git). | gitleaks, `make lint` ; `.gitignore`. |
| `make check` s'arrête à la première porte rouge, sans seuil de couverture. | `tests/test_socle.py`. |
| L'agent n'est pas exposé directement : seul Caddy publie des ports. | Non vérifié (`docker-compose.yml`). |
| Le cœur du Kanban (`model`, `errors`, `board`) n'importe aucune entrée-sortie (`sqlite3`, `os`, `subprocess`, `socket`, `mcp`, `fastapi`, `claude_agent_sdk`). | Contrat import-linter, `make lint`. |
| L'acteur vient de `KANBAN_ACTOR` au démarrage, jamais d'un argument d'outil ; absent ou inconnu, le serveur refuse de démarrer (F-007). | `tests/test_kanban_mcp.py`, `tests/test_kanban_comments.py`. |
| Les six outils MCP sont exactement la liste ci-dessus : ni suppression, ni opération d'exécution. | `tests/test_kanban_mcp.py`. |
| Un statut ne change que par `move_card` selon la table de transitions ; `update_card` refuse `status`, `failed`, `revision_count` et tout champ inconnu. Le 3e rejet est accepté et marque la carte en échec `too_many_rejections`. | `tests/test_kanban_moves.py`, `tests/test_kanban_update.py`. |
| Vérifier puis écrire se fait dans une transaction unique ; au plus une exécution `running` par carte (index unique partiel). | `tests/test_kanban_runs.py`. |
| Les messages d'erreur du cœur sont bornés : valeur citée tronquée à 50 caractères (`…`), au plus 10 erreurs de validation listées puis « … N autres erreurs omises ». | `tests/test_kanban_bounded_messages.py`. Couvre aussi `kind` de `start_run`, `status`/`cost_usd`/`duration_ms` de `finish_run` et la liste des champs inconnus de `update_card` (10 noms au plus, puis « … N autres omis »). `_clip` ne lève jamais pour un entier de plus de 4 300 chiffres. | idem, `tests/test_kanban_run_bounds.py`, `tests/test_kanban_unknown_fields.py`. |
| `max_budget_usd` est un nombre fini positif : booléens et chaînes refusés (`InvalidInput`) à `create_card` et `update_card`. `finish_run` refuse `cost_usd`/`duration_ms` booléens ou de mauvais type et `session_id` de plus de 200 caractères, sans rien écrire. | `tests/test_kanban_strict_types.py`. |
| Le nettoyage au démarrage accepte une date `runs.started_at` sans fuseau (lue comme UTC) ou illisible (`Run.started_at` vaut alors `None`, durée enregistrée `0`, valeur laissée en base) et marque l'exécution `interrupted`. Les dates des cartes et commentaires sont lues comme celles des exécutions (sans fuseau = UTC). | `tests/test_kanban_naive_dates.py`, `tests/test_kanban_dates.py`. |
| `finish_run` refuse (`InvalidInput`, avant toute écriture) un `cost_usd` > 1 000 et un `duration_ms` > 604 800 000 (7 jours), y compris `10**400` et `2**63`. Les bornes sont acceptées. | `tests/test_kanban_run_bounds.py`. |
| En HTTP, l'acteur vient du jeton, jamais d'un argument (F-007) ; sans jeton valide, 401 avant MCP, depuis toute adresse (localhost compris) ; jeton absent, vide ou de moins de 32 caractères : refus de démarrer. | `tests/test_kanban_guard.py`, `test_kanban_http.py`, `test_server.py`, `test_server_e2e.py`. |
| Les six outils et les refus sont identiques en stdio et en HTTP (un seul `build_server`). | `tests/test_kanban_http.py`, `test_kanban_mcp.py`. |
| Le gardien n'importe ni `mcp`, ni `fastapi`, ni les adaptateurs ; `app.server` est au sommet (ni `app.kanban` ni `app.orchestrator` ne l'importent). | Contrats import-linter, `make lint`. |
| Aucun `ports:` sur `agent`, conteneur non-root, base dans un volume dédié ; `/mcp` n'accepte que `POST` ; une erreur imprévue d'un outil donne un message générique et une trace `ERROR`. | `tests/test_deploy.py`, `test_kanban_methods.py`, `test_kanban_internal_errors.py`. |
| `sqlite_store` n'importe pas `mcp` ; le tableau (`app.kanban`) ignore l'orchestrateur ; seul `sdk_runner` importe `claude_agent_sdk` ; le noyau de l'orchestrateur (`ports`, `results`, `profiles`, `prompts`, `reconciler`) est pur. | Contrats import-linter, `make lint`. |
| L'identité vient du jeton (`user`) ou des profils de l'orchestrateur, jamais d'un argument (F-007) ; les agents n'ont aucun jeton ni accès MCP ; un ancien jeton d'agent est refusé en 401. | `tests/test_token_separation.py`, `test_retraits.py`, `test_agent_env.py`. |
| Au plus une exécution à la fois ; file par `id` croissant ; une carte en Échec n'est jamais relancée ; une exécution qui échoue ou est annulée close la carte avec un commentaire automatique. | `tests/test_orchestrator_cycle.py`, `test_kanban_stage.py`. |
| Garde de chemins : tout outil de l'agent reste dans le dossier de la carte ; `Bash` refusé ; l'agent de tri n'a aucun outil. | `tests/test_path_guard.py`, `test_sdk_runner.py`. |
| Garde-fous : durée maximale par exécution, budget par exécution et plafond quotidien (minuit UTC), pause sur limite d'usage (`resets_at`, 15 min à défaut, plafonnée à 24 h), coût estimé au budget quand il est inconnu. | `tests/test_orchestrator_guards.py`, `test_kanban_run_bounds.py`. |
| Annulation par `user` : exception au verrou, course avec la fin de l'exécution, clôture `cancelled` au coût du budget (estimé). | `tests/test_kanban_cancel.py`. |
| Schéma v2 : une base v1 est migrée sans perte, une base d'une version plus récente refuse de démarrer. | `tests/test_kanban_migration.py`. |
| Conversion : pandoc/Typst isolés ; aucun contenu brut ni image, aucune lecture hors de la carte, délai borné ; versions épinglées concordantes entre `Dockerfile` et CI. | `tests/test_conversion.py`. |
| La route du livrable n'accepte que `user` en `GET`, ne lit aucun chemin de la requête, répond 404 si absent. | `tests/test_deliverable.py`. |
| Le contenu des cartes est échappé dans le message envoyé aux agents ; sorties revalidées par le serveur (`TriageResult`, `ReportResult`) ; prompts requis au démarrage. | `tests/test_prompts.py`, `test_orchestrator_cycle.py`. |
| Rien n'est écrit sur la sortie standard du serveur MCP (elle porte le protocole). | Revue seulement. |

## Flux

**Création et déclenchement.** Claude Code appelle `/mcp` (jeton `user`) : `create_card`, puis `move_card` vers « En cours ». `move_card` pose la phase de la carte (`stage` : `triage` depuis « À faire », `work` depuis « À relire » ou après un tri prêt) ; aucun appel ne lance un agent.

**Un passage de l'orchestrateur (`reconcile_once`, répété par `run_forever`).** `Board.schedule` → annulations (tâche annulée, ou exécution orpheline close `cancelled` par `run.card_id`, sans relire la carte) → pause de limite d'usage → concurrence (une exécution) → plafond quotidien → prochaine carte (`id` croissant, hors Échec) → `start_run` → agent (`AgentRunner.run`, dans une tâche asyncio bornée par `timeout`) → revalidation du résultat structuré → pour `triage` : issue `ready` (phase `work`, la carte repart) ou `needs_info` (questions en commentaire, retour à « À faire ») ; pour `work` : `rapport.md` déposé dans le dossier de la carte, conversion PDF ou Word si demandée, carte en « À relire » → `finish_run(outcome=...)` avec coût, durée et commentaire. Une erreur, un délai, un dépassement de budget ou un résultat invalide clôt l'exécution et met la carte en Échec avec un commentaire (fichiers produits listés).

**Annulation.** `user` déplace la carte en cours (exception au verrou) : la tâche est annulée, l'exécution est close `cancelled` au coût du budget (estimé si inconnu), commentaire « Exécution annulée ».

**Téléchargement.** `GET /cards/{id}/deliverable` avec le jeton `user` : le gardien répond 401 avant tout, puis le fichier du format de la carte est servi en pièce jointe.

## Données

- **Kanban** : fichier SQLite (`KANBAN_DB`, `/data/kanban.db` en production, volume `kanban-data`), schéma `user_version = 2`, tables `cards` (avec `stage`), `comments`, `runs` (budget, coût estimé, annulation demandée), contraintes `CHECK` et index unique `one_running_run_per_card` ; pas de suppression. Dates en ISO 8601 UTC, `params` en JSON validé par le cœur à chaque écriture. Migration automatique v1 → v2 au démarrage ; sauvegarder la base avant le premier déploiement de l'étape 3.
- **Dossiers de cartes** : `WORK_ROOT/cards/<id>/` (volume `agent-work`), un par carte : fichiers de l'agent et `rapport.md`/`.pdf`/`.docx`. Aucune purge. L'état du CLI Claude est dans `/home/app/.claude` (volume `claude-state`).
- **Configuration** (`.env`) : `ANTHROPIC_API_KEY` ou `CLAUDE_CODE_OAUTH_TOKEN`, `KANBAN_TOKEN_USER`, `DOMAIN`, `WORK_ROOT`, `MAX_TURNS` (20), `MAX_BUDGET_USD` (0,50), `DAILY_BUDGET_USD` (3) ; `MAX_CONCURRENT_RUNS` existe mais n'est pas dans `.env.example` (1). `AGENT_TOKEN`, `MODEL` et les jetons `triage`/`worker`/`reviewer` n'existent plus.
- La dépense du jour est calculée depuis la table `runs` (rien en mémoire n'est vital : un redémarrage nettoie les exécutions interrompues).

## Sécurité

Modèle complet de l'étape 3 : `docs/features/kanban-etape-3-agents/architecture.md`, section « Menaces » (M1 à M16).

- **Actifs** : `CLAUDE_CODE_OAUTH_TOKEN`/`ANTHROPIC_API_KEY`, quota et dépense, `KANBAN_TOKEN_USER`, intégrité de `/data/kanban.db`, dossiers de cartes et livrables, prompts système.
- **Points d'entrée** : `/mcp` et `GET /cards/{id}/deliverable` (jeton `user`) ; contenu des cartes et pages web lues par les agents (non fiables) ; `rapport.md` produit par l'agent et converti par le serveur ; SSH sur le serveur (hors code).
- **Frontières** : Internet → Caddy (TLS) → agent (réseau Docker) ; contenu non fiable → agent LLM ; agent → système de fichiers ; agent → orchestrateur → tableau ; `rapport.md` → pandoc/Typst ; migration de la base.
- **Protections en place** : un seul jeton, comparé en temps constant, 401 avant tout, aucun passe-droit localhost ; agents sans `Bash`, sans MCP, sans jeton, avec outils en liste blanche et garde de chemins sur le dossier de la carte ; prompts versionnés, contenu des cartes échappé ; résultat des agents revalidé, issue choisie par l'orchestrateur ; durée, budget par exécution, plafond quotidien et pause sur limite d'usage ; conversion isolée (sandbox, sans images ni contenu brut, dossiers de données vides, délai) ; livrable en pièce jointe `nosniff`, `no-store` ; conteneur non-root, limites RAM/CPU, agent non publié ; erreurs d'outils génériques.
- **Risques connus et acceptés** (projet mono-utilisateur) :
  - `WebFetch` et `WebSearch` donnent un accès réseau sortant sans filtre : exfiltration par injection de consigne possible, et SSRF : `WebFetch` refuse les adresses littérales non publiques et les noms sans point (durcissement 4), mais un nom public qui résout vers une adresse privée passe ; remède hors code : pare-feu de sortie du conteneur.
  - Le garde de motifs laisse passer `[.][.]/*` et `.\./*` (mineur, noms de fichiers seulement) ; le refus de `..` comme sous-chaîne refuse aussi `a..b.md` dans un motif.
  - Livrable : ouvert en `O_NOFOLLOW` et servi depuis le descripteur ; un dossier de carte remplacé par un lien n'est pas couvert (l'agent n'a aucun outil qui crée un lien).
  - Le jeton d'abonnement sert à un usage personnel ; l'ouvrir à d'autres personnes demande une clé API. Il partage le quota avec Claude Code sur le Mac ; si l'usage supplémentaire est activé, seul le plafond quotidien protège.
  - `claude-agent-sdk` n'est pas épinglé dans `requirements.txt` (version testée 0.2.183).
  - Pas de limite de débit sur `/mcp` ; l'identité protège contre le LLM, pas contre l'utilisateur local ; chaque session stdio lance son propre serveur qui nettoie au démarrage.
  - Le texte des cartes n'est pas filtré (injection : voir l'échappement et le garde ci-dessus) ; `list_cards` non paginé ; `/work` grossit sans purge.

## Tests

- 859 tests (tout le dépôt), passant par `Board` (`open_board(":memory:")` ou fichier), `create_server(env)`, `Orchestrator.reconcile_once()` avec un faux `AgentRunner` et une horloge injectée (`tests/orchestrator_fakes.py`), `check_tool_call`, `build_options`, `convert_report` (pandoc et Typst requis en local) et `create_app` (un test qui met une carte « En cours » doit passer un faux runner).
- `tests/test_socle.py` teste l'outillage ; `tests/test_deploy.py` les fichiers de déploiement (listes de variables de `.env.example` et de `deploy.yml`, versions de pandoc et Typst).
- Commande : `make check` (ruff format, ruff check, mypy, lint-imports, gitleaks, puis pytest), identique en local et en CI (GitHub Actions, à chaque push et pull request).

## Décisions

- Outillage de l'usine : `uv`, `make check` à 5 portes, mypy strict, import-linter, gitleaks ; `pythonpath = ["."]` dans pytest ; exception gitleaks `.env` ancrée.
- Kanban : cœur pur et port `Store` à un seul adaptateur ; SQLite en WAL ; une seule application Starlette (`app.server`, fabrique `create_app`), MCP sans état en HTTP.
- Étape 3 : orchestrateur dans le même processus que le tableau (pas de service séparé), une exécution à la fois, file par `id` ; agents sans MCP ni `Bash` (le serveur écrit le livrable et décide de l'issue) ; tri puis réalisation en deux exécutions ; conversion par pandoc puis Typst dans un processus isolé ; un seul jeton `user` ; l'ancienne API `/run` et la page web retirées. Détail et questions tranchées : `docs/features/kanban-etape-3-agents/decisions.md` et section « Questions tranchées » de son `architecture.md`. Décisions des étapes précédentes : `docs/features/kanban-etape-2-http/decisions.md`. Aucun ADR à ce jour.

## Limites

- **Deux sources de dépendances** : l'image Docker installe `requirements.txt`, non figé (dont `claude-agent-sdk`), alors que le développement utilise `pyproject.toml` + `uv.lock` ; l'image peut diverger de ce qui est testé.
- **Python** : l'image utilise 3.12, `pyproject.toml` cible 3.11 minimum.
- **Stockage** : `/work/cards` grossit sans purge.
- **Contrat d'imports** : le texte de la fonctionnalité promet un contrat qui interdit `app.main` ; il n'existe pas (`app.main` n'existe plus) ; les 404 sont testés dans `tests/test_retraits.py`.
- **Critère 32 (production)** : une carte Rapport en PDF de bout en bout reste à vérifier après déploiement. Ordre : sauvegarder `/data/kanban.db`, déployer, vérifier que le `.env` du serveur ne contient plus `AGENT_TOKEN` ni les trois `KANBAN_TOKEN_*`, supprimer ces secrets GitHub et la variable `MODEL`.
- **Durcissement restant (mineur)** : épingler `claude-agent-sdk` (et `mcp`) ; fermer les mineurs du garde de motifs et des formes IPv6 (SIIT, site-local) ; pare-feu de sortie du conteneur (SSRF par DNS) ; `HEAD` et `OPTIONS` hors des tests du 405 ; jeton fait d'espaces accepté ; `_run` lit `ended_at` strictement ; pas de journal d'une date illisible ; `list_cards` non paginé.
- **Kanban** : stdio et HTTP sur un même fichier peuvent se marcher dessus au nettoyage de démarrage ; sauvegarde à la main (`.backup`, voir README). Le passage du dépôt en public reste une décision séparée (`gitleaks git` sur l'historique d'abord).

## Journal

- 2026-11-17 : socle intégré (outillage `make check`, documentation de l'existant, correction du démarrage). Voir `docs/CHANGELOG.md`.
- 2026-11-18 : Kanban étape 1 intégré (serveur MCP stdio + SQLite, 6 outils).
- 2026-11-18 : durcissement de l'étape 1 intégré (messages bornés, types stricts, dates sans fuseau).
- 2026-11-18 : durcissement 2 intégré (bornes de `finish_run`, messages bornés, champs inconnus plafonnés, dates lues d'une seule façon).
- 2026-11-18 : Kanban étape 2 intégré (MCP en HTTP authentifié par jeton, une seule application, volume `kanban-data`).
- 2026-11-19 : durcissement 3 intégré (jetons distincts, `/mcp` en `POST` seulement, erreurs imprévues génériques).
- 2026-11-20 : Kanban étape 3 intégré (orchestrateur, agents de tri et de rapport, garde de chemins, garde-fous, conversion PDF/Word, route du livrable, schéma v2 ; retrait de l'API `/run`, de la page web et des jetons d'agent). Vérifications de production restantes : critère 32 et nettoyage des secrets.
