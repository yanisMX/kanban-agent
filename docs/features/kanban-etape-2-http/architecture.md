# Architecture : Kanban agentique, étape 2 (MCP en HTTP et authentification)

Status: approved
Spec : [spec.md](spec.md) ; décisions : [decisions.md](decisions.md) (Q1 à Q10) ; architecture du projet : [../../architecture.md](../../architecture.md) ; langue du domaine : [GLOSSARY.md](../../../GLOSSARY.md)

## Plan

Un seul processus uvicorn sert l'API existante et le tableau en MCP HTTP. Trois modules nouveaux, un module modifié, aucun changement du cœur :

```
Claude Code (Mac) ──HTTPS──▶ caddy :443 ──Host inchangé──▶ agent :8000
agents étape 3 ──http://127.0.0.1:8000/mcp──────────────▶ agent :8000
                                                          │
            app/server.py   create_app(env)  racine de composition (Starlette), lifespan
              ├─ Route("/mcp") ─▶ app/kanban/http_app.py   create_kanban_app(env)
              │                     ├─ app/kanban/guard.py  BearerGuard : 401 ou acteur déposé dans le scope
              │                     └─ MCPServer.streamable_http_app(stateless, json, Hosts autorisés)
              │                          └─ app/kanban/mcp_server.py  build_server(board, actor_of) : 6 outils
              │                                └─ board.py (cœur, inchangé) ─▶ sqlite_store.py ─▶ /data/kanban.db
              └─ Mount("/")    ─▶ app.main:app (FastAPI, inchangée)
```

Le mode stdio garde son chemin : `python -m app.kanban` → `mcp_server.main()` → `create_server(env)` → `build_server(board, <acteur fixe>)`.

Seule `app/server.py` connaît les deux mondes : `app.main` n'importe toujours pas `app.kanban`, ni l'inverse. Le cœur (`model`, `errors`, `board`) ne change pas.

### Fichiers touchés (liste fermée)

Le garde-fou refuse tout fichier source absent de cette liste ; un écart est noté dans « Changements d'architecture ».

| Fichier | Nature | Ticket proposé |
|---------|--------|----------------|
| `app/kanban/guard.py` | nouveau (squelette) | 01 |
| `app/kanban/http_app.py` | nouveau (squelette) | 02 |
| `app/kanban/mcp_server.py` | modifié (fournisseur d'acteur, `build_server`) | 02 |
| `app/server.py` | nouveau (squelette) | 03 |
| `pyproject.toml` (`[project].dependencies` et `[tool.importlinter]`), `uv.lock` | modifiés | 04 (`Kind: tooling`, F-012) |
| `Dockerfile`, `docker-compose.yml`, `requirements.txt`, `.env.example` | modifiés | 05 |
| `README.md` | docs | 06 |
| `tests/test_kanban_guard.py`, `tests/test_kanban_http.py`, `tests/test_server.py`, `tests/test_server_e2e.py`, `tests/test_deploy.py` | nouveaux tests | 01, 02, 03, 03, 05 |
| `tests/test_kanban_contracts.py` | tests ajoutés (nouveaux contrats) | 04 |

Inchangés : `app/main.py`, `app/static/index.html`, `app/kanban/board.py`, `model.py`, `errors.py`, `sqlite_store.py`, `__main__.py`, `Caddyfile`, `Makefile`, `.github/workflows/ci.yml`, `.gitleaks.toml` (voir question ouverte 5), tous les tests existants.

### Tickets proposés (écrits ensuite par la session principale avec to-tickets)

| # | Ticket | Kind | Stories | Security boundary |
|---|--------|------|---------|-------------------|
| 01 | Gardien : `load_tokens` (refus de démarrer), `BearerGuard` (401, acteur dans le scope), `actor_of` | feature | 2, 3, 4, 5, 11, 15, 16, 17, 18, 19, 31 | **yes** |
| 02 | Tableau en MCP HTTP : `build_server(board, actor_of)` partagé par stdio et HTTP ; `create_kanban_app(env)` (gardien devant MCP, sans état, Hosts autorisés, nettoyage au nom de `user`) | feature | 5, 6, 7, 8, 9, 12, 13, 14, 21, 23, 24 | **yes** |
| 03 | Racine de composition `app/server.py` (`create_app`), API inchangée sous la même application ; test de bout en bout avec le vrai uvicorn et le client MCP officiel | feature | 1, 10, 11, 20, 22, 28, 32 | **yes** |
| 04 | Contrats import-linter (gardien sans MCP, racine au sommet) ; `starlette` en dépendance explicite ; `uv.lock` | tooling | 24, 31, 33 | no |
| 05 | Déploiement : volume `kanban-data:/data`, `KANBAN_DB`, `/data` à `app`, `CMD` de la racine, `mcp`/`pydantic` dans `requirements.txt`, `sqlite3` dans l'image, jetons dans `.env.example` | feature | 15, 25, 26, 27, 28 | **yes** |
| 06 | README (modèle d'authentification, déploiement, sauvegarde, `claude mcp add`, rotation, bloc `.mcp.json` sans secret) | docs | 17 (critère), 20, 27, 29, 30, 34 | no |

Chemin critique : 01 → 02 → 03 → 04 → 05 → 06. Le ticket 04 vient après 01 à 03 : import-linter refuse un contrat qui cite un module inexistant. La CI ne change pas : `make check` couvre les nouveaux tests (story 33).

### Correspondance des stories

| Stories | Module |
|---------|--------|
| 1 | `app/server.py` (route `/mcp`) + ticket 05 (image) ; vérifié en production (critère 20) |
| 2, 3, 4, 11 | `guard.BearerGuard` (401 avant MCP, sans exception d'adresse) |
| 5, 7, 9 | `guard.BearerGuard` + `guard.actor_of` ; `http_app` (fournisseur d'acteur relu par requête, `stateless_http=True`) |
| 6 | `http_app` → `mcp_server.build_server` → `Board.add_comment` (auteur = acteur reçu) |
| 8, 24 | `mcp_server.build_server` (outils écrits une fois) ; règles dans `board` (inchangé) |
| 10 | `guard` + `http_app` (Host `127.0.0.1:8000` autorisé) ; principe seulement, rien de l'étape 3 |
| 12, 13, 14 | `http_app` (`TransportSecuritySettings` du SDK) |
| 15, 16, 17, 18, 19 | `guard.load_tokens` ; `.env.example` (ticket 05) |
| 20 | `load_tokens` lu une fois par `create_app` (un redémarrage relit `.env`) ; README |
| 21 | `http_app` (lifespan : `recover_interrupted_runs("user")`) |
| 22, 28 | `app/server.py` (`Mount("/", app.main.app)`, un seul processus) |
| 23 | `mcp_server.create_server` / `main` (interface inchangée) |
| 25, 26 | `docker-compose.yml`, `Dockerfile` |
| 27, 29, 30, 34 | `README.md` |
| 31 | seam 1 (gardien seul) |
| 32 | seam 4 (bout en bout) |
| 33 | `make check` existant |

## Vérifications sur le SDK installé

Versions de `.venv` : `mcp` 2.3.0, `starlette` 1.10.0, `fastapi` 0.163.2, `uvicorn` 0.54.0, `httpx` 0.28.1 ; le client MCP utilise `httpx2` 2.16.2 (dépendance de `mcp`). Chemins relatifs à `.venv/lib/python3.12/site-packages/`. Chaque point a été confirmé par une sonde jetable (hors dépôt) : uvicorn réel + client officiel, et `TestClient` avec lifespan.

### 1. Du scope ASGI au contexte de l'outil

1. Le gardien appelle l'application MCP avec un scope enrichi (`{**scope, <clé de l'acteur>: acteur}`).
2. Le routeur Starlette interne conserve ce dict (`scope.update(child_scope)`) jusqu'à `StreamableHTTPSessionManager.handle_request` → `RequestBodyLimitMiddleware` (`mcp/server/streamable_http_manager.py:113`) → `_handle_request`.
3. Chemin « poignée de main » (en-tête `MCP-Protocol-Version` absent ou version de poignée de main) : `_handle_stateless_request` (`streamable_http_manager.py:206`) → `StreamableHTTPServerTransport.handle_request` construit `Request(scope, receive)` (`mcp/server/streamable_http.py:502`) et l'attache à chaque message par `ServerMessageMetadata(request_context=request)` (`streamable_http.py:249-250`).
   Chemin « moderne » (autre version annoncée) : `handle_modern_request` construit aussi `Request(scope, receive)` (`mcp/server/_streamable_http_modern.py:391`) et `ServerMessageMetadata(request_context=request)` (`:297`, `:461`).
4. `ServerRunner._make_context` lit `md.request_context` et le range dans `ServerRequestContext.request` (`mcp/server/runner.py:316`, `:336` ; classe dans `mcp/server/context.py:31-49`).
5. `MCPServer._handle_call_tool` construit `Context(request_context=ctx, ...)` (`mcp/server/mcpserver/server.py:440`).
6. Un outil qui déclare un paramètre annoté `Context` le reçoit par injection (`mcp/server/mcpserver/utilities/context_injection.py`, `find_context_parameter`, qui résout les annotations en chaîne : compatible avec `from __future__ import annotations` si `Context` est importé au niveau du module). Ce paramètre **n'apparaît pas** dans le schéma d'entrée publié (sonde : schéma limité aux arguments métier).
7. Lecture : `ctx.request_context.request.scope[<clé>]`. Hors requête HTTP (stdio, `server.call_tool` en mémoire des tests), `ctx.request_context` lève `ValueError` (`mcp/server/mcpserver/context.py:102-106`) : le fournisseur stdio ne lit pas le contexte, le fournisseur HTTP traduit cette absence en refus (échec fermé).

Les outils synchrones s'exécutent dans un fil de travail (`anyio.to_thread.run_sync`, `mcp/server/mcpserver/utilities/func_metadata.py:164`) : une `contextvar` posée par le gardien n'est pas un chemin garanti, d'où le passage par le scope (décision Q4). La connexion SQLite est déjà ouverte avec `check_same_thread=False` et protégée par un `RLock` (`app/kanban/sqlite_store.py:258`, `:288`).

### 2. `stateless_http=True`

- `_handle_stateless_request` (`streamable_http_manager.py:206-260`) crée un transport neuf par requête HTTP (`mcp_session_id=None`, aucun `event_store`), sert la connexion puis la termine (`terminate()` dans un `finally`). Aucun en-tête `Mcp-Session-Id`, aucune session gardée côté serveur : une identité ne peut pas déborder d'une requête sur l'autre (story 9).
- `initialize` n'est pas obligatoire : un `POST tools/call` isolé réussit (sonde). Le client officiel envoie quand même `initialize`, chaque POST étant authentifié seul.
- `can_send_request=False` : le serveur ne peut pas envoyer de requête au client (élicitation, échantillonnage). Aucun outil n'en a besoin.
- En mode avec état, le SDK lierait une session à `scope["user"]` (`streamable_http_manager.py:264-275`) ; le gardien ne pose pas `scope["user"]` : le mode sans état est donc **obligatoire**, pas une option.
- Choix complémentaire : `json_response=True` (réponse JSON simple plutôt qu'un flux SSE par POST). Rien à diffuser au fil de l'eau, moins de connexions longues à travers Caddy, réponses lisibles directement dans les tests. Le client officiel l'accepte (sonde).

### 3. Lifespan de l'application MCP montée

- `streamable_http_app(...)` renvoie une application Starlette dont le lifespan est `lambda app: session_manager.run()` (`mcp/server/lowlevel/server.py:847-852`). Starlette **ne lance pas** le lifespan d'une application montée ou routée : c'est l'application parente qui doit le faire.
- `session_manager` (propriété, `mcp/server/mcpserver/server.py:313-323`) n'existe qu'après l'appel à `streamable_http_app()`. `StreamableHTTPSessionManager.run()` (`streamable_http_manager.py:130-174`) entre le lifespan du serveur bas niveau et ouvre le groupe de tâches ; il **ne peut être lancé qu'une fois par instance** (`RuntimeError` au second appel, vérifié par sonde). Conséquence : chaque test construit une application neuve ; une application ne redémarre pas.
- Sans lifespan, une requête MCP authentifiée lève `RuntimeError: Task group is not initialized. Make sure to use run().` (sonde avec `TestClient` sans `with`). Le test de bout en bout et les tests en `with TestClient(...)` le détectent.
- Montage : dans la racine, `Route("/mcp", endpoint=<application ASGI>)`. Deux pièges vérifiés : (a) une **fonction** passée en `endpoint` est enveloppée en point de terminaison requête/réponse (`starlette/routing.py:227-229`) et la requête n'arrive jamais au bon endroit : le gardien et l'application Kanban sont donc des **instances** ASGI (classe ou application Starlette), pas des fonctions ; (b) `Mount("/mcp", ...)` retirerait `/mcp` du chemin vu par la route interne `/mcp` du SDK ; `Route` le conserve. `/mcp/` (barre finale) tombe sur l'API et répond 404 : aucune autre porte vers MCP.
- `app.main:app` n'a ni lifespan ni `on_event` (vérifié) : la monter sous `Mount("/")` sans propager son lifespan ne lui retire rien.

### 4. Hosts autorisés (DNS rebinding) et Caddy

- Réglage : `TransportSecuritySettings(enable_dns_rebinding_protection=True, allowed_hosts=[...], allowed_origins=[...])` passé à `streamable_http_app(transport_security=...)` (`mcp/server/transport_security.py:20-39`). Si `transport_security` est `None`, le SDK n'active la protection que pour un `host` local et n'autorise alors que `127.0.0.1:*`, `localhost:*`, `[::1]:*` (`lowlevel/server.py:752-758`) : derrière Caddy, le Host public serait refusé. On passe donc toujours des réglages explicites.
- Contrôle (`transport_security.py:116-139`, appelé par `streamable_http.py:506` et `_streamable_http_modern.py:394`, donc sur les deux chemins) : Content-Type `application/json` exigé sur POST (sinon 400), puis Host comparé exactement ou par motif `hôte:*` (sinon **421**), puis Origin, absent accepté, sinon comparé (sinon **403**).
- Valeurs : `allowed_hosts = [<DOMAIN>, "127.0.0.1:8000"]`, `allowed_origins = ["https://<DOMAIN>", "http://127.0.0.1:8000"]`, où `<DOMAIN>` est la variable déjà présente dans `.env` et transmise au conteneur `agent` par `env_file` (en production : `2-29-182-174.sslip.io`). `DOMAIN` absente ou vide : seul `127.0.0.1:8000` est autorisé (question ouverte 1).
- Sonde : `2-29-182-174.sslip.io` et `127.0.0.1:8000` acceptés (200) ; `evil.example`, `localhost:8000`, `testserver` et `2-29-182-174.sslip.io:443` refusés (421) ; Origin `https://evil.example` refusée (403).
- Ordre : le gardien passe **avant** le contrôle du Host. Une requête sans jeton valide reçoit 401 quel que soit son Host ; une requête authentifiée avec un mauvais Host reçoit 421 (critère 7 : « refusée »).
- Derrière Caddy : `reverse_proxy` de Caddy 2 transmet par défaut l'en-tête Host d'origine à l'amont (il ajoute `X-Forwarded-*`, que rien ne lit). Le client qui vise `https://2-29-182-174.sslip.io/mcp` envoie `Host: 2-29-182-174.sslip.io` sans port (443 par défaut) : la valeur exacte attendue. Le `Caddyfile` ne change pas. Non vérifiable en local : le smoke test de production par le vrai Host public le prouve (critère 20).
- Le SDK journalise en `WARNING` la valeur du Host ou de l'Origin refusés (`transport_security.py:69`, `:91`) : texte choisi par le client dans les journaux (voir Menaces, M12).

### 5. `recover_interrupted_runs("user")`

`Board.recover_interrupted_runs(actor)` appelle `parse_actor(actor)` (`app/kanban/board.py:397-399`), qui accepte toute valeur du littéral `Actor = Literal["user", "triage", "worker", "reviewer"]` (`app/kanban/model.py:14`) : `"user"` est accepté. Déjà exercé par `tests/test_kanban_mcp.py` (`check.recover_interrupted_runs("user")`).

## Interfaces

### `app/kanban/guard.py` — le gardien (ticket 01)

Module ASGI pur : il n'importe ni `mcp`, ni `fastapi`, ni `app.kanban.mcp_server`, `http_app`, `sqlite_store` (contrat du ticket 04), pour servir aussi l'API REST de l'étape 5. Il importe `Actor` de `app.kanban.model` et les types de `starlette.types`.

```python
class TokenConfigError(Exception):
    """Configuration des jetons refusée ; le message nomme les variables, jamais une valeur."""


def load_tokens(env: Mapping[str, str]) -> dict[Actor, str]:
    """Lit et valide KANBAN_TOKEN_USER, _TRIAGE, _WORKER, _REVIEWER ; renvoie {acteur: jeton}."""


class BearerGuard:
    def __init__(self, app: ASGIApp, tokens: Mapping[Actor, str]) -> None: ...
    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None: ...


def actor_of(scope: Scope) -> Actor | None:
    """L'acteur déposé par le gardien dans ce scope, ou None."""
```

`load_tokens(env)` :
- Variables : `KANBAN_TOKEN_USER`, `KANBAN_TOKEN_TRIAGE`, `KANBAN_TOKEN_WORKER`, `KANBAN_TOKEN_REVIEWER`, une par acteur.
- Refus (`TokenConfigError`) si une variable manque ou est vide, si un jeton fait moins de 32 caractères, ou si deux variables ont la même valeur. Les jetons ne sont jamais retouchés (aucun `strip`) : la valeur comparée est celle de `.env`.
- Le message rassemble **toutes** les violations en une fois, chacune nommant la ou les variables, par exemple : `Configuration des jetons refusée : KANBAN_TOKEN_TRIAGE manque ou est vide ; KANBAN_TOKEN_WORKER fait moins de 32 caractères ; KANBAN_TOKEN_USER et KANBAN_TOKEN_REVIEWER ont la même valeur.` Le message ne contient aucune valeur de jeton, ni sa longueur réelle. Le refus est levé sans chaînage (`from None`), et `env` n'est jamais placé dans les arguments de l'exception.

`BearerGuard(app, tokens)` :
- Scope `http` : lit les en-têtes **bruts** du scope (octets). Exactement un en-tête `Authorization`, de forme `<schéma> <jeton>` où le schéma vaut `Bearer` sans tenir compte de la casse (RFC 7235) ; sinon 401.
- Le jeton reçu est comparé en octets (`hmac.compare_digest(reçu, attendu.encode())`) à **chacun des quatre** jetons, sans sortie anticipée. Comparer des octets est obligatoire : `compare_digest` sur deux `str` lève `TypeError` dès qu'une chaîne contient un caractère non ASCII, ce qu'un client peut envoyer.
- Refus : le gardien répond lui-même, sans appeler `app` ni lire le corps : statut 401, `content-type: application/json`, `www-authenticate: Bearer`, corps `{"detail": "Jeton manquant ou invalide."}`, identique pour toutes les causes (absent, mal formé, schéma autre, inconnu).
- Accepté : appelle `app` avec une copie du scope portant l'acteur sous une clé privée au module (nom d'extension ASGI, par exemple `"kanban.actor"`). Aucun en-tête ni argument du client ne peut fixer cette clé.
- Aucune exception selon `scope["client"]`, `X-Forwarded-For` ou toute adresse (stories 10, 11).
- Scope `lifespan` : transmis à `app` tel quel. Tout autre type (`websocket`) : refusé (fermeture), jamais transmis.
- Rien n'est journalisé par le gardien ; l'en-tête `Authorization` n'est jamais écrit nulle part.

`actor_of(scope)` : seule façon de relire l'acteur ; les modules clients ne connaissent pas la clé.

### `app/kanban/mcp_server.py` — outils écrits une fois (modifié au ticket 02)

```python
def build_server(board: Board, actor_of: Callable[[Context], str]) -> MCPServer: ...
def create_server(env: Mapping[str, str]) -> MCPServer: ...  # interface inchangée
def main() -> None: ...  # inchangée
```

- `build_server` enregistre les six outils de l'étape 1 sur un `MCPServer("kanban")` neuf. Chaque outil reçoit un paramètre supplémentaire annoté `Context` (exclu du schéma publié) et appelle `actor_of(ctx)` **à l'intérieur** de son `try` existant : une `KanbanError` du fournisseur devient `ToolError`, comme toute erreur métier. Noms, paramètres, annotations, descriptions et conversion d'erreurs restent ceux de l'étape 1 (critère 6). Seule retouche de texte : la description d'`add_comment` dit « signé de l'identité de l'appelant » au lieu de « de l'identité du serveur », vrai dans les deux modes.
- Le nom du paramètre de contexte ne contient ni `actor` ni `author` (`ctx`) : le test de l'étape 1 sur les schémas reste vrai.
- `create_server(env)` : comportement inchangé (`parse_actor(KANBAN_ACTOR)`, `open_board`, `recover_interrupted_runs(actor)`), puis `build_server(board, lambda _ctx: actor)`. Le fournisseur stdio ne lit pas le contexte : les tests de l'étape 1, qui appellent `server.call_tool` sans contexte de requête, passent sans changement (critère 14).
- `build_server` n'est pas un seam de test : il est exercé par `create_server` (stdio) et `create_kanban_app` (HTTP).

### `app/kanban/http_app.py` — le tableau en MCP HTTP (ticket 02)

```python
def create_kanban_app(env: Mapping[str, str]) -> Starlette:
    """Application ASGI du tableau : /mcp gardé, sans état ; lifespan = nettoyage + MCP."""
```

Dans l'ordre, à la construction :
1. `load_tokens(env)` : `TokenConfigError` avant toute ouverture de fichier.
2. Hosts et origines autorisés, depuis `DOMAIN` (voir « Vérifications », point 4).
3. `open_board(env.get("KANBAN_DB") or <défaut de l'étape 1>)`.
4. `build_server(board, <fournisseur HTTP>)`. Le fournisseur HTTP lit `ctx.request_context.request.scope` puis `guard.actor_of(scope)` ; contexte absent (`ValueError`), requête sans scope ou acteur absent : `UnknownActor` (échec fermé, jamais d'acteur par défaut).
5. `server.streamable_http_app(streamable_http_path="/mcp", stateless_http=True, json_response=True, transport_security=<réglages>)`.
6. Renvoie `Starlette(routes=[Route("/mcp", endpoint=BearerGuard(<app MCP>, tokens))], lifespan=...)`.

Lifespan : `board.recover_interrupted_runs("user")`, puis `async with server.session_manager.run(): yield`, puis `board.close()` à l'arrêt. L'application répond uniquement au chemin `/mcp` (route conservée telle quelle : à monter par `Route`, pas `Mount`). Une instance ne démarre qu'une fois.

Limites reprises du SDK, sans réglage : corps de requête de 4 Mio au plus (`DEFAULT_MAX_REQUEST_BODY_SIZE`, 413), contrôlé **après** le gardien.

### `app/server.py` — racine de composition (ticket 03)

```python
def create_app(env: Mapping[str, str] | None = None) -> Starlette:
    """L'API existante et le tableau dans une seule application ; env None = os.environ."""
```

- `kanban = create_kanban_app(env)` d'abord (refus de démarrer avant tout le reste), puis import **local** de `app.main` (`from app.main import app as api`) : importer `app.server` n'a aucun effet de bord et ne lit aucune variable, ce qui permet aux tests de l'importer librement. `app.main` lit toujours `AGENT_TOKEN` et ses réglages dans `os.environ` à son premier import : `env` ne gouverne que le tableau (limite connue, inchangée).
- Renvoie `Starlette(routes=[Route("/mcp", endpoint=kanban), Mount("/", app=api)], lifespan=<lance le lifespan de kanban>)`, le lifespan parent entrant `kanban.router.lifespan_context(kanban)`.
- Lancement : `uvicorn app.server:create_app --factory --host 0.0.0.0 --port 8000`. Une fabrique plutôt qu'un objet `app` de module : un objet construit à l'import ferait échouer tout `import app.server` sans jetons (tests compris). Une `TokenConfigError` dans la fabrique arrête uvicorn avec un code non nul et le message sur la sortie d'erreur. Écart de forme avec Q7 (« `app.server:app` »), même intention.

### Déploiement (ticket 05)

- `docker-compose.yml`, service `agent` : volume `kanban-data:/data` ajouté à côté de `agent-work` et `claude-state` ; `environment: KANBAN_DB: /data/kanban.db` (prioritaire sur `env_file`) ; volume nommé `kanban-data` déclaré. Toujours aucun `ports:`.
- `Dockerfile` : `/data` ajouté au `mkdir -p` et au `chown -R app:app` existants ; paquet `sqlite3` ajouté à `apt-get install` (commande de sauvegarde, question ouverte 2) ; `CMD ["uvicorn", "app.server:create_app", "--factory", "--host", "0.0.0.0", "--port", "8000"]`. Healthcheck inchangé (`/health` passe par `Mount("/")`).
- `requirements.txt` : ajoute `mcp>=2.3,<3` et `pydantic>=2`. Aujourd'hui l'image n'installe `mcp` que par transitivité de `claude-agent-sdk`, sans borne : l'image pourrait embarquer un SDK sans `MCPServer` (question ouverte 3).
- `.env.example` : les quatre `KANBAN_TOKEN_*` **vides** (un serveur copié sans les remplir refuse de démarrer), avec la commande de génération `openssl rand -hex 32` en commentaire.

### Documentation (ticket 06)

- `README.md` : modèle d'authentification (un jeton par acteur, aucune exception pour localhost, protection du Host), génération et rotation des jetons (`.env` puis `docker compose up -d`), sauvegarde `docker compose exec agent sqlite3 /data/kanban.db ".backup /data/kanban-<date>.db"` puis `docker compose cp`, branchement `claude mcp add --transport http --scope user kanban https://2-29-182-174.sslip.io/mcp --header "Authorization: Bearer <jeton user>"`, variante `.mcp.json` en bloc JSON à copier. Aucun jeton réel, seulement des marqueurs.
- Bloc `.mcp.json` dans le README (pas de fichier : un ticket docs ne change que des documents, et un `.mcp.json` serait chargé d'office par Claude Code dans ce dépôt) : serveur `kanban`, type `http`, URL publique, en-tête `"Authorization": "Bearer ${KANBAN_TOKEN_USER}"`.

## Seams

Tous les tests passent par des interfaces publiques ; aucun test ne lit la clé du scope ni un attribut privé.

1. **Le gardien seul** (ticket 01) : `BearerGuard(<application factice>, tokens)` derrière `httpx.ASGITransport` ou `starlette.testclient.TestClient`. L'application factice est une **classe** ASGI du test qui renvoie `actor_of(scope)` en JSON. Couvre : 401 sans en-tête, avec un jeton inconnu, avec `Basic …`, avec `Bearer` sans jeton, avec deux en-têtes `Authorization`, avec un jeton non ASCII (401, pas 500) ; 401 avec `client=("127.0.0.1", …)` (`TestClient(..., client=...)` ou `ASGITransport(client=...)`) ; l'application factice n'est jamais appelée sur un refus ; l'acteur correct pour chacun des quatre jetons ; deux requêtes successives avec deux jetons donnent deux acteurs. Et `load_tokens(env)` directement : chaque cas de refus (manquant, vide, 31 caractères, doublon, plusieurs violations ensemble), message qui nomme les variables et ne contient aucune des valeurs fournies ; 32 caractères accepté.
2. **Le tableau HTTP** (ticket 02) : `with TestClient(create_kanban_app(env)) as client:` (le `with` lance le lifespan), base dans `tmp_path`. Requêtes JSON-RPC brutes `POST /mcp` avec `Content-Type: application/json`, `Accept: application/json, text/event-stream` et un **Host autorisé** (le Host par défaut `testserver` est refusé en 421 : piège à connaître). Couvre : `tools/list` donne les six outils avec les mêmes noms et descriptions que `create_server(env)` en stdio ; `add_comment` signé par l'acteur du jeton, puis deux jetons successifs → deux auteurs ; un déplacement interdit renvoie une erreur d'outil au même message qu'en stdio ; Host public et `127.0.0.1:8000` acceptés, autre Host refusé ; une exécution `running` laissée dans le fichier est `failed` et sa carte en Échec `interrupted` après démarrage ; `TokenConfigError` à la construction. Le stdio reste couvert par les tests existants de `create_server`.
3. **L'application composée** (ticket 03) : `with TestClient(create_app(env)) as client:` après `monkeypatch.setenv("AGENT_TOKEN", ...)` (contrainte de `app.main`). C'est l'**entrée exposée** des refus (F-014) : 401 sans jeton, jeton inconnu, depuis `127.0.0.1` ; Host refusé ; refus de démarrer (manquant, court, doublon, message sans valeur) ; rotation (deux `create_app` successifs avec des `env` différents : l'ancien jeton reçoit 401, le nouveau est accepté) ; nettoyage au démarrage ; `/`, `/health` 200 et `/run`, `/run/stream`, `/jobs/…` 401 sans `AGENT_TOKEN`, comme avant ; `/mcp/` ne mène pas à MCP.
4. **Bout en bout** (ticket 03) : `uvicorn.Server(uvicorn.Config(create_app(env), host="127.0.0.1", port=<port libre>))` dans un fil, attente de `server.started`, arrêt par `should_exit` dans un `finally`, base temporaire, jetons de test de 32 caractères ou plus. Client officiel : `streamable_http_client(url, http_client=httpx2.AsyncClient(headers={"Authorization": "Bearer <worker>", "Host": <DOMAIN du test>}))` puis `ClientSession` (`mcp.client.session`) ; `initialize`, `call_tool("add_comment", ...)`, et le test vérifie `author == "worker"`. Le Host est forcé à la valeur publique, comme Caddy le transmet. Note : la spec écrit `streamablehttp_client` ; dans `mcp` 2.3 la fonction s'appelle `streamable_http_client` (`mcp/client/streamable_http.py:713`) et ne prend plus d'en-têtes directement, seulement un `http_client` configuré.
5. **Fichiers de déploiement** (ticket 05) : lecture de `Dockerfile` et `docker-compose.yml` par les tests, comme `tests/test_socle.py` le fait pour l'outillage (critère 16). Les critères 15 et 20 sont vérifiés en production par l'intégrateur et l'acceptation.
6. **Contrats** (ticket 04) : même technique que `tests/test_kanban_contracts.py` (copie temporaire, import interdit ajouté, `make lint` rouge).

Les tests rouges qui attendent un refus utilisent `try/except` puis `raise AssertionError(...)`, jamais `pytest.raises` (F-015). Les tests asynchrones utilisent `asyncio.run` dans un test synchrone (pas de greffon pytest).

```factory-skeleton
app/kanban/guard.py
app/kanban/http_app.py
app/server.py
```

## Données

- Configuration ajoutée : `KANBAN_TOKEN_USER`, `KANBAN_TOKEN_TRIAGE`, `KANBAN_TOKEN_WORKER`, `KANBAN_TOKEN_REVIEWER` (chacune ≥ 32 caractères, distinctes). Réutilisées : `DOMAIN` (Host public autorisé), `KANBAN_DB` (`/data/kanban.db` en production). `KANBAN_ACTOR` ne sert qu'au stdio et n'est pas lue en HTTP.
- Scope ASGI : une clé d'extension privée au gardien porte l'acteur (`Actor`) ; lue seulement par `actor_of`.
- Réponse de refus du gardien : `401`, `{"detail": "Jeton manquant ou invalide."}`, `www-authenticate: Bearer`.
- Réponses MCP : JSON-RPC en `application/json` (pas de SSE), sans `Mcp-Session-Id`.
- Base : schéma inchangé (`user_version = 1`), fichier dans le volume `kanban-data`, propriété de `app` (UID 1000). Sauvegarde à la main par `.backup`, cohérente en WAL.

## Menaces

**Actifs.** Les quatre jetons d'acteur ; l'identité des auteurs de commentaires et des actions (elle décidera à l'étape 3 de ce que font des agents payants) ; l'intégrité et l'existence du tableau (`/data/kanban.db`) ; la disponibilité du service unique (API et tableau partagent le processus).

**Points d'entrée.**
- E1 : `POST/GET/DELETE /mcp` depuis Internet, via Caddy (anonyme jusqu'au gardien).
- E2 : `http://127.0.0.1:8000/mcp` depuis l'intérieur du conteneur : agents de l'étape 3, mais aussi tout processus du conteneur, dont l'agent `Bash` de `POST /run`.
- E3 : arguments des outils, produits par un LLM (inchangé depuis l'étape 1).
- E4 : configuration (`.env`, `docker-compose.yml`), écrite par l'utilisateur sur le serveur.
- E5 : le fichier de base dans le volume, lisible par tout processus `app` du conteneur.

**Frontières de confiance.** Internet → Caddy (TLS) → gardien (jeton) → SDK MCP (Host, taille) → outils → cœur ; conteneur → `127.0.0.1` (aucune confiance accordée à l'adresse) ; `.env` → processus (fiable : l'utilisateur).

| # | Menace | Entrée | Protection | Test (seam) |
|---|--------|--------|-----------|-------------|
| M1 | Usurpation par acteur déclaré (argument, en-tête maison, champ du corps) | E1, E2, E3 | L'acteur vient du seul jeton, déposé par le gardien dans le scope, relu par `actor_of` ; aucun outil n'a de paramètre d'auteur (F-007) | Seams 1, 2, 4 : auteur = acteur du jeton ; schémas sans `actor`/`author` (test existant) |
| M2 | Jeton deviné | E1 | Jetons ≥ 32 caractères (aléatoires `openssl rand -hex 32` documentés) ; refus de démarrer sinon | Seams 1 et 3 (`load_tokens`, `create_app`) |
| M3 | Jeton deviné par mesure du temps | E1 | `hmac.compare_digest` en octets contre les quatre jetons, sans sortie anticipée ; même réponse pour toutes les causes | Revue (pas de test de temps fiable) ; seam 1 : corps et statut identiques pour chaque cause |
| M4 | Exception non gérée au gardien (jeton non ASCII → `TypeError` de `compare_digest` sur `str`) qui donnerait un 500 et une trace | E1 | Comparaison en octets | Seam 1 : jeton non ASCII → 401 |
| M5 | Requête anonyme qui atteint le code du protocole (analyse JSON, lecture du corps, Host) | E1 | Le gardien répond 401 avant d'appeler MCP et sans lire le corps | Seam 1 : application factice jamais appelée sur un refus ; seam 3 : 401 par l'entrée exposée |
| M6 | Député confus par localhost ou SSRF (appel de `127.0.0.1:8000/mcp` sans jeton) | E2 | Aucune exception d'adresse ; `X-Forwarded-For` et `scope["client"]` ignorés | Seam 1 (`client=("127.0.0.1", …)`), seam 3, seam 4 (connexion réelle depuis `127.0.0.1`) |
| M7 | Identité qui déborde d'une requête sur l'autre (session gardée, acteur figé dans une fermeture) | E1 | `stateless_http=True` (transport neuf par requête) ; fournisseur d'acteur relu à chaque appel ; plus aucune capture d'acteur en HTTP | Seams 2 et 3 : deux jetons successifs → deux auteurs |
| M8 | DNS rebinding : un site malveillant vise le serveur sous un autre nom | E1 | `TransportSecuritySettings` : Host exact parmi `DOMAIN` et `127.0.0.1:8000` (421), Origin contrôlée (403) | Seams 2 et 3 : Hosts acceptés et refusés |
| M9 | Fuite d'un jeton par le dépôt | E4 | `.env` ignoré ; `.env.example` et README sans valeur ; gitleaks dans `make check` (F-008) | `make lint` (gitleaks) |
| M10 | Fuite d'un jeton par un message de démarrage ou un journal | E4 | `TokenConfigError` nomme les variables, jamais les valeurs ni les longueurs, sans chaînage ; le gardien ne journalise rien ; uvicorn ne journalise pas les en-têtes | Seams 1 et 3 : le message ne contient aucune des valeurs de l'`env` du test |
| M11 | Serveur qui démarre avec un acteur sans protection (jeton vide, doublon : un jeton = deux identités) | E4 | Refus de démarrer, échec fermé ; `.env.example` aux jetons vides | Seams 1 et 3 |
| M12 | Injection dans les journaux par un Host ou une Origin choisis par le client (avertissement du SDK) | E1 | Seulement pour des requêtes déjà authentifiées (le gardien passe avant) ; risque accepté | Revue |
| M13 | Saturation par un corps énorme | E1 | Anonyme : corps jamais lu. Authentifié : limite de 4 Mio du SDK (413) ; longueurs maximales du cœur | Revue (comportement du SDK) |
| M14 | Perte de la base au déploiement | E4 | Volume nommé `kanban-data` hors de l'image ; `KANBAN_DB=/data/kanban.db` | Seam 5 ; critère 15 en production |
| M15 | Base détruite ou altérée par un agent qui contourne le tableau | E5 | Base hors de `/work` (où les agents travaillent) ; voir le risque accepté ci-dessous : ce n'est pas un cloisonnement | Seam 5 (chemins distincts) |
| M16 | Lifespan MCP oublié : 500 sur chaque appel, ou nettoyage jamais fait | — | Lifespan du tableau lancé par la racine ; test de bout en bout sur le vrai uvicorn | Seam 4 ; seam 3 (nettoyage) |
| M17 | Contournement du gardien par une autre route vers MCP (`/mcp/`, montage) | E1 | Une seule `Route("/mcp")`, enveloppée par le gardien dans `create_kanban_app` ; contrat import-linter : seule la racine assemble | Seam 3 : `/mcp/` ne répond pas en MCP ; ticket 04 |

**Risques acceptés à cette étape** (mono-utilisateur, cohérents avec ceux de l'API) :
- L'agent `Bash` de `POST /run` tourne sous le même utilisateur `app`, dans le même processus : il peut lire les quatre `KANBAN_TOKEN_*` dans son environnement et lire ou écrire `/data/kanban.db` directement. Le volume séparé (story 26) écarte la base du dossier de travail, sans l'interdire à un agent détourné. Même nature que le risque déjà accepté sur `ANTHROPIC_API_KEY` et `AGENT_TOKEN` (architecture du projet, « Sécurité »). À traiter avant l'étape 3 (question ouverte 4).
- Le jeton `user` est rangé en clair dans `~/.claude.json` sur le Mac (Q8) ; la rotation passe par `.env` et un redémarrage.
- `www-authenticate: Bearer` peut pousser un client MCP à tenter une découverte OAuth en cas de 401 ; elle échoue (404 sur `/.well-known/...`), sans effet.
- Une Origin de navigateur autre que les deux autorisées (par exemple MCP Inspector sur `http://localhost:6274`) est refusée en 403 ; Claude Code n'envoie pas d'Origin.
- Pas de limite de débit sur `/mcp` : un attaquant peut essayer des jetons sans frein ; la longueur des jetons rend l'essai vain.
- Un `restart: unless-stopped` sur une configuration refusée fait redémarrer le conteneur en boucle ; l'erreur est lisible par `docker compose logs agent`.
- `list_cards` non paginé, texte des cartes non filtré : inchangé depuis l'étape 1.

Tickets qui franchissent une frontière (`Security boundary: yes`) : 01, 02, 03, 05.

## Invariants vérifiés par l'outillage (ticket 04, `Kind: tooling`)

Ajouts à `[tool.importlinter]` de `pyproject.toml` :
1. `app.kanban.guard` n'importe ni `mcp`, ni `fastapi`, ni `app.kanban.mcp_server`, `app.kanban.http_app`, `app.kanban.sqlite_store`, ni `app.main`.
2. `app.server` est au sommet : ni `app.main`, ni `app.kanban` n'importent `app.server`.
3. Les contrats existants restent : cœur pur, `app.main` ↛ `app.kanban`, `app.kanban` ↛ `app.main`, `sqlite_store` ↛ `mcp`.

Le même ticket ajoute `starlette` aux dépendances de `[project]` (le gardien et la racine l'importent ; aujourd'hui présent par transitivité de `fastapi` et `mcp`) et régénère `uv.lock`. `httpx2`, utilisé par le test de bout en bout, vient de `mcp` (question ouverte 6).

## Changements d'architecture

## Questions ouvertes

Toutes tranchées par l'élève le 2026-11-18, chaque fois selon la recommandation :

1. **Host public** : lu dans `DOMAIN` ; absente ou vide, seul `127.0.0.1:8000` est autorisé, sans refus de démarrer.
2. **Sauvegarde** : paquet `sqlite3` ajouté à l'`apt-get install` du `Dockerfile` (ticket 05).
3. **Dépendances de l'image** : `mcp>=2.3,<3` et `pydantic>=2` dans `requirements.txt` (ticket 05) ; passage de l'image à `uv.lock` dans une fonctionnalité séparée.
4. **Jetons visibles par l'agent de l'API** : risque accepté et documenté (Menaces, README) ; ticket de durcissement avant l'étape 3 pour retirer `KANBAN_TOKEN_*` et `AGENT_TOKEN` de l'environnement de l'agent.
5. **gitleaks sur les exemples** : aucun réglage a priori ; exception ancrée par un ticket `Kind: tooling` seulement s'il les signale.
6. **`httpx2`** : pas ajouté au groupe `dev`.
7. **Schéma `Bearer`** : insensible à la casse (RFC 7235), jeton comparé exactement.
