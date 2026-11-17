# Architecture du projet

Status: draft

Document court, lu au démarrage par chaque agent. Il décrit le système **tel qu'il est** ; l'intégrateur y reporte les changements de chaque fonctionnalité au merge.

## Vue d'ensemble

Une API HTTP qui fait tourner un agent Claude (Claude Agent SDK) pour un seul utilisateur, son propriétaire. L'utilisateur envoie une consigne (`prompt`) ; le service crée une **tâche** (`job`) avec son propre dossier de travail, y lance l'agent avec des outils de fichiers et `Bash`, puis renvoie le résultat, soit à la fin (JSON), soit au fil de l'eau (Server-Sent Events). Une page web statique sert de client.

Déploiement : un conteneur `agent` (FastAPI + uvicorn, port 8000, non exposé) derrière un conteneur `caddy` (seul exposé, 80/443, HTTPS automatique), sur un serveur Hetzner, via `docker compose`.

```
navigateur / curl ──HTTPS──▶ caddy :443 ──réseau Docker──▶ agent :8000 (app.main)
                                                            ├─ /work/<job_id>/  (volume agent-work)
                                                            └─ api.anthropic.com (via le CLI du SDK)
```

Aucun Kanban n'existe encore : le dépôt est l'amorce sur laquelle les fonctionnalités vont se construire.

## Modules

| Module | Responsabilité | Interface publique |
|--------|----------------|--------------------|
| `app/main.py` | Tout le service : configuration lue dans l'environnement à l'import, authentification, création des tâches, options de l'agent, traduction des messages du SDK en événements SSE, routes HTTP, lecture des fichiers produits. | Les routes HTTP ci-dessous (`read_job_file` déclare `response_model=None`, son retour étant une union de réponses Starlette) ; l'objet `app` (FastAPI) lancé par uvicorn. |
| `app/static/index.html` | Client web en une page (HTML + JS sans dépendance) : saisie du jeton et de la consigne, lecture du flux SSE par `fetch`, affichage des événements en cartes, aperçu des fichiers. | Servi par `GET /` ; consomme `POST /run/stream` et `GET /jobs/{id}/files/{path}`. |
| `app/__init__.py` | Paquet vide. | — |
| `tests/test_socle.py` | Tests de l'outillage de contrôle (ticket 00 du socle). | — |
| `tests/test_startup.py` | Tests de démarrage : `app.main` s'importe, `/health`, `/`, 401 sans jeton sur `/run` (ticket 02 du socle). | — |
| Outillage | `Makefile` (`check` = `lint` puis `test`), `pyproject.toml` (ruff, mypy strict, pytest, import-linter), `uv.lock`, `.gitleaks.toml`, `.github/workflows/ci.yml`. | `make lint`, `make test`, `make check`, `make format`. |
| Déploiement | `Dockerfile` (python 3.12-slim, utilisateur `app` non-root, healthcheck sur `/health`), `docker-compose.yml` (limites 2 Go / 1,5 CPU, volumes `agent-work` et `claude-state`), `Caddyfile` (reverse proxy, `read_timeout 15m`), `.env.example`. | `docker compose up -d --build`. |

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

## Flux

**`POST /run`** : `require_token` → validation `Task` (Pydantic : `prompt` 1 à 10 000 caractères, `max_budget_usd` > 0 facultatif, sinon 422) → `new_job` crée `WORK_ROOT/<job_id>` → `query(prompt, agent_options(...))` itéré jusqu'au `ResultMessage` → réponse JSON avec `list_files`.

**`POST /run/stream`** : mêmes étapes d'entrée, puis un producteur (`pump_agent`, tâche asyncio) dépose les messages du SDK dans une `asyncio.Queue`, suivis d'une sentinelle `DONE` ; un consommateur (`event_stream`) les traduit par `to_events` et les émet en SSE. Ordre des événements : `job` → `init` → (`text` | `tool_use` | `tool_result`)* → `result` → `files` → `done`. Une erreur du SDK donne `error` si aucun `result` n'est encore parti. Un commentaire `: ping` part après 15 s de silence. À la fermeture du générateur (fin ou déconnexion), le producteur est annulé.

**`GET /jobs/{id}/files/{path}`** : `require_token` → regex du `job_id` → résolution du chemin → refus hors dossier ou non-fichier → refus au-delà de la taille → texte (`errors="replace"`).

**Client web** : jeton gardé dans `localStorage` ; `fetch` + `ReadableStream` (EventSource ne permet pas l'en-tête `Authorization`) ; bouton Stop = `AbortController`, qui déclenche l'annulation côté serveur.

## Données

- Aucune base de données. Seul état persistant : les dossiers `/work/<job_id>/` (volume `agent-work`) et l'état du CLI Claude dans `/home/app/.claude` (volume `claude-state`). Aucune métadonnée de tâche n'est conservée : ni consigne, ni résultat, ni coût, ni date.
- Configuration par variables d'environnement (`.env`) : `ANTHROPIC_API_KEY`, `AGENT_TOKEN` (obligatoire), `DOMAIN`, `WORK_ROOT` (`/work`), `MAX_TURNS` (20), `MAX_BUDGET_USD` (0,50), `MODEL` (vide = défaut du SDK).
- Formes : `Task {prompt: str, max_budget_usd: float | None}` ; événement SSE `event: <nom>\ndata: <JSON UTF-8>\n\n`.
- Pas de migration.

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

## Tests

- `tests/test_startup.py` (import de `app.main`, `/health`, `/`, 401 sur `/run`) et `tests/test_socle.py`, qui teste l'outillage (`make -n`, gitleaks sur dossiers temporaires, contenu de `pyproject.toml`, `Makefile`, CI).
- Presque aucun test de `app/main.py` (démarrage seulement) ni du client web.
- Seams disponibles pour les tests futurs : l'application FastAPI via `fastapi.testclient.TestClient` (`httpx` est en dépendance de dev) ; `query` du SDK, importé dans `app.main`, est le point à remplacer par un faux pour ne pas appeler l'API Anthropic. Contrainte : `app.main` lit `AGENT_TOKEN` à l'import, donc les tests doivent le définir avant l'import.
- Commande : `make check` (ruff format, ruff check, mypy, lint-imports, gitleaks, puis pytest), identique en local et en CI (GitHub Actions, à chaque push et pull request).

## Décisions

- FastAPI + Claude Agent SDK dans un seul module, pour un projet personnel démarré par un tutoriel de déploiement (voir `README.md`).
- Caddy en frontal pour le TLS automatique ; l'agent n'est joignable que par le réseau Docker.
- SSE via `fetch` plutôt qu'`EventSource`, pour pouvoir envoyer l'en-tête `Authorization`.
- File asyncio entre producteur et consommateur, pour émettre des pings sans interrompre l'agent.
- Outillage de l'usine (ticket 00 du socle) : `uv` pour le développement, `make check` à 5 portes, mypy strict, import-linter, gitleaks.
- Configuration de l'outillage : `pythonpath = ["."]` dans pytest ; exception gitleaks `.env` ancrée (`(^|/)\.env$`).
- Aucun ADR à ce jour.

## Limites

- **Zones sans tests** : tout `app/main.py` (authentification, plafond de budget, création de tâche, traduction `to_events`, troncature, flux SSE, ping, annulation, garde de traversée de chemin, codes 400/404/413) et tout `app/static/index.html`.
- **Cœur et adaptateurs mêlés** : `app/main.py` mélange logique, entrées-sorties (fichiers, SDK, HTTP) et configuration globale lue à l'import ; la règle F-006 (cœur pur) n'est pas encore appliquée et aucun contrat import-linter ne la vérifie.
- **Configuration à l'import** : constantes de module issues de l'environnement, difficiles à faire varier en test.
- **Deux sources de dépendances** : l'image Docker installe `requirements.txt`, non figé, alors que le développement utilise `pyproject.toml` + `uv.lock` ; l'image peut diverger de ce qui est testé.
- **Python** : l'image utilise 3.12, `pyproject.toml` cible 3.11 minimum.
- **Stockage** : `/work` grossit sans purge ; aucune trace des tâches passées (pas d'historique, pas de coût cumulé).
- **`POST /run`** : pas d'annulation si le client se déconnecte ; seule limite de durée, le `read_timeout` de 15 min de Caddy.
- **Sécurité** : voir les risques acceptés de la section Sécurité ; ils deviennent bloquants dès que le service s'ouvre à d'autres utilisateurs.
- Le nom du projet (`kanban-agent`) annonce un Kanban qui n'existe pas encore.

## Journal

- 2026-11-17 : socle intégré (outillage `make check`, documentation de l'existant, correction du démarrage). Voir `docs/CHANGELOG.md`.
