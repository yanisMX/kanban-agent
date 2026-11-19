# Architecture : durcissement 3 (avant l'étape 3)

Status: approved
Spec : [spec.md](spec.md)

## Plan
Pas de nouveau module, pas de nouveau fichier source. Quatre tickets indépendants, chacun dans un seul fichier source. L'architecture de l'étape 2 (`docs/features/kanban-etape-2-http/architecture.md`) reste la référence pour la composition (`app.server` → `create_kanban_app` → `BearerGuard` → application MCP du SDK) et les contrats d'import.

| Ticket proposé | Critères | Stories | Fichier source modifié | Security boundary |
|----------------|----------|---------|------------------------|-------------------|
| 01 : jetons du tableau distincts de celui de l'API, gardien qui refuse un jeton vide | 1, 8 | 1, 7 | `app/kanban/guard.py` | yes |
| 02 : l'agent `/run` ne voit aucun jeton, l'image reste non-root | 2, 10 | 2, 9 | `app/main.py` | yes |
| 03 : `/mcp` n'accepte que `POST`, après le gardien | 3, 4, 9 | 3, 4, 8 | `app/kanban/http_app.py` | yes |
| 04 : erreur imprévue d'un outil MCP : message générique, détail dans les logs | 5, 6, 7 | 5, 6 | `app/kanban/mcp_server.py` | yes |

Le critère 11 s'applique aux quatre tickets : `make check` vert, aucun test existant modifié. Aucun ticket ne touche une porte de contrôle (`pyproject.toml`, Makefile, CI, `.gitleaks.toml`) : tous sont `Kind: feature` (F-012). Aucun ticket ne bloque un autre (fichiers disjoints) ; l'ordre 01 → 04 est conseillé, du plus simple au plus délicat.

Le critère 10 (test du `Dockerfile`, sans code) est rattaché au ticket 02 plutôt qu'à un ticket à lui seul : un ticket dont tous les tests sont verts d'avance n'aurait aucun test rouge à commiter, et les deux critères protègent la même chose (ce que l'agent `/run` peut atteindre dans le conteneur).

Fichiers source que la fonctionnalité modifie, et rien d'autre :
- `app/kanban/guard.py` : `load_tokens`, `BearerGuard.__init__`.
- `app/main.py` : `agent_options` (et une constante privée de noms de variables).
- `app/kanban/http_app.py` : `create_kanban_app` (et une petite application ASGI privée).
- `app/kanban/mcp_server.py` : `build_server` (les six outils) et un assistant privé de traduction des erreurs.

Les tests nouveaux vont dans de nouveaux fichiers, un par ticket conseillé : `tests/test_token_separation.py` (01), `tests/test_agent_env.py` (02, plus le critère 10 dans `tests/test_deploy.py` ou dans ce fichier), `tests/test_kanban_methods.py` (03), `tests/test_kanban_internal_errors.py` (04). Les fichiers de test existants ne sont pas modifiés (critère 11, F-002), sauf ajout du critère 10 à `tests/test_deploy.py` si le développeur le préfère : un ajout n'affaiblit rien.

## Interfaces
Aucune signature publique ne change : `load_tokens(env)`, `BearerGuard(app, tokens)`, `actor_of(scope)`, `create_kanban_app(env)`, `create_app(env)`, `build_server(board, actor_of)`, `create_server(env)` et `agent_options(workdir, requested_budget)` gardent leurs paramètres et leurs types de retour. Ce qui change dans l'interface (au sens large : invariants, erreurs, messages, en-têtes) :

### Ticket 01 : `load_tokens` et `BearerGuard` (`app/kanban/guard.py`)
- `load_tokens(env)` ajoute une violation par jeton d'acteur égal à `env["AGENT_TOKEN"]`, **seulement si** `env.get("AGENT_TOKEN")` est présent et non vide. Forme : `KANBAN_TOKEN_USER a la même valeur que AGENT_TOKEN`. Elle rejoint la liste existante (`" ; "`), dans la même `TokenConfigError` « Configuration des jetons refusée : … », levée `from None`. Le message ne cite jamais de valeur.
- La comparaison porte sur la valeur brute (égalité de chaînes) ; aucune exigence de temps constant au démarrage. Un jeton vide n'est pas comparé (il est déjà refusé par « manque ou est vide »).
- La variable lue est celle de `env`, pas `os.environ` : `create_app(env)` lit donc `AGENT_TOKEN` dans l'`env` reçu. En production (`env=None`), c'est `os.environ`, la même source que `app.main`. Les tests existants de `create_app` ne mettent pas `AGENT_TOKEN` dans `env` (il est posé par `monkeypatch.setenv`) : ils ne sont pas affectés.
- Le contrôle ne vit que dans `load_tokens`, donc ne s'applique qu'en HTTP. Le mode stdio (`create_server`) n'appelle pas `load_tokens` : il n'est pas concerné (spec, critère 1).
- `BearerGuard.__init__(app, tokens)` lève `TokenConfigError` si au moins une valeur de `tokens` est vide (`""`). Message : « Configuration des jetons refusée : jeton vide pour l'acteur user. » (un acteur nommé par jeton vide, aucune valeur citée, pas même celles des autres acteurs). Une table vide (`{}`) reste acceptée : le gardien refuse alors toute requête (échec fermé), hors périmètre.

### Ticket 02 : `agent_options` (`app/main.py`)
- `agent_options(...)` renvoie un `ClaudeAgentOptions` dont `env` vaut exactement `{"AGENT_TOKEN": "", "KANBAN_TOKEN_USER": "", "KANBAN_TOKEN_TRIAGE": "", "KANBAN_TOKEN_WORKER": "", "KANBAN_TOKEN_REVIEWER": ""}`, quel que soit `os.environ`. Les autres champs ne changent pas.
- Mécanisme (SDK `claude_agent_sdk`, `subprocess_cli.py`) : l'environnement du CLI est `{**os.environ, "CLAUDE_CODE_ENTRYPOINT": ..., **options.env, ...}`. Écraser par `""` est donc la seule façon de masquer une variable ; toute variable absente de `options.env` (dont `ANTHROPIC_API_KEY`, `PATH`, `HOME`) reste transmise. `os.environ` n'est pas modifié.
- La liste des cinq noms est une constante privée de `app/main.py`. Elle **duplique** les noms de `app/kanban/guard.py` (`_VARIABLES`) : le contrat import-linter « L'API existante ignore le Kanban » interdit à `app.main` d'importer `app.kanban`. Le test du critère 2 fige la liste ; un futur jeton d'acteur devra être ajouté aux deux endroits (noté en Limites).
- Pour tester : `app.main` lit `AGENT_TOKEN` à l'import ; le test le pose avant l'import (même technique que `_import_app_main` de `tests/test_startup.py`), pose aussi des `KANBAN_TOKEN_*` non vides dans `os.environ` par `monkeypatch.setenv`, puis appelle `agent_options(tmp_path)`.

### Ticket 02 bis : critère 10, `Dockerfile` (aucun code)
- Le `Dockerfile` actuel finit déjà par `USER app` : le test est vert d'avance et porte `factory_green_ok(reason="caractérisation : le Dockerfile finit déjà par USER app")`.
- Lecture statique : dernière instruction `USER` (insensible à la casse, commentaires ignorés, comme `_code_lines` de `tests/test_deploy.py`) ; échec si elle manque ou si sa valeur n'est pas `app`. `USER app:app` ou `USER 1000` sont refusés par ce test (la spec dit « n'est pas `app` »).

### Ticket 03 : méthodes de `/mcp` (`app/kanban/http_app.py`)
- Nouvelle application ASGI privée (par exemple `_post_only(app)` ou une classe `_PostOnly`), placée **derrière le gardien et devant l'application MCP** : `Route("/mcp", endpoint=BearerGuard(_post_only(mcp_app), tokens))`. Ordre obtenu : gardien (401) → méthode (405) → `Host`/`Origin` du SDK (421/403) → MCP.
- Pour un scope `http` dont la méthode n'est pas `POST` : réponse immédiate 405, en-têtes `allow: POST`, `content-type: application/json`, `content-length`, corps `{"detail": "Méthode non autorisée."}`, sans appeler l'application MCP. Tout autre scope (`lifespan`, ou `http` en `POST`) passe inchangé.
- Toutes les méthodes autres que `POST` sont refusées (`GET`, `DELETE`, mais aussi `PUT`, `PATCH`, `HEAD`, `OPTIONS`) : liste blanche, question tranchée 2.
- Rien ne change pour `POST /mcp`, ni pour `/` (`app.main`).
- Comportement actuel, mesuré le 2026-11-19 sur ce dépôt (SDK `mcp` 2.3.0) : `GET /mcp` avec jeton répond 200 et ouvre un flux SSE sans fin ; `DELETE /mcp` répond déjà 405, mais sans en-tête `Allow` et avec un corps JSON-RPC du SDK ; un `POST` avec un `Origin` inconnu répond déjà 403 ; sans jeton, toute méthode répond déjà 401. Les critères 4 et 9 sont donc des caractérisations (`factory_green_ok`) ; les tests rouges du ticket sont ceux du critère 3 (`GET` : statut ; `DELETE` : en-tête `Allow`).

### Ticket 04 : erreurs des outils MCP (`app/kanban/mcp_server.py`)
- Un seul point de traduction, privé, utilisé par les six outils (par exemple un gestionnaire de contexte `_tool_errors(tool_name)`, ou un décorateur) :
  - `KanbanError` → `ToolError(str(exc)) from exc`, comme aujourd'hui (critère 7) ;
  - toute autre `Exception` → `logger.exception(...)` (type et pile d'appels, niveau `ERROR`), puis `ToolError("Erreur interne du serveur.") from None`. Le `from None` vide `__cause__` : le SDK, qui journalise ensuite le `ToolError` au niveau `INFO`, ne voit plus l'exception d'origine.
  - `BaseException` hors `Exception` (`CancelledError`, `KeyboardInterrupt`) n'est pas interceptée.
- Le journal : `logger = logging.getLogger(__name__)` (`app.kanban.mcp_server`). Le message du journal nomme l'outil, pas les arguments. Aucune configuration de `logging` n'est ajoutée : sans gestionnaire, Python écrit les messages de niveau `WARNING` et plus sur la sortie d'erreur (`logging.lastResort`), avec la pile ; sous uvicorn (qui ne configure que ses propres journaux) comme en stdio, cela arrive dans `docker compose logs` ou sur la sortie d'erreur de Claude Code. Rien n'est écrit sur la sortie standard (invariant du mode stdio).
- Message reçu par le client. Le SDK `mcp` 2.3 préfixe **tout** `ToolError` levé par un outil : le texte reçu est `Error executing tool <nom>: <message>` (déjà le cas des erreurs métier, ex. `Error executing tool get_card: Carte inconnue : 999.`). Le message reçu sera donc `Error executing tool get_card: Erreur interne du serveur.` : la partie qui suit le préfixe est exactement celle de la spec. Préfixe accepté : question tranchée 1.
- État actuel, mesuré le 2026-11-19 : le SDK 2.3 enveloppe déjà une exception imprévue dans `UnexpectedToolError("Error executing tool <nom>")`, sans son texte, et la journalise lui-même par `logger.exception` sur le chemin protocole. La fuite décrite dans la spec n'a donc pas lieu avec la version installée ; le ticket rend le message générique explicite, en français, indépendant de la version du SDK (`mcp>=2.3,<3` n'est pas figé dans `requirements.txt`), et garantit notre propre ligne de journal, y compris par `call_tool` en mémoire. Conséquence pour les tests : « ne contient ni le texte ni le type » est vert d'avance ; le test rouge est celui du message exact et celui du journal émis par `app.kanban.mcp_server`.

Fichiers de squelette autorisés pour le test writer : aucun, aucun fichier source n'est créé.

```factory-skeleton
```

## Seams
- Seam 1 : `create_app(env)` (`app/server.py`) avec `starlette.testclient.TestClient` et le `Host` public, comme `tests/test_server.py`. Entrée exposée (F-014) des refus des critères 1, 3, 4 et 9.
- Seam 2 : `load_tokens(env)` et `BearerGuard(app, tokens)` (`app/kanban/guard.py`), comme `tests/test_kanban_guard.py`. Critères 1 et 8.
- Seam 3 : `create_server(env)` (stdio) et `build_server(board, actor_of)` avec `call_tool` en mémoire, comme `tests/test_kanban_mcp.py` ; `create_kanban_app(env)` avec `TestClient` et `tools/call` en JSON-RPC brut, comme `tests/test_kanban_http.py`. Critères 5, 6, 7 ; c'est aussi l'entrée exposée HTTP du critère 5.
- Seam 4 : `agent_options(workdir)` de `app.main`, importé après `monkeypatch.setenv("AGENT_TOKEN", ...)`. Critère 2. L'agent n'est jamais lancé.
- Seam 5 : lecture statique du `Dockerfile`, comme `tests/test_deploy.py`. Critère 10.

Déclencher une exception imprévue (critères 5 et 6), deux façons, sans faux `Board` :
- `build_server(open_board(":memory:"), actor_of)` avec un `actor_of` qui lève `RuntimeError("/srv/secret.db SELECT * FROM cards")` : chaque outil appelle `actor_of` dans sa traduction d'erreurs. Simple, vaut pour les six outils.
- Pour un cas réel et pour l'adaptateur HTTP : une carte dont `created_at` vaut `'pas une date'`, réécrite en SQL brut dans un fichier SQLite (technique de `tests/test_kanban_dates.py`) ; `get_card` lève alors un `ValueError` de `fromisoformat` (risque accepté du durcissement 2). Par `create_server(env)` (stdio) et par `create_kanban_app(env)` ou `create_app(env)` (HTTP), le texte reçu ne contient ni `pas une date`, ni `ValueError`, ni `isoformat`.

Cas limites que les tests doivent couvrir :
- Critère 1 : chacun des quatre `KANBAN_TOKEN_*` égal à `AGENT_TOKEN` (paramétré) → `TokenConfigError`, message qui contient le nom de la variable et `AGENT_TOKEN`, et ne contient ni la valeur commune ni aucune autre valeur de jeton ; par `create_app(env)` et par `load_tokens(env)`. `AGENT_TOKEN` absent ou `""` dans `env` avec un jeton quelconque → aucun refus pour ce motif. Jetons distincts de `AGENT_TOKEN` → démarrage normal.
- Critère 2 : avec des `KANBAN_TOKEN_*` non vides dans `os.environ`, `agent_options(...).env` vaut les cinq noms à `""` ; `ANTHROPIC_API_KEY` n'est pas dans `options.env` (donc transmise par le SDK). Les autres champs (`allowed_tools`, `setting_sources`, `max_budget_usd`) ne changent pas.
- Critère 3 : `GET`, `DELETE`, `PUT` et `PATCH` avec jeton valide → 405, `allow: POST` ; `POST` `tools/list` → 200. **Attention :** un `client.get("/mcp")` du `TestClient` reste bloqué tant que le code n'est pas écrit (flux SSE sans fin, vérifié). Le test rouge doit lire la réponse par `client.stream("GET", ...)` sans lire le corps, ou appeler l'application ASGI sous `asyncio.wait_for` et convertir le délai dépassé en `AssertionError` (F-015 : le rouge doit échouer sur une assertion, jamais sur un blocage ni sur `TimeoutError`).
- Critère 4 : sans jeton et avec un jeton inconnu, `GET`, `DELETE`, `POST` → 401 (le 401 passe avant le 405).
- Critère 5 : message reçu égal à `Error executing tool <nom>: Erreur interne du serveur.` (question tranchée 1) ; par `call_tool` en mémoire, `str(exc)` du `ToolError` ; par HTTP, `isError` vrai et texte du contenu. Au moins deux outils différents.
- Critère 6 : `caplog` au niveau `ERROR` sur `app.kanban.mcp_server` : un enregistrement dont `exc_info` porte le type d'origine (`RuntimeError` ou `ValueError`) et une pile non vide.
- Critère 7 : un refus métier par `call_tool` (`get_card` id 999) garde exactement son texte actuel et n'émet aucun enregistrement `ERROR` de `app.kanban.mcp_server`.
- Critère 8 : `BearerGuard(app, {...4 jetons, l'un à ""})` → `TokenConfigError` ; le message nomme l'acteur et ne contient aucune des trois autres valeurs.
- Critère 9 : `POST /mcp` avec jeton valide, `Host` public et `Origin: https://evil.example` → 403 ; avec `Origin: https://<DOMAIN>` → 200.
- Critère 10 : sur le vrai `Dockerfile`, dernière `USER` = `app`. Le test du parseur peut aussi tourner sur des textes en mémoire (`USER root` en dernier, aucun `USER`) pour prouver qu'il échoue.

Les tests rouges attendent un refus par `try/except` + `raise AssertionError(...)`, jamais `pytest.raises` (F-015). Tout test vert d'avance porte `factory_green_ok(reason=...)` (F-010) : critères 4, 9, 10, et la partie « ni texte ni type » du critère 5.

## Menaces
Frontières franchies : Internet → `/mcp` (E1, requêtes HTTP non authentifiées ou authentifiées) ; requête HTTP → agent LLM `/run`, dont la consigne et tout ce qu'il lit sont non fiables, et qui a `Bash` dans le conteneur du serveur (E2) ; arguments des outils MCP produits par un LLM (E3) ; fichier SQLite et environnement du processus, sous le même utilisateur que l'agent (E4) ; configuration lue au démarrage (`.env`), source de confiance mais sujette aux erreurs humaines (E5).

| Menace | Entrée | Réponse | Critère, seam |
|--------|--------|---------|---------------|
| Un jeton de l'API ouvre le tableau, ou l'inverse (même valeur copiée dans deux variables) | E5 | Refus de démarrer, message sans valeur | 1, seams 1 et 2 |
| Un agent `/run` piloté par injection lit ses variables (`env`, `printenv`) et recopie un jeton dans sa sortie, un fichier ou une requête sortante | E2 | Les cinq variables de jetons valent `""` dans le processus de l'agent | 2, seam 4 |
| Connexion `GET /mcp` gardée ouverte sans fin (épuisement de connexions, de tâches asyncio) par un porteur de jeton, y compris un agent | E1 | 405 immédiat avant le SDK | 3, seam 1 |
| Une réponse différente selon la méthode révèle l'existence ou le comportement de `/mcp` sans jeton | E1 | Gardien avant le filtre de méthode : 401 uniforme | 4, seam 1 |
| Fuite de chemins, de SQL ou de valeurs internes dans le texte d'une erreur imprévue, renvoyé au LLM appelant (et relayé ensuite) | E3, E4 | Message générique, exception non chaînée ; détail seulement dans les journaux | 5, seam 3 |
| Erreur imprévue invisible (pas de diagnostic, attaque répétée non remarquée) | E3, E4 | `logger.exception` au niveau `ERROR` | 6, seam 3 |
| Erreur de câblage future (`BearerGuard` construit sans `load_tokens`) : un jeton vide accepterait `Authorization: Bearer ` | E1 | Le gardien refuse sa propre construction | 8, seam 2 |
| Régression silencieuse de la protection contre le DNS rebinding (option du SDK retirée) | E1 | Test du 403 sur `Origin` inconnu | 9, seam 1 |
| Image repassée en `root` : l'agent `Bash` pourrait modifier l'application, les volumes, le système | E2 | Test statique de la dernière `USER` | 10, seam 5 |

Détail du filtre de méthode : il ne lit que `scope["method"]` et ne lit pas le corps ; il ne peut pas être contourné par un en-tête `X-HTTP-Method-Override` (le SDK ne l'interprète pas). Les journaux d'erreur peuvent contenir des données de cartes (texte, valeurs) mais jamais de jeton : aucun chemin de code ne place un jeton dans une exception levée par un outil.

Risques acceptés, inchangés ou nouveaux :
- L'agent `/run` lit encore l'environnement d'origine du serveur dans `/proc/1/environ` (et celui des processus parents) et peut ouvrir `/data/kanban.db` en écriture : même utilisateur, même conteneur. Le critère 2 réduit l'exposition par les commandes simples, il n'isole pas (spec, hors périmètre ; à trancher dans l'architecture de l'étape 3). `ANTHROPIC_API_KEY` reste visible de l'agent (le CLI en a besoin).
- Les cinq noms de variables masquées sont dupliqués entre `app/main.py` et `app/kanban/guard.py` (contrat d'import) : un nouveau jeton oublié dans `app/main.py` resterait visible de l'agent.
- Un porteur de jeton valide peut toujours ouvrir des `POST /mcp` lents (pas de limite de débit ni de durée sur `/mcp`, hors `read_timeout` de Caddy).
- Le message générique arrive préfixé par le SDK (`Error executing tool <nom>: `), qui révèle le nom de l'outil appelé, déjà connu de l'appelant.
- Sans configuration explicite de `logging`, le journal repose sur `logging.lastResort` ; une configuration future du journal racine qui le couperait ferait disparaître les erreurs (vérification en production après déploiement, voir les notes de la spec).

## Changements d'architecture
Écarts entre ce plan et le code, notés par le développeur à chaque ticket.

## Questions tranchées
Validées par l'élève le 2026-11-19, la spec est mise à jour en conséquence.
1. Critère 5 : le préfixe `Error executing tool <nom>: ` ajouté par le SDK est accepté. Le test exige un texte égal à `f"Error executing tool {nom}: Erreur interne du serveur."`.
2. Critère 3 : toute méthode autre que `POST` reçoit 405 (liste blanche). Les tests vérifient au moins `GET`, `DELETE`, `PUT` et `PATCH`.
3. Critère 5 : le ticket 04 est gardé, pour que la garantie ne dépende pas de la version du SDK.
4. Critère 10 : seul `USER app` exactement est accepté.
