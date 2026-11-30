# Architecture : Kanban agentique, étape 5a (les comptes)

Status: approved

Spec : [spec.md](spec.md) (approuvée) ; décisions : [../kanban-etape-5-interface/decisions.md](../kanban-etape-5-interface/decisions.md) (Q0 à Q17) ; architecture de l'étape 4 : [../kanban-etape-4-relecteur/architecture.md](../kanban-etape-4-relecteur/architecture.md) (menaces R1 à R17) ; architecture du projet : [../../architecture.md](../../architecture.md) ; langue du domaine : [GLOSSARY.md](../../../GLOSSARY.md).

Base relue : branche `feature/kanban-etape-5-interface`, HEAD `c231b9d` (code de `main` = `2b54694`, étape 4 et durcissement 5).

Vocabulaire employé ici (écrit dans le glossaire au ticket 12) :
- **Compte** : une personne admise sur le service. Rôle `admin` (l'**administrateur**, un seul) ou `member` (un **proche**). Statut `active` ou `disabled`.
- **Propriétaire** : le compte qui a créé une carte (`owner_id`). Il est seul à la voir et à la toucher.
- **Invitation** : une adresse e-mail admise par l'administrateur, consommée par la première connexion vérifiée.
- **Session** : la preuve de connexion d'un navigateur. Le serveur la crée après le jeton Firebase. Le cookie porte un secret ; la base ne garde que son empreinte.
- **Identité vérifiée** : ce que rend le vérificateur d'identité (`uid`, adresse, adresse vérifiée). Le reste du code ne connaît pas Firebase.
- **Source de facturation** : `subscription` (abonnement, cartes de l'administrateur) ou `api_key` (clé API, cartes des proches).
- **Plafond personnel** : la dépense maximale d'un compte par jour UTC. **Plafond de la clé API** : la dépense maximale de toutes les cartes des proches par jour UTC. **Plafond quotidien** (`DAILY_BUDGET_USD`) : le filet absolu, toutes sources confondues.
- **Suppression** : la pose de `deleted_at` sur une carte. La carte disparaît partout ; ses exécutions restent.
- **Candidate** : une carte que l'orchestrateur peut lancer (« En cours », sans Échec, non supprimée, sans exécution en cours), avec les données de son propriétaire.

Conflit de langue relevé : le glossaire réserve « utilisateur » à l'acteur `user`. La spec emploie « utilisateur » pour une personne. Ce document emploie **compte** pour la personne et garde **acteur `user`** pour la connexion humaine. Le ticket 12 met à jour **Acteur** : « `user` = une connexion humaine ; le compte dit laquelle ».

## Plan

L'acteur ne change pas. Le cœur gagne une seconde dimension : le **compte**. Chaque méthode humaine du tableau reçoit le propriétaire en argument nommé obligatoire (`owner=`). Elle refuse toute carte d'un autre compte, ou supprimée, par `CardNotFound`. Les règles de comptes (invitation, liaison de l'`uid`, sessions, désactivation, rôle admin) vivent dans un nouveau module pur du cœur, `accounts`. Firebase vit derrière un port. L'API web est un adaptateur mince.

```
navigateur ──HTTPS──▶ caddy ──▶ app/server.py (create_app)
                                  ├─ /health
                                  ├─ /api/* ─▶ web.session.SessionGuard (Origin, cookie __Host-session)
                                  │             └─▶ web.api ─▶ Board (owner = compte de la session)
                                  │                         ─▶ Board.accounts (sign_in, admin, spending)
                                  │                         ─▶ IdentityVerifier (FirebaseVerifier | faux) au POST /api/session
                                  │                         ─▶ serve_deliverable (même service que la route Bearer)
                                  ├─ /mcp ─▶ BearerGuard ─▶ http_app ─▶ build_server(owner = admin) ─▶ Board
                                  ├─ /cards/{id}/deliverable ─▶ BearerGuard ─▶ deliverable_app(owner = admin)
                                  └─ lifespan : nettoyage, purge des sessions expirées, Orchestrator.run_forever()
                                                 Board.schedule ─▶ candidates (rôle, statut, dépense du propriétaire)
                                                 ─▶ première candidate qui peut partir ─▶ AgentRequest(billing_source)
                                                 ─▶ SdkRunner : CLAUDE_CODE_OAUTH_TOKEN xor ANTHROPIC_API_KEY
```

```
app/kanban/          cœur pur (model, errors, board, accounts) + adaptateurs (sqlite_store, mcp_server, http_app, guard)
app/identity/        ports.py (pur : IdentityVerifier, erreurs) ; firebase.py (seul module qui importe jwt, cryptography, httpx)
app/web/             session.py (Origin, cookie, compte dans le scope) ; api.py (routes /api, contrat d'erreurs)
app/orchestrator/    reconciler (file sans blocage, plafonds, pause par source), ports (billing_source, CardFiles.remove),
                     profiles (BillingCredentials, DAILY_BUDGET_USD = 8), sdk_runner (variables par source),
                     deliverable_http (serve_deliverable partagé), card_files (remove), prompts (paramètres facultatifs)
```

Pourquoi ces modules :
- **`accounts` est séparé de `board`.** `board.py` fait déjà 588 lignes et porte les cartes. Les règles de comptes forment un autre groupe, avec leurs propres erreurs. Les deux partagent le même `Store`, donc la même transaction (désactiver et supprimer les sessions ensemble). `Board.accounts` rend l'objet `Accounts` : un seul `open_board`, un seul magasin.
- **Le hachage de la session est dans le cœur.** `Accounts` reçoit le secret du cookie et le hache lui-même (`hashlib.sha256`, calcul pur). Le magasin ne voit jamais le secret. La règle « empreintes seules » vit à un seul endroit.
- **Le tirage du secret est dans l'adaptateur web** (`secrets.token_urlsafe(32)`). Le cœur reste déterministe et testable.
- **`IdentityVerifier` a deux adaptateurs** (Firebase et le faux des tests) : c'est un vrai seam.
- **Le choix de la carte à lancer reste dans `reconciler`** (noyau pur de l'orchestrateur). La pause par source et la présence de la clé API sont des états de l'orchestrateur, pas du tableau.

### Seams retenus

Spec, « Testing Decisions ». Aucun autre seam n'est ajouté, sauf l'adaptateur Firebase, avec sa raison.

| Seam | Adaptateurs | Ce qui change |
|------|-------------|---------------|
| **`create_app(env, *, runner, clock, verifier)`** (seam principal) | `FirebaseVerifier` en production ; `FakeVerifier` (`tests/api_fakes.py`) en test | Nouveau paramètre `verifier`. Client `TestClient(app, base_url="https://<DOMAIN>")` : le cookie `Secure` part en HTTPS. Couvre sessions, `Origin`, invitations, comptes, isolation, API, suppression, contrat d'erreurs. |
| `Orchestrator.reconcile_once()` + `wait_idle()` | `tests/orchestrator_fakes.py` | `make_env(api_key_available=...)` ; aide qui crée un proche par le cœur (`board.accounts.invite` puis `sign_in`). Source de facturation, plafonds, file sans blocage, pause par source. |
| `build_options(request, *, credentials)` | — | Variables d'environnement de chaque source. |
| `/mcp` par `create_app` (Bearer) et `create_server` (stdio) | — | Isolation par le jeton MCP, six outils, paramètres facultatifs. Base préparée par `open_board` sur le même fichier, avant le démarrage. |
| `open_board(fichier, *, clock, admin_email)` | — | Migration v1, v2, v3 → v4 ; puis `Board` et `Board.accounts` sur la base migrée (seam 1 historique). |
| `FirebaseVerifier(project_id, *, fetch_keys, clock).verify(token)` | faux téléchargement de clés, clés RSA générées dans le test | **Raison** : c'est le seul code qui touche aux jetons JWT, et `create_app` ne peut pas l'exercer sans le vrai Google. La spec le nomme (« Adaptateur Firebase »). Un cas par vérification. |

Horloge : la même horloge injectée sert au tableau, aux comptes (expiration des sessions, minuit UTC) et à l'orchestrateur. `FirebaseVerifier` reçoit la sienne.

### Fichiers touchés (liste fermée)

Le garde-fou refuse tout fichier source absent de cette liste. Un écart est noté dans « Changements d'architecture ».

| Fichier | Nature | Tickets |
|---------|--------|---------|
| `app/kanban/model.py` | modifié : `AccountRole`, `AccountStatus`, `BillingSource`, `VerifiedIdentity`, `Account`, `AccountView`, `Invitation`, `BudgetSettings`, `Spending`, `CardRuns`, `Candidate` ; `CardDraft.owner_id`, `CardDraft.deleted_at` ; `Schedule` refait ; `ReportParams` facultatifs | 00, 03, 04, 05, 06, 08, 09 |
| `app/kanban/errors.py` | modifié : `AccessDenied`, `IdentityRefused`, `AdminOnly`, `AccountConflict`, `AccountNotFound`, `InvitationNotFound` | 03, 04 |
| `app/kanban/accounts.py` | **nouveau**, cœur pur : `Accounts`, `normalize_email`, `billing_source` | 00, 03, 04, 09, 11 |
| `app/kanban/board.py` | modifié : port `Transaction` étendu ; `Board.accounts` ; `owner=` sur les méthodes humaines ; `list_runs`, `delete_card`, `meta()` ; `start_run` refuse une carte supprimée ; `schedule` refait | 00, 05, 06, 07, 09 |
| `app/kanban/sqlite_store.py` | modifié : schéma v4, migrations v1/v2/v3 → v4, `open_board(admin_email=)`, nouvelles requêtes | 00, 03, 04, 05, 06, 07, 09 |
| `app/kanban/mcp_server.py` | modifié : `build_server(board, actor_of, *, owner)` ; `create_server` agit comme l'administrateur ; description de `create_card` (paramètres facultatifs) | 05, 08 |
| `app/kanban/http_app.py` | modifié : lit `ADMIN_EMAIL` (facultatif ici), passe `owner` = administrateur, purge les sessions expirées au démarrage | 00, 03, 05 |
| `app/identity/__init__.py` | **nouveau**, vide | 01 |
| `app/identity/ports.py` | **nouveau**, pur : `IdentityVerifier`, `IdentityError`, `IdentityUnavailable` | 01, 02 |
| `app/identity/firebase.py` | **nouveau** : `FirebaseVerifier`, `KeysResponse`, `fetch_google_keys`, `load_firebase_project_id` | 01, 02 |
| `app/web/__init__.py` | **nouveau**, vide | 01 |
| `app/web/session.py` | **nouveau** : `SessionGuard`, `account_of`, `session_cookie`, `cleared_cookie` | 01, 03 |
| `app/web/api.py` | **nouveau** : `create_api`, contrat d'erreurs, routes `/api` | 01, 03, 04, 06, 07, 11 |
| `app/server.py` | modifié : refuse de démarrer sans `ADMIN_EMAIL` ni `FIREBASE_PROJECT_ID` ; `verifier=` ; monte `/api` ; `SdkRunner(credentials=...)` ; `api_key_available` ; `pause_of` | 00, 03, 05, 06, 09, 10, 11 |
| `app/orchestrator/ports.py` | modifié : `AgentRequest.billing_source` ; `CardFiles.remove` | 07, 09 |
| `app/orchestrator/profiles.py` | modifié : `BillingCredentials`, `load_credentials` ; défaut de `DAILY_BUDGET_USD` à 8 | 09, 10 |
| `app/orchestrator/reconciler.py` | modifié : `get_card`/`add_comment` avec `owner=card.owner_id` (05) ; candidates et source (09) ; plafonds, clé absente, file sans blocage (10) ; pause par source, `pause_until` (11) | 05, 09, 10, 11 |
| `app/orchestrator/sdk_runner.py` | modifié : `build_options(request, *, credentials)`, `SdkRunner(*, credentials, query=...)` | 09 |
| `app/orchestrator/deliverable_http.py` | modifié : `serve_deliverable(board, files, card_id, *, owner)` partagé ; `deliverable_app(board, files, *, owner)` | 05, 06 |
| `app/orchestrator/card_files.py` | modifié : `LocalCardFiles.remove(card_id)` | 07 |
| `app/orchestrator/prompts.py` | modifié : `user_message` n'écrit aucune ligne pour un paramètre absent | 08 |
| `app/orchestrator/prompts/triage.md`, `prompts/report/definition_of_ready.md`, `prompts/report/role.md` | modifiés (contenu) : sujet déduit du titre et de la description ; le tri demande des précisions s'il manque l'essentiel | 08 |
| `pyproject.toml` (`[project].dependencies`, `[tool.importlinter]`), `requirements.txt`, `uv.lock` | modifiés : `pyjwt[crypto]` et `httpx` déclarés ; contrats d'import | 01 (`Kind: tooling`, F-012) |
| `.env.example`, `.github/workflows/deploy.yml` | modifiés : `ADMIN_EMAIL`, `FIREBASE_PROJECT_ID` ; `DAILY_BUDGET_USD=8` ; commentaire des deux sources | 01 (`Kind: tooling`, F-012) |
| `docs/architecture.md`, `GLOSSARY.md`, `README.md` | docs | 12 |
| Tests | nouveaux : `tests/api_fakes.py` (aide : `FakeVerifier`, client, connexion), `tests/test_accounts_migration.py`, `tests/test_firebase_verifier.py`, `tests/test_api_session.py`, `tests/test_api_admin.py`, `tests/test_kanban_isolation.py`, `tests/test_api_cards.py`, `tests/test_api_delete.py`, `tests/test_orchestrator_billing.py`, `tests/test_orchestrator_queue.py` ; étendus : `test_kanban_migration.py`, `test_kanban_contracts.py`, `test_deploy.py`, `test_server.py`, `test_deliverable.py`, `test_retraits.py`, `test_server_orchestrator.py`, `test_server_e2e.py`, `test_kanban_mcp.py`, `test_kanban_http.py`, `test_kanban_cards.py`, `test_prompts.py`, `test_sdk_runner.py`, `test_sdk_cli_settings.py`, `test_path_guard.py`, `test_orchestrator_guards.py`, `test_orchestrator_judge_guards.py`, `test_orchestrator_cycle.py`, `test_orchestrator_card_files.py`, `test_kanban_outcomes.py` ; aide `tests/orchestrator_fakes.py` ; ajout mécanique de `owner=` dans les fichiers de « Tests existants dont l'attente change » | 00 à 11 |

Inchangés : `app/kanban/guard.py` (le Bearer reste tel quel ; `/api` ignore l'en-tête `Authorization`), `app/kanban/__main__.py`, `app/orchestrator/path_guard.py`, `results.py`, `charts.py`, `chart_draw.py`, `conversion.py`, `no_images.lua`, `Dockerfile` (les dépendances arrivent par `requirements.txt`), `docker-compose.yml` (`env_file: .env` transmet les nouvelles variables), `Caddyfile`, `Makefile`, `.gitleaks.toml`, `.github/workflows/ci.yml`, `scripts/*`.

### Bibliothèque JWT : PyJWT (`pyjwt[crypto]`)

Choix : **PyJWT avec `cryptography`**, et **`httpx`** pour télécharger les clés.

Pourquoi :
- **Aucun paquet de plus dans l'image.** `mcp` dépend déjà de `pyjwt[crypto]` (2.15.1 dans `uv.lock`, avec `cryptography` 50.0.2) et de `httpx` (0.28.1). On les déclare en dépendances directes pour ne pas dépendre d'un choix interne de `mcp`.
- **`firebase-admin` est écarté.** Il tire `google-api-core`, `google-cloud-firestore`, `grpcio` et d'autres paquets lourds. Il fait des appels réseau synchrones. Il ne sert ici qu'à une vérification de signature.
- **`python-jose` est écarté** (maintenance faible, historique de confusions d'algorithme). **`authlib`/`joserfc`** ajoutent un paquet sans rien apporter de plus.
- PyJWT exige la liste des algorithmes à l'appel (`algorithms=["RS256"]`). L'adaptateur vérifie en plus l'en-tête `alg` avant tout.
- `PyJWKClient` de PyJWT n'est pas utilisé : il télécharge en `urllib` synchrone, avec une durée de cache fixe. L'adaptateur télécharge lui-même, en `httpx` asynchrone, et suit `Cache-Control`.

Clés : point d'accès documenté par Firebase, `https://www.googleapis.com/robot/v1/metadata/x509/securetoken@system.gserviceaccount.com` (objet JSON `kid` → certificat PEM). Le certificat est lu par `cryptography.x509` ; seule une clé RSA est admise.

### Tickets proposés (écrits ensuite par la session principale avec to-tickets)

| # | Ticket | Kind | Stories | Critères | Security boundary | Blocked by |
|---|--------|------|---------|----------|-------------------|------------|
| 00 | **Schéma v4 et compte administrateur** : tables `users`, `invitations`, `sessions`, `settings` ; `cards` reconstruite (`owner_id`, `deleted_at`) ; migrations v1, v2, v3 → v4 en une transaction ; administrateur créé depuis `ADMIN_EMAIL` (plafond 3 $, `uid` vide) ; toutes les cartes rattachées ; plafond de la clé API à 5 $ ; `Board.accounts.admin()` ; `create_card` rattache provisoirement la carte à l'administrateur ; `create_app` refuse de démarrer sans `ADMIN_EMAIL` ou `FIREBASE_PROJECT_ID` | feature | 26, 33, 62, 63, 64 | 16, 34 | **yes** | None |
| 01 | **Outillage des comptes** : `pyjwt[crypto]` et `httpx` déclarés (`pyproject.toml`, `requirements.txt`, `uv.lock`) ; paquets `app/identity` et `app/web` créés **à l'étape code** (docstring et fonctions `raise NotImplementedError`), dans le même commit que les contrats import-linter ; `accounts` ajouté au contrat du cœur pur ; `.env.example` et `deploy.yml` (`ADMIN_EMAIL`, `FIREBASE_PROJECT_ID`, `DAILY_BUDGET_USD=8`, les deux sources) | tooling | 13, 64 | contrats ; 35 (partie `.env.example`) | no | 00 |
| 02 | **Vérificateur Firebase** : `FirebaseVerifier` (RS256 seul, `kid` connu, `aud`, `iss`, `exp`, `iat`, `auth_time`, `sub`, adresse), téléchargement des clés (délai, taille, `Cache-Control`, sans redirection), 503 si clés inaccessibles | feature | 2, 13, 20 | 2 (côté adaptateur) | **yes** | 01 |
| 03 | **Sessions** : `POST /api/session`, `DELETE /api/session`, `GET /api/me` ; `SessionGuard` (`Origin`, cookie `__Host-session`, 401) ; `Accounts.sign_in` (adresse vérifiée, liaison de l'administrateur), `session_account` (7 j, 30 j, `last_seen_at` à l'heure), `sign_out`, purge au démarrage ; contrat d'erreurs de base ; Bearer sur `/api` et cookie sur `/mcp` refusés | feature | 1, 3, 4, 5, 6, 7, 8, 9, 10, 11, 12, 26, 54 | 1 (administrateur), 2 (par la route), 5, 6, 7, 8, 9, 10, 28 (base) | **yes** | 00, 02 |
| 04 | **Invitations et comptes** : routes `/api/admin/*` ; inviter, lister, retirer ; consommation d'une invitation à la connexion ; refus sans invitation ou compte désactivé ; `uid` qui fait foi ; désactiver (sessions supprimées dans la transaction), réactiver, refus de se désactiver ; plafonds réglables (validation 422) ; `member` → 403 | feature | 14 à 24, 27, 42 | 1 (proche), 3, 4, 11, 12, 13, 25 (validation) | **yes** | 03 |
| 05 | **Isolation dans le cœur** : `owner=` obligatoire sur `create_card`, `list_cards`, `get_card`, `update_card`, `move_card`, `add_comment` ; carte supprimée ou d'un autre compte → `CardNotFound` ; `/mcp`, stdio et `/cards/{id}/deliverable` agissent comme l'administrateur ; l'orchestrateur passe `owner=card.owner_id` | feature | 28, 29, 31, 32, 34, 35, 61 | 15, 17, 33 | **yes** | 04 |
| 06 | **API des cartes** : `GET/POST /api/cards`, `GET/PATCH /api/cards/{id}`, `move`, `comments`, `GET /api/cards/{id}/deliverable` (service partagé), `Board.list_runs` (exécutions et coût total), `GET /api/meta` ; champs d'identité refusés ; contrat d'erreurs complet | feature | 30, 48, 49, 50, 51, 52, 53, 54 | 14 (sauf suppression), 26, 27, 28, 29 | **yes** | 05 |
| 07 | **Suppression** : `DELETE /api/cards/{id}` ; `Board.delete_card` (`CardLocked` pendant une exécution) ; `LocalCardFiles.remove` ; carte absente de la file ; `start_run` refuse une carte supprimée ; exécutions gardées et comptées | feature | 47, 57, 58, 59, 60 | 14 (supprimer), 31, 32 | **yes** | 06 |
| 08 | **Paramètres facultatifs** : `subject`, `goal`, `audience` facultatifs, `depth` par défaut `summary` ; message de l'agent sans ligne vide ; prompts du tri et du Rapport ; description de `create_card` | feature | 55, 56 | 30 | no | 06 |
| 09 | **Source de facturation** : `Board.schedule` rend les candidates (rôle, statut, dépense et plafond du propriétaire ; dépense et plafond de la clé API) ; `billing_source` ; `AgentRequest.billing_source` ; `BillingCredentials` ; `build_options` pose les deux variables ; un propriétaire désactivé ne part pas | feature | 25, 36, 37, 38 | 18, 19 | **yes** | 04, 07 |
| 10 | **File sans blocage et plafonds** : plafond personnel, plafond de la clé API, clé absente (attente, un seul commentaire), plafond absolu à 8 $ par défaut ; la première candidate qui peut partir ; valeurs relues à chaque passage | feature | 39, 40, 41, 43, 44, 47 | 20, 21, 22, 25 (application) | **yes** | 09 |
| 11 | **Pause par source et `GET /api/schedule`** : une heure de reprise par source ; `Orchestrator.pause_until(source)` ; dépense du jour, plafond et pause du compte connecté | feature | 45, 46 | 23, 24 | **yes** | 10 |
| 12 | **Documentation** : `docs/architecture.md`, `GLOSSARY.md`, `README.md` (projet Firebase, variables, inviter un proche, sauvegarder avant la migration, se connecter juste après le déploiement) | docs | 65 | 35 | no | 02, 08, 11 |

Le critère 36 (production) se vérifie après déploiement, hors ticket.

Chemin critique : 00 → 01 → 02 → 03 → 04 → 05 → 06 → 07 → 09 → 10 → 11 → 12. 08 ne dépend que de 06.

Pourquoi ce découpage :
- **00 d'abord, sans dépendance nouvelle.** La migration et le compte administrateur se testent par `open_board` sur un fichier et par `create_app`. `accounts.py` naît au 00 (méthode `admin()` seulement) ; ainsi le 01 peut le citer dans un contrat (import-linter refuse un contrat qui cite un module absent).
- **01 crée `app/identity` et `app/web` à l'étape code**, avec leurs contrats, comme le ticket 01 de l'étape 4. Les tests rouges du 01 lisent `pyproject.toml`, `requirements.txt`, `.env.example` et `deploy.yml` (texte), sans importer les modules.
- **03 avant 04.** La première tranche de bout en bout est la connexion de l'administrateur (son compte existe depuis le 00). Le 04 ajoute les invitations, donc les proches.
- **05 change tous les appelants d'un coup.** `owner=` est obligatoire : le MCP, la route Bearer du livrable, le stdio et l'orchestrateur doivent le passer dans le même ticket, sinon `make check` casse. Les tests du 05 créent le proche et ses cartes par le cœur (`open_board` sur le fichier de la base), puis démarrent `create_app` et interrogent `/mcp`.
- **09 après 07.** Les deux touchent la requête de la file dans `sqlite_store` (cartes supprimées exclues, puis candidates) ; l'ordre évite de réécrire deux fois la même requête.
- **10 et 11 sont séparés.** Le 10 traite ce qui bloque une carte (plafonds, clé) ; le 11 ce qui bloque une source (limite d'usage) et la route qui l'expose.

### Tests existants dont l'attente change (spec, pas affaiblissement)

F-002 interdit d'affaiblir un test. Ces changements suivent un comportement voulu par la spec. Chaque ticket les fait à son étape tests et cite la story dans son rapport. Le reviewer vérifie qu'aucune autre assertion ne bouge.

| Ticket | Tests | Nouvelle attente |
|--------|-------|------------------|
| 00 | `test_kanban_migration.py` : `user_version == 3` ; version future paramétrée `[4, 99]` avec `"3" in message` | `user_version == 4` ; paramètres `[5, 99]` et `"4" in message` (critère 16) |
| 00 | `test_server_orchestrator.py::test_a_database_from_a_future_schema_refuses_startup` (version 4) | version 5 |
| 00 | Aides d'environnement de `create_app` : `server_env` de `test_server.py`, `test_deliverable.py`, `test_server_orchestrator.py` ; dictionnaires de `test_retraits.py` et `test_server_e2e.py` | gagnent `ADMIN_EMAIL` et `FIREBASE_PROJECT_ID` (aide de test, critère 34) |
| 01 | `test_deploy.py::test_env_example_has_the_daily_budget_with_its_default` (`DAILY_BUDGET_USD=3`) ; listes de noms de `deploy.yml` | `DAILY_BUDGET_USD=8` ; listes avec `ADMIN_EMAIL` et `FIREBASE_PROJECT_ID` |
| 01 | `test_kanban_contracts.py` : listes paramétrées du cœur et du noyau | gagnent `app.kanban.accounts` et les nouveaux interdits (ajout) |
| 05 | Tout appel direct d'une méthode humaine de `Board` (environ 390 appels dans 28 fichiers, dont `orchestrator_fakes.py`) | gagne `owner=<id de l'administrateur>` ; une aide `ADMIN = board.accounts.admin().id` ; ajout mécanique, aucune assertion ne bouge |
| 05 | `test_deliverable.py`, `test_kanban_http.py` : `deliverable_app(board, files)`, `build_server(board, actor_of)` appelés directement | gagnent `owner=` |
| 08 | `test_kanban_cards.py::test_create_card_refuses_missing_param_field` (`del params["goal"]` → refus) | le champ manquant devient `task_type` (toujours obligatoire) ; `goal` absent est accepté (story 55, critère 30) |
| 08 | `test_kanban_mcp.py`, `test_prompts.py`, s'ils comparent la description de `create_card` ou les lignes de `<parametres>` en entier | description « facultatifs » ; aucune ligne pour un champ absent |
| 09 | `test_sdk_runner.py`, `test_sdk_cli_settings.py`, `test_path_guard.py` : `AgentRequest(...)` sans `billing_source` ; `build_options(request)` ; `SdkRunner(query=...)` | `billing_source="subscription"` ; `credentials=` ; `SdkRunner(credentials=..., query=...)` |
| 10 | `test_orchestrator_guards.py::test_load_limits_defaults_when_absent_or_empty` (`daily_budget_usd=3.0`) | `8.0` (spec, « Orchestrateur et facturation ») |
| 10 | Tests de plafond où plusieurs cartes attendent : le plafond absolu ne s'arrête plus à la première carte bloquée | chaque carte bloquée reçoit son propre commentaire unique (critère 22) ; à vérifier au ticket |
| 10 | Tests à `daily_budget_usd=5.0` (`test_load_limits_reads_every_variable` n'est pas concerné) dont les cartes de l'administrateur dépensent plus de 3 $ | le plafond personnel de l'administrateur (3 $) s'applique ; à vérifier au ticket |

`Schedule.next_card` reste une propriété calculée (première candidate) : les tests de `test_kanban_outcomes.py` qui la lisent restent valables. L'orchestrateur ne s'en sert plus.

### Correspondance des stories

| Stories | Module |
|---------|--------|
| 1, 3, 4, 9, 10, 11 | `web.session.SessionGuard`, `web.api` (`/api/session`) |
| 2, 13, 20 | `identity.firebase.FirebaseVerifier` ; `accounts.Accounts.sign_in` (adresse vérifiée) |
| 5, 6, 7, 8 | `accounts.Accounts.sign_in`/`session_account` ; `sqlite_store` (table `sessions`) |
| 12 | `web.api` (`/api/me`) |
| 14, 15, 16, 17, 18, 19 | `accounts.Accounts` (`invite`, `list_invitations`, `revoke_invitation`, `sign_in`) |
| 21, 22, 23, 24, 27, 42 | `accounts.Accounts` (`list_accounts`, `update_account`, `settings`, `update_settings`, `AdminOnly`) |
| 25 | `reconciler` (propriétaire désactivé) |
| 26, 33, 62 | `sqlite_store` (migration v4) |
| 28, 29, 30, 32, 35 | `board.Board` (`owner=`, `_owned`) |
| 31, 34, 61 | `mcp_server.build_server(owner=)`, `http_app`, `deliverable_http.deliverable_app(owner=)` |
| 36, 37, 38 | `accounts.billing_source`, `reconciler`, `ports.AgentRequest.billing_source`, `sdk_runner.build_options` |
| 39, 40, 41, 43, 44 | `reconciler` (candidates), `board.Board.schedule` |
| 45 | `reconciler` (pause par source) |
| 46 | `accounts.Accounts.spending`, `Orchestrator.pause_until`, `web.api` (`/api/schedule`) |
| 47 | `sqlite_store` (dépense par jointure, cartes supprimées comprises) |
| 48, 49, 50, 51, 52, 53, 54 | `web.api`, `board.Board.list_runs`, `board.meta`, `deliverable_http.serve_deliverable` |
| 55, 56 | `model.ReportParams`, `prompts.Prompts.user_message`, fichiers de prompts |
| 57, 58, 59, 60 | `board.Board.delete_card`, `card_files.LocalCardFiles.remove`, `web.api` |
| 63, 64 | `server.create_app` (configuration), `profiles.load_credentials` |
| 65 | Ticket 12 |

## Interfaces

Formes de décision. Les noms privés restent libres.

### `app/kanban/model.py`

```python
AccountRole = Literal["admin", "member"]
AccountStatus = Literal["active", "disabled"]
BillingSource = Literal["subscription", "api_key"]


class VerifiedIdentity(BaseModel):  # frozen ; rendu par IdentityVerifier
    uid: str = Field(min_length=1, max_length=128)
    email: str = Field(min_length=1, max_length=320)  # non normalisée ; le cœur la normalise
    email_verified: bool


class Account(BaseModel):
    id: int
    uid: str | None  # None jusqu'à la première connexion (administrateur seul)
    email: str  # normalisée
    role: AccountRole
    status: AccountStatus
    daily_budget_usd: float  # plafond personnel
    created_at: datetime
    last_login_at: datetime | None


class AccountView(Account):
    spent_today_usd: float  # jour UTC de l'horloge du tableau


class Invitation(BaseModel):
    id: int
    email: str
    invited_by: int
    created_at: datetime
    consumed_at: datetime | None


class BudgetSettings(BaseModel):
    api_key_daily_budget_usd: float


class Spending(BaseModel):
    spent_usd: float
    daily_budget_usd: float
    source: BillingSource


class CardRuns(BaseModel):
    runs: list[Run]  # par id croissant
    total_cost_usd: float  # somme des cost_usd des exécutions closes


class ReportParams(BaseModel):  # extra="forbid", str_strip_whitespace=True
    task_type: TaskType
    subject: str | None = Field(default=None, min_length=1, max_length=1_000)
    goal: str | None = Field(default=None, min_length=1, max_length=1_000)
    audience: str | None = Field(default=None, min_length=1, max_length=1_000)
    depth: Depth = "summary"
    output_format: OutputFormat


class CardDraft(BaseModel):  # champs ajoutés
    owner_id: int
    deleted_at: datetime | None = None


class Candidate(BaseModel):
    card: Card
    owner_role: AccountRole
    owner_status: AccountStatus
    owner_spent_usd: float  # dépense du jour du propriétaire, cartes supprimées comprises
    owner_daily_budget_usd: float


class Schedule(BaseModel):
    candidates: list[
        Candidate
    ]  # in_progress, hors Échec, non supprimées, sans exécution running, par id
    cancelling: list[Run]
    running: list[Run]
    spent_usd: float  # toutes sources (plafond absolu)
    api_key_spent_usd: float  # cartes des comptes member
    api_key_daily_budget_usd: float  # lu dans settings à chaque appel

    @property
    def next_card(self) -> Card | None: ...  # première candidate ; compatibilité, sans règle de comptes
```

Une chaîne vide ou faite d'espaces dans un paramètre facultatif est refusée (`min_length=1` après retrait) : absent n'est pas vide. `None` dans `update_card` efface le champ.

### `app/kanban/errors.py`

| Erreur | Sens | HTTP |
|--------|------|------|
| `IdentityRefused` | adresse non vérifiée (règle du cœur) | 401 |
| `AccessDenied` | connexion refusée : sans invitation, compte désactivé, adresse liée à un autre `uid` ; message fixe « Accès sur invitation. » | 403 `access_denied` |
| `AdminOnly` | route d'administration pour un `member` | 403 |
| `AccountConflict` | inviter une adresse déjà invitée ou liée à un compte, retirer une invitation consommée, se désactiver soi-même | 409 |
| `AccountNotFound`, `InvitationNotFound` | identifiant inconnu | 404 |

Toutes héritent de `KanbanError`. Leur message ne cite jamais une valeur secrète.

### `app/kanban/accounts.py` (cœur pur)

```python
SESSION_IDLE: Final = timedelta(days=7)
SESSION_MAX: Final = timedelta(days=30)
LAST_SEEN_STEP: Final = timedelta(hours=1)
DEFAULT_MEMBER_BUDGET_USD: Final = 1.0

def normalize_email(value: object) -> str            # InvalidInput si invalide
def billing_source(role: AccountRole) -> BillingSource   # admin → subscription ; member → api_key ; seule règle

class Accounts:
    def __init__(self, store: Store, clock: Clock) -> None

    # connexion
    def sign_in(self, identity: VerifiedIdentity, session_secret: str) -> Account
    def session_account(self, session_secret: str) -> Account | None
    def sign_out(self, session_secret: str) -> None
    def purge_expired_sessions(self) -> int
    def admin(self) -> Account
    def spending(self, account_id: int) -> Spending

    # administration : `caller` est le compte de la session ; AdminOnly s'il n'est pas admin actif
    def list_accounts(self, caller: int) -> list[AccountView]
    def update_account(self, caller: int, account_id: int, changes: Mapping[str, Any]) -> AccountView
    def list_invitations(self, caller: int) -> list[Invitation]
    def invite(self, caller: int, email: object) -> Invitation
    def revoke_invitation(self, caller: int, invitation_id: int) -> None
    def settings(self, caller: int) -> BudgetSettings
    def update_settings(self, caller: int, changes: Mapping[str, Any]) -> BudgetSettings
```

Règles :
- **`normalize_email`** : chaîne seulement ; retrait des espaces autour, puis `str.lower()` ; 3 à 254 caractères ; un seul `@`, partie locale et domaine non vides, un point dans le domaine ; aucun espace, caractère de contrôle ni `<>,;:"()[]\`.
- **`sign_in`**, une transaction `write=True` :
  1. `email_verified` faux → `IdentityRefused`, rien d'écrit.
  2. Compte de cet `uid` : désactivé → `AccessDenied` ; sinon c'est lui (l'adresse peut avoir changé, critère 4). L'adresse enregistrée ne change pas (question ouverte 3).
  3. Sinon, compte de cette adresse : `uid` vide (administrateur pas encore lié) → désactivé : `AccessDenied` ; sinon liaison de l'`uid`. `uid` différent → `AccessDenied` (critère 4).
  4. Sinon, invitation non consommée de cette adresse → compte `member`, `active`, plafond `DEFAULT_MEMBER_BUDGET_USD`, `uid` lié ; invitation consommée (`consumed_at = now`).
  5. Sinon → `AccessDenied`. La transaction n'a rien écrit (critère 3).
  6. Session : `sha256(session_secret)` en hexadécimal (64 caractères), `created_at = last_seen_at = now` ; `last_login_at = now`.
- **`session_account`** : secret de plus de 100 caractères ou vide → `None` sans requête. Lecture par empreinte. Expirée si `now - last_seen_at > SESSION_IDLE` ou `now - created_at > SESSION_MAX` : la ligne est supprimée, `None`. Compte désactivé → `None` (défense en profondeur ; ses sessions sont déjà supprimées). `last_seen_at` n'est réécrit que si `now - last_seen_at > LAST_SEEN_STEP` ; sinon la lecture n'ouvre aucune transaction d'écriture (story 8).
- **`sign_out`** supprime la ligne de l'empreinte ; inconnue : rien.
- **`purge_expired_sessions`** supprime les sessions expirées (appelé au démarrage).
- **`admin`** rend l'unique compte `admin` (index unique partiel).
- **`spending(account_id)`** : dépense du jour UTC (depuis minuit, horloge du tableau) des exécutions des cartes du compte, cartes supprimées comprises ; même formule que `spent_since` (budget des exécutions `running`, coût des closes) ; plafond du compte ; source par `billing_source`.
- **`update_account`** : clés permises `status` (`active` | `disabled`) et `daily_budget_usd` ; toute autre clé (dont `role`) → `InvalidInput`. Plafond : `int` ou `float` strict (booléen refusé), fini, de 0 à 1 000 → sinon `InvalidInput` (422). `status = "disabled"` sur soi-même → `AccountConflict` ; sinon le statut change et **toutes les sessions du compte sont supprimées dans la même transaction**.
- **`invite`** : adresse normalisée ; une invitation de cette adresse existe (consommée ou non), ou un compte a cette adresse → `AccountConflict`.
- **`revoke_invitation`** : consommée → `AccountConflict` ; sinon la ligne est supprimée (pas d'historique des retraits).
- **`update_settings`** : clé `api_key_daily_budget_usd` seule ; mêmes contrôles que le plafond d'un compte.

### `app/kanban/board.py`

```python
class Board:
    @property
    def accounts(self) -> Accounts                    # même Store, même horloge

    # méthodes humaines : `owner` obligatoire, nommé
    def create_card(self, actor: str, data: Mapping[str, Any], *, owner: int) -> Card
    def list_cards(self, actor: str, *, owner: int, status: str | None = None,
                   role: str | None = None) -> list[Card]
    def get_card(self, actor: str, card_id: int, *, owner: int) -> CardDetail
    def update_card(self, actor: str, card_id: int, changes: Mapping[str, Any], *, owner: int) -> Card
    def move_card(self, actor: str, card_id: int, status: str, *, owner: int) -> Card
    def add_comment(self, actor: str, card_id: int, body: str, *, owner: int) -> Comment
    def list_runs(self, actor: str, card_id: int, *, owner: int) -> CardRuns          # nouveau (06)
    def delete_card(self, actor: str, card_id: int, *, owner: int) -> Card            # nouveau (07)

    # orchestrateur : sans compte, toutes les cartes non supprimées
    def start_run(...) -> Run          # inchangé ; carte supprimée → CardNotFound (07)
    def finish_run(...) -> Run         # inchangé
    def recover_interrupted_runs(...)  # inchangé
    def schedule(self, actor: str, *, since: datetime) -> Schedule   # forme refaite (09)

def meta() -> dict[str, Any]           # listes fermées, transitions, acquittement, bornes (06)
```

- **Isolation, une seule fonction privée** : `_owned(tx, card_id, owner)` lève `CardNotFound(f"Carte inconnue : {card_id}.")` si la carte est absente, supprimée ou d'un autre propriétaire. Toute méthode humaine passe par elle. Le message est identique dans les trois cas (critère 14). `list_cards` filtre par `owner_id` et `deleted_at IS NULL` dans la requête.
- **Ordre des contrôles** inchangé, l'existence comprenant la propriété : acteur → forme → existence et propriété → verrou → règle.
- `move_card` vers `done` : `ActorNotAllowed` si `actor != "user"` (inchangé). Avec la propriété, seul le propriétaire, sous `user`, valide sa carte (critère 17).
- `delete_card` : acteur `user` seul (`ActorNotAllowed` sinon) ; propriété ; exécution `running` → `CardLocked` ; sinon `deleted_at = now`, `updated_at = now`. Rend la carte supprimée. Le dossier est effacé par l'adaptateur web, après la transaction.
- `list_runs` : exécutions de la carte par `id` ; `total_cost_usd` = somme des `cost_usd` des exécutions closes.
- `create_card` (ticket 00, provisoire) rattache la carte à `tx.admin_account()` ; `owner=` arrive au 05.
- `meta()` lit `get_args` des littéraux, `_TRANSITIONS`, `_ACKNOWLEDGE`, et les bornes depuis les modèles (`NewCard.model_fields`, `ReportParams.model_fields`), plus `_MAX_COMMENT`. Aucune liste recopiée à la main (critère 27, F-018).

Port `Transaction`, ajouts (formes indicatives) : `admin_account`, `get_account`, `account_by_uid`, `account_by_email`, `insert_account`, `save_account`, `list_accounts`, `spent_by_owner(since) -> dict[int, float]`, `api_key_spent_since(since)`, `invitation_by_email`, `get_invitation`, `list_invitations`, `insert_invitation`, `save_invitation`, `delete_invitation`, `get_session(digest)`, `insert_session`, `touch_session`, `delete_session`, `delete_sessions_of(account_id)`, `delete_expired_sessions(idle_before, created_before)`, `get_settings`, `save_settings`, `candidates()`, `runs_of(card_id)`. `find_cards` gagne `owner`. `get_card` rend aussi une carte supprimée : le cœur décide.

### `app/kanban/sqlite_store.py`

```python
def open_board(database: str | Path, *, clock: Clock | None = None,
               admin_email: str | None = None) -> Board
```

- `admin_email` est normalisée par `normalize_email`. Absente : adresse de remplacement `admin@kanban.invalid` (domaine réservé, jamais vérifiable). Sert aux tests et au stdio ; `create_app` exige la vraie (question ouverte 2).
- À chaque ouverture d'une base v4 : si l'administrateur n'a pas d'`uid` et que `admin_email` est donnée et différente, son adresse est mise à jour (rattrapage d'une faute de frappe avant la première connexion). Une adresse déjà prise par un autre compte → `SchemaVersionError`-like : refus de démarrer, message sans valeur. Après liaison, `ADMIN_EMAIL` est ignorée.
- Migration, voir « Données ». L'adresse et la date passent en **paramètres SQL**, jamais par mise en forme de chaîne.

### `app/identity/ports.py` (pur)

```python
class IdentityError(Exception):        # jeton invalide, quelle que soit la vérification → 401
class IdentityUnavailable(Exception):  # clés publiques inaccessibles → 503

class IdentityVerifier(Protocol):
    async def verify(self, id_token: str) -> VerifiedIdentity: ...
```

Messages fixes : « Jeton d'identité invalide. », « Vérification d'identité indisponible. ». Aucune cause précise côté client ; la cause va au journal en niveau `INFO`, sans le jeton.

### `app/identity/firebase.py`

```python
@dataclass(frozen=True)
class KeysResponse:
    body: bytes
    cache_control: str | None

KeysFetcher = Callable[[], Awaitable[KeysResponse]]    # lève IdentityUnavailable

async def fetch_google_keys() -> KeysResponse          # httpx.AsyncClient, timeout 5 s, follow_redirects=False,
                                                        # trust_env=False, corps ≤ 64 Kio, statut 200 exigé
def load_firebase_project_id(env: Mapping[str, str]) -> str   # ^[a-z0-9-]{4,30}$ ; sinon erreur de configuration

class FirebaseVerifier:
    def __init__(self, project_id: str, *, fetch_keys: KeysFetcher = fetch_google_keys,
                 clock: Clock | None = None) -> None
    async def verify(self, id_token: str) -> VerifiedIdentity
```

`verify`, dans cet ordre :
1. Type `str`, 1 à 8 192 caractères → sinon `IdentityError`.
2. En-tête non vérifié (`jwt.get_unverified_header`) : `alg == "RS256"` exactement, `kid` chaîne non vide → sinon `IdentityError`.
3. Clés : cache valide → clé du `kid`. `kid` inconnu → un nouveau téléchargement au plus toutes les 60 s (verrou `asyncio.Lock`), puis `IdentityError` s'il reste inconnu. Aucun cache valide et téléchargement en échec → `IdentityUnavailable`. Cache expiré : jamais réutilisé.
4. Téléchargement : objet JSON `kid` → PEM ; chaque certificat lu par `cryptography.x509.load_pem_x509_certificate`, clé publique RSA exigée (sinon ignorée). Aucune clé lisible → `IdentityUnavailable`. Durée du cache : `max-age` de `Cache-Control`, bornée à [60 s, 24 h] ; absente : 1 h.
5. `jwt.decode(token, key, algorithms=["RS256"], audience=project_id, issuer=f"https://securetoken.google.com/{project_id}", options={"verify_exp": False, "verify_iat": False, "verify_nbf": False, "require": ["exp", "iat", "aud", "iss", "sub", "auth_time"]})`. Les dates se vérifient ensuite avec l'horloge injectée (testable) : `exp > now` ; `iat ≤ now + 60 s` ; `auth_time ≤ now + 60 s` ; chacune entier, booléen refusé.
6. `sub` : chaîne de 1 à 128 caractères. `email` : chaîne non vide. `email_verified` : `True` ou `False` exactement (autre type → `IdentityError`). Rend `VerifiedIdentity` ; le cœur refuse ensuite l'adresse non vérifiée.

Toute exception de PyJWT devient `IdentityError`. Le jeton n'est jamais journalisé.

### `app/web/session.py`

```python
COOKIE_NAME: Final = "__Host-session"
COOKIE_MAX_AGE: Final = 30 * 24 * 3600

class SessionGuard:
    def __init__(self, app: ASGIApp, accounts: Accounts, *, domain: str) -> None
def account_of(scope: Scope) -> Account | None
def session_cookie(secret: str) -> str      # valeur de Set-Cookie
def cleared_cookie() -> str                 # Max-Age=0, valeur vide, mêmes attributs
```

`SessionGuard`, pour tout `/api/*`, dans cet ordre :
1. `lifespan` passe ; `websocket` fermé (1008) ; autre type ignoré.
2. Méthode `POST`, `PATCH` ou `DELETE` : un seul en-tête `Origin`, égal à `https://<DOMAIN>` exactement → sinon 403 `forbidden`, sans lire le corps. `DOMAIN` vide : toute écriture est refusée.
3. `POST /api/session` : passe sans cookie.
4. Sinon : un seul cookie `__Host-session` ; `accounts.session_account(secret)` ; `None` → 401 `unauthenticated`. L'en-tête `Authorization` n'est jamais lu (critère 9).
5. Le compte est déposé dans le scope (`account_of`).

Cookie : `__Host-session=<secret>; HttpOnly; Secure; SameSite=Strict; Path=/; Max-Age=2592000`, sans `Domain`.

### `app/web/api.py`

```python
def create_api(board: Board, files: CardFiles, verifier: IdentityVerifier, *, domain: str,
               pause_of: Callable[[BillingSource], datetime | None]) -> ASGIApp
```

Application Starlette montée sous `/api` par `create_app`, enveloppée par `SessionGuard`. L'adaptateur traduit HTTP et cœur, sans règle métier.

| Route | Appel | Réponse |
|-------|-------|---------|
| `POST /api/session` `{id_token}` | `verifier.verify`, puis secret `secrets.token_urlsafe(32)`, puis `accounts.sign_in` | 200 `{email, role}` + `Set-Cookie` ; un cookie reçu est ignoré (jamais adopté) |
| `DELETE /api/session` | `accounts.sign_out` | 204 + cookie effacé |
| `GET /api/me` | compte de la session | `{email, role}` |
| `GET /api/meta` | `meta()` | listes et bornes |
| `GET /api/cards?status=&role=` | `board.list_cards("user", owner=…)` | `{cards: [...]}` |
| `GET /api/cards/{id}` | `get_card` + `list_runs` | carte, `comments`, `runs`, `total_cost_usd` |
| `POST /api/cards` | `create_card` | 201, carte |
| `PATCH /api/cards/{id}` | `update_card` (corps = `changes`) | carte |
| `POST /api/cards/{id}/move` `{status}` | `move_card` | carte |
| `POST /api/cards/{id}/comments` `{body}` | `add_comment("user", …)` | 201, commentaire |
| `DELETE /api/cards/{id}` | `delete_card`, puis `files.remove` | 204 |
| `GET /api/cards/{id}/deliverable` | `serve_deliverable(owner=…)` | pièce jointe `nosniff`, `no-store` ; 404 JSON sinon |
| `GET /api/schedule` | `accounts.spending` + `pause_of(source)` | `{spent_usd, daily_budget_usd, source, paused_until}` |
| `GET /api/admin/users` | `list_accounts` | `{users: [...]}` (sans `uid`) |
| `PATCH /api/admin/users/{id}` `{status?, daily_budget_usd?}` | `update_account` | compte |
| `GET /api/admin/invitations` | `list_invitations` | `{invitations: [...]}` |
| `POST /api/admin/invitations` `{email}` | `invite` | 201, invitation |
| `DELETE /api/admin/invitations/{id}` | `revoke_invitation` | 204 |
| `GET`, `PATCH /api/admin/settings` `{api_key_daily_budget_usd}` | `settings`, `update_settings` | réglages |

Règles de forme (HTTP, pas métier) :
- Corps JSON objet obligatoire sur les écritures qui en ont un ; JSON invalide ou non objet → 422 `invalid_input`. Corps de plus de 256 Kio → 413 `payload_too_large`.
- Chaque route a sa liste fermée de clés (`move` : `status` ; `comments` : `body` ; `session` : `id_token` ; `invitations` : `email`) ; toute autre clé → 422. Les clés `author`, `owner_id`, `actor`, `user_id` sont refusées à toute route, avant le cœur, avec un message qui les nomme (critère 29). `POST /api/cards` et `PATCH` passent le corps au cœur (`extra="forbid"`), après ce refus.
- Identifiants de chemin : `{id:int}` ; hors bornes → 404 par le cœur.
- Toute réponse JSON porte `Cache-Control: no-store` et `X-Content-Type-Options: nosniff`. Aucun en-tête CORS.
- Les appels au cœur sont synchrones (SQLite local), comme dans l'adaptateur MCP.

Contrat d'erreurs (`{"error": <code>, "detail": <message>}`) :

| Cas | HTTP | `error` |
|-----|------|---------|
| `CardNotFound`, `AccountNotFound`, `InvitationNotFound`, route inconnue avec session | 404 | `not_found` |
| `InvalidInput`, `EditRefused`, champ d'identité, JSON invalide | 422 | `invalid_input` / `edit_refused` |
| `TransitionRefused`, `CardLocked`, `CardFailed`, `AccountConflict` | 409 | `transition_refused` / `card_locked` / `card_failed` / `conflict` |
| `ActorNotAllowed`, `Origin` refusée, `AdminOnly` | 403 | `actor_not_allowed` / `forbidden` / `admin_only` |
| `AccessDenied` | 403 | `access_denied` |
| session absente ou expirée, `IdentityError`, `IdentityRefused` | 401 | `unauthenticated` |
| `IdentityUnavailable` | 503 | `identity_unavailable` |
| corps trop gros | 413 | `payload_too_large` |
| méthode non prévue | 405 | `method_not_allowed` |
| toute autre exception | 500 | `internal_error`, `detail` générique ; `logger.exception` niveau `ERROR` |

Le `detail` d'une erreur du cœur est son message (borné par le cœur). Pour 401, 403 `access_denied`, 503 et 500, il est fixe.

### `app/kanban/mcp_server.py` et `app/kanban/http_app.py`

```python
def build_server(board: Board, actor_of: Callable[[Context], str], *, owner: int) -> MCPServer
def create_server(env: Mapping[str, str]) -> MCPServer       # ADMIN_EMAIL facultatif ; owner = board.accounts.admin().id
def create_kanban_app(env: Mapping[str, str], clock: Clock | None = None) -> Starlette
```

- Les six outils restent les mêmes, sans paramètre d'auteur ni de propriétaire. Chaque outil passe `owner=owner`.
- La description de `create_card` dit que `subject`, `goal`, `audience` et `depth` sont facultatifs (08).
- `create_kanban_app` lit `ADMIN_EMAIL` (facultatif ici, exigé par `create_app`) ; au démarrage : `recover_interrupted_runs` puis `accounts.purge_expired_sessions()`.

### `app/orchestrator/deliverable_http.py`

```python
def serve_deliverable(board: Board, files: CardFiles, card_id: int, *, owner: int) -> Response | None
def deliverable_app(board: Board, files: CardFiles, *, owner: int) -> ASGIApp
```

`serve_deliverable` porte le code actuel de `_serve` (`O_NOFOLLOW`, `fstat`, flux depuis le descripteur, en-têtes). `None` = carte ou livrable absent ; chaque route compose son propre 404 (`{"detail": …}` pour la route Bearer, inchangée ; `{"error": "not_found", …}` pour `/api`).

### `app/orchestrator/ports.py`

```python
@dataclass(frozen=True)
class AgentRequest:
    kind: Stage
    ...  # champs inchangés
    billing_source: BillingSource  # obligatoire, sans défaut, placé avant `images`
    images: tuple[bytes, ...] = ()


class CardFiles(Protocol):  # méthode ajoutée
    def remove(self, card_id: int) -> None:
        """Efface le dossier de la carte s'il existe ; ne suit aucun lien ; absent : rien."""
```

### `app/orchestrator/profiles.py`

```python
@dataclass(frozen=True)
class BillingCredentials:
    subscription_token: str = field(repr=False)   # CLAUDE_CODE_OAUTH_TOKEN, "" si absent
    api_key: str = field(repr=False)              # ANTHROPIC_API_KEY, "" si absente

def load_credentials(env: Mapping[str, str]) -> BillingCredentials
```

`load_limits` : défaut de `DAILY_BUDGET_USD` à 8 (10).

### `app/orchestrator/sdk_runner.py`

```python
def build_options(request: AgentRequest, *, credentials: BillingCredentials) -> ClaudeAgentOptions
class SdkRunner:
    def __init__(self, *, credentials: BillingCredentials,
                 query: Callable[..., AsyncIterator[Any]] = claude_agent_sdk.query) -> None
```

`env` de `build_options`, toujours ces quatre clés :

| Source | `CLAUDE_CODE_OAUTH_TOKEN` | `ANTHROPIC_API_KEY` | `ANTHROPIC_AUTH_TOKEN` | `KANBAN_TOKEN_USER` |
|--------|---------------------------|---------------------|------------------------|---------------------|
| `subscription` | jeton | `""` | `""` | `""` |
| `api_key` | `""` | clé | `""` | `""` |

Le SDK fusionne `options.env` par-dessus l'environnement du processus : la chaîne vide masque la valeur du serveur. `SdkRunner.run` lève `MissingCredential` (exception privée, donc plantage : Échec `error`, cause fixe) si la valeur de la source choisie est vide. L'orchestrateur ne lance pourtant jamais une carte `api_key` sans clé (10) : c'est une défense en profondeur.

### `app/orchestrator/reconciler.py`

```python
class Orchestrator:
    def __init__(self, board, runner, files, *, prompts, limits, clock=None, profiles=PROFILES,
                 api_key_available: bool = False) -> None
    async def reconcile_once(self) -> None
    def pause_until(self, source: BillingSource) -> datetime | None   # None si aucune pause en cours
```

`reconcile_once`, après les annulations et le contrôle de concurrence, parcourt `view.candidates` dans l'ordre. Pour chaque candidate :

| Ordre | Condition | Effet |
|-------|-----------|-------|
| 1 | `owner_status == "disabled"` | passe à la suivante, **sans commentaire** |
| 2 | `source = billing_source(owner_role)` en pause (`now < pause[source]`) | passe, sans commentaire (celui de la pause existe déjà) |
| 3 | `source == "api_key"` et `not api_key_available` | passe ; commentaire unique « Aucune clé API n'est configurée : la carte attend. L'abonnement n'est jamais utilisé pour la carte d'un proche. » |
| 4 | `spent_usd + budget > DAILY_BUDGET_USD` | passe ; commentaire unique du jour « Budget du jour atteint (… $ engagés sur … $) : la carte repartira après minuit UTC. » (texte actuel) |
| 5 | `owner_spent_usd + budget > owner_daily_budget_usd` | passe ; commentaire unique du jour « Plafond personnel du jour atteint (… sur … $) : la carte repartira après minuit UTC. » |
| 6 | `source == "api_key"` et `api_key_spent_usd + budget > api_key_daily_budget_usd` | passe ; commentaire unique du jour « Plafond du jour de la clé API atteint (… sur … $) : la carte repartira après minuit UTC. » |
| — | sinon | `start_run`, puis `_execute` avec `billing_source=source` ; fin du passage (au plus un lancement par passage) |

- `budget` se calcule comme aujourd'hui (profil, limites, budget de la carte).
- Comparaisons avec la même tolérance `1e-9` qu'aujourd'hui ; l'égalité au plafond lance (test existant).
- Les commentaires sont signés par l'acteur du profil de la phase, comme aujourd'hui. Déduplication en mémoire : clé `(carte, cause, jour UTC)` ; la clé absente n'a pas de jour (un seul commentaire tant que le processus vit).
- Pause : `_pause_until: dict[BillingSource, datetime]`. `rate_limited` pose la pause de la source de l'exécution. Commentaire : « Limite d'usage de l'abonnement atteinte : reprise vers HH:MM UTC. » (texte actuel) ou « Limite d'usage de la clé API atteinte : reprise vers HH:MM UTC. ». Plafond de 24 h inchangé.
- `get_card` et `add_comment` de l'orchestrateur passent `owner=card.owner_id` (05).

### `app/orchestrator/card_files.py`

`LocalCardFiles.remove(card_id)` : chemin `root/<int(card_id)>` ; lien ou fichier à la place du dossier → `unlink` du lien seul ; dossier → `shutil.rmtree` (qui ne suit pas les liens internes) ; absent → rien. `OSError` remonte à l'appelant.

`DELETE /api/cards/{id}` : `delete_card` (transaction), puis `files.remove`. Une `OSError` au retrait est journalisée en `ERROR` ; la réponse reste 204 (la carte est déjà supprimée) ; voir question ouverte 9.

### `app/orchestrator/prompts.py`

`user_message` n'écrit une ligne `nom: valeur` que pour un paramètre non `None`. Les fichiers `triage.md`, `report/definition_of_ready.md` et `report/role.md` disent : sans sujet, le déduire du titre et de la description ; le tri demande des précisions si l'essentiel manque.

### `app/server.py`

```python
def create_app(env: Mapping[str, str] | None = None, *, runner: AgentRunner | None = None,
               clock: Clock | None = None, verifier: IdentityVerifier | None = None) -> Starlette
```

- Lit une fois : jetons, limites, prompts, `ADMIN_EMAIL` (obligatoire, normalisée), `FIREBASE_PROJECT_ID` (obligatoire, `load_firebase_project_id`), `BillingCredentials`. Une variable manquante ou invalide → refus de démarrer ; le message nomme la variable, jamais une valeur (critère 34). `ANTHROPIC_API_KEY` reste facultative.
- `verifier=None` → `FirebaseVerifier(project_id, clock=clock)`. `runner=None` → `SdkRunner(credentials=...)`.
- `Orchestrator(..., api_key_available=bool(credentials.api_key))`.
- Routes : `/health`, `Mount("/api", SessionGuard(create_api(...)))`, `/mcp`, `/cards/{id}/deliverable` (Bearer, `owner` = administrateur), puis 404.
- `pause_of = orchestrator.pause_until`.

## Squelettes

Fichiers que le développeur peut modifier comme squelettes à l'étape tests. `app/identity/*` et `app/web/*` sont **créés à l'étape code du ticket 01** (avec leurs contrats) ; ils figurent ici pour les étapes tests des tickets 02 à 11. `accounts.py` naît au ticket 00 (squelette admis à son étape tests).

`model.py` n'est pas listé : un squelette refuse les champs, et les changements de `model.py` sont des champs. Conséquence : un test rouge qui lit un champ nouveau (`owner_id`, `billing_source`…) doit échouer sur une assertion (par exemple `assert "owner_id" in card` sur une sortie JSON, ou `assert hasattr(...)`), jamais sur `AttributeError` ou `KeyError` (F-015). Les signatures existantes qui changent (`open_board`, `build_options`, `create_app`, `deliverable_app`, `build_server`, `SdkRunner`) changent à l'étape code ; les tests rouges passent par l'entrée existante ou par une méthode squelette nouvelle.

```factory-skeleton
app/kanban/errors.py
app/kanban/accounts.py
app/kanban/board.py
app/kanban/sqlite_store.py
app/identity/ports.py
app/identity/firebase.py
app/web/session.py
app/web/api.py
app/orchestrator/ports.py
app/orchestrator/profiles.py
app/orchestrator/card_files.py
app/orchestrator/deliverable_http.py
app/orchestrator/reconciler.py
app/orchestrator/sdk_runner.py
```

## Seams

- **Seam 1 — `create_app(env, runner=FakeRunner, clock=FakeClock, verifier=FakeVerifier)`** avec `TestClient(app, base_url="https://<DOMAIN>")`. `FakeVerifier` (dans `tests/api_fakes.py`) associe un jeton de test à une `VerifiedIdentity`, ou lève `IdentityError` / `IdentityUnavailable`. Aide `sign_in(client, token)` qui envoie `Origin: https://<DOMAIN>`. Tickets 00, 03, 04, 06, 07, 11. Entrée exposée (F-014) de tous les refus du cœur sur les comptes et les cartes.
  - Sessions (03) : cookie et ses attributs (lus dans `Set-Cookie`) ; empreinte seule (lecture de la table `sessions` et recherche du secret dans tout le fichier de base : propriété de stockage, critère 5) ; horloge : 7 j + 1 s sans usage → 401 ; usage chaque jour → 401 après 30 j ; `last_seen_at` réécrit seulement après une heure (lecture de la table, critère 6) ; `DELETE` puis même cookie → 401 ; `Origin` absente, autre, `http://`, sous-domaine, deux en-têtes → 403 sans effet, `POST /api/session` compris ; Bearer valide sur `/api` → 401 ; cookie valide sur `/mcp` et `/cards/{id}/deliverable` → 401 (vert d'avance, `factory_green_ok`) ; fixation : un cookie déjà présent au `POST /api/session` n'est pas repris.
  - Comptes (04) : invitation, consommation, refus sans invitation (aucune ligne créée : nombre de lignes de `users` et `sessions` inchangé), compte désactivé → même corps `access_denied` que sans invitation ; même `uid` autre adresse → même compte ; même adresse autre `uid` → refus ; désactivation → toutes les sessions du compte en 401 à la requête suivante ; `member` → 403 sur chaque route `/api/admin` (paramétré) ; plafonds `True`, `-1`, `"1"`, `NaN` (en JSON : `1e999`) → 422.
  - Cartes (06) : deux comptes A et B, **paramétré sur chaque action** (lire, modifier, déplacer, commenter, supprimer, télécharger, lister les exécutions) → 404 avec un corps égal à celui d'un identifiant inexistant ; cas A = administrateur, B = proche, et l'inverse, et deux proches. Champs `author`, `owner_id`, `actor`, `user_id` → 422 ; commentaire signé `user`. `GET /api/meta` égal aux littéraux et bornes lus dans le code (F-018). Exception imprévue (faux `files` qui lève) → 500 générique et trace `ERROR` (`caplog`).
  - Suppression (07) : carte absente de `GET /api/cards` et de `list_cards` MCP ; `get_card` refusé ; dossier absent ; exécutions en base ; la dépense du jour ne baisse pas ; suppression pendant une exécution (faux runner bloquant) → 409, carte et dossier intacts.
  - Configuration (00) : sans `ADMIN_EMAIL`, sans `FIREBASE_PROJECT_ID` → refus de démarrer, message qui nomme la variable sans valeur ; sans `ANTHROPIC_API_KEY` → démarre.
- **Seam 2 — `Orchestrator.reconcile_once()` + `wait_idle()`** sur un vrai tableau (`make_env`). Le proche est créé par le cœur : `board.accounts.invite(admin_id, "proche@example.org")` puis `sign_in(VerifiedIdentity(...), "secret")`. On observe : `AgentRequest.billing_source` reçues, cartes lancées, commentaires (auteur, texte, nombre), statut et badge. Tickets 09, 10, 11.
  - 09 : carte de l'administrateur → `subscription` ; carte d'un proche → `api_key` ; propriétaire désactivé → pas de lancement, aucun commentaire ; une carte suivante d'un autre compte part.
  - 10 : clé absente → carte d'un proche « En cours », sans Échec, un seul commentaire après plusieurs passages, jamais de requête `subscription` pour elle ; plafond personnel (1 $) et plafond de la clé API (5 $) avec l'horloge : pas de lancement, un commentaire, reprise après minuit UTC ; **critère 22** : carte bloquée d'`id` plus petit (chaque cause, paramétré) et carte éligible d'un autre compte : la seconde part au même passage ; plafond changé par `update_settings` / `update_account` entre deux passages → appliqué au passage suivant.
  - 11 : `rate_limited` sur une exécution `subscription` → une carte d'un proche démarre pendant la pause, une autre carte de l'administrateur non ; l'inverse pour `api_key` ; `pause_until` rend l'heure de reprise puis `None` après.
- **Seam 3 — `build_options(request, credentials=...)`** : les quatre clés de `env` pour chaque source ; jamais les deux valeurs non vides ensemble ; valeurs lues dans `options.env` produit par le code (F-018). `SdkRunner(credentials=…, query=faux)` : source `api_key` avec clé vide → plantage sans appel au faux `query`. Ticket 09.
- **Seam 4 — `/mcp` par `create_app` (Bearer) et `create_server` (stdio)** : base préparée par `open_board(fichier, admin_email=…)` (proche et cartes créés par le cœur), fermée, puis serveur démarré. `list_cards` sans carte du proche ; `get_card` d'une carte du proche → même message qu'une carte inexistante ; `create_card` → carte de l'administrateur (lue ensuite par `open_board`) ; six outils exactement. Tickets 05, 08.
- **Seam 5 — `open_board(fichier, admin_email=…)`** sur une base créée par le test au SQL v1, v2 ou v3 (copié dans le test) avec des lignes en SQL brut : `user_version == 4`, une seule ligne `admin` à l'adresse normalisée, `uid` vide, plafond 3 ; toutes les cartes à son `owner_id` (lu par `board.list_cards(owner=…)` et par SQL) ; commentaires et exécutions intacts ; `settings` à 5 ; `foreign_key_check` vide ; version 5 → `SchemaVersionError` sans changement ; échec au milieu (adresse invalide) → base inchangée (transaction). Adresse avec apostrophe (`o'neil@example.org`) migrée telle quelle (SQL paramétré). Ticket 00.
- **Seam 6 — `FirebaseVerifier(project_id, fetch_keys=faux, clock=FakeClock)`** : clés RSA générées par `cryptography`, jetons signés par PyJWT dans le test. Un cas par vérification : signature d'une autre clé, `kid` inconnu (un seul nouveau téléchargement), `alg` `HS256` signé avec le PEM public, `alg` `none`, `RS512`, `aud` et `iss` d'un autre projet, `exp` passé, `iat` et `auth_time` futurs de plus de 60 s, `sub` vide ou de 129 caractères, `email_verified` absent ou `"true"`, jeton de 8 193 caractères ; téléchargement en échec sans cache → `IdentityUnavailable` ; cache expiré puis échec → `IdentityUnavailable` ; `max-age` respecté (horloge) ; certificat non RSA ignoré. Ticket 02.
- **Seam 7 — fichiers du dépôt** (`tomllib`, texte) : dépendances déclarées, contrats présents, listes de `.env.example` et `deploy.yml`. Ticket 01.

Tests verts d'avance attendus (`factory_green_ok`, F-010) : cookie valide sur `/mcp` et sur la route Bearer (01 et 03 : ces routes ignorent déjà les cookies) ; six outils MCP inchangés (05) ; égalité au plafond (10) ; démarrage sans `ANTHROPIC_API_KEY` (00).

Mutations à rejouer (F-016), au moins : retirer le contrôle d'`Origin` ; retirer `SESSION_MAX` ou `SESSION_IDLE` ; stocker le secret au lieu de l'empreinte ; retirer la comparaison du propriétaire dans `_owned` ; inverser `billing_source` ; retirer la clé vide de l'autre source dans `build_options` ; accepter `algorithms=["RS256", "HS256"]` ; retirer le contrôle `email_verified` ; retirer la suppression des sessions à la désactivation ; `return` au lieu de `continue` sur une candidate bloquée (critère 22) ; une seule pause pour les deux sources.

Cas limites à couvrir :
- Comptes : adresse `  Proche@Example.ORG ` invitée puis connexion avec `proche@example.org` ; inviter l'adresse de l'administrateur → 409 ; retirer puis réinviter ; deux connexions simultanées de la même invitation (la seconde ouvre le même compte par l'`uid`) ; administrateur désactivé par lui-même → 409 ; `PATCH` avec `role` → 422 ; plafond 0 → accepté, plus aucune exécution.
- Sessions : cookie de 101 caractères ; deux cookies `__Host-session` → 401 ; session expirée supprimée à la lecture (ligne absente ensuite) ; purge au démarrage.
- Cartes : `GET /api/cards/99999999999999999999` → 404 ; `status` hors liste en filtre → 422 ; `PATCH` d'une carte supprimée → 404.
- File : seule candidate bloquée → aucun lancement, aucune boucle ; deux cartes du même proche au plafond → deux commentaires (un par carte) ; carte supprimée entre `schedule` et `start_run` → refus journalisé, rien d'autre.

## Données

**Schéma SQLite v4** (`user_version = 4`). `comments` et `runs` inchangées.

```sql
CREATE TABLE users (
  id               INTEGER PRIMARY KEY,
  uid              TEXT UNIQUE CHECK (uid IS NULL OR length(uid) BETWEEN 1 AND 128),
  email            TEXT NOT NULL UNIQUE,
  role             TEXT NOT NULL CHECK (role IN ('admin','member')),
  status           TEXT NOT NULL CHECK (status IN ('active','disabled')),
  daily_budget_usd REAL NOT NULL CHECK (daily_budget_usd >= 0),
  created_at       TEXT NOT NULL,
  last_login_at    TEXT
);
CREATE UNIQUE INDEX one_admin ON users(role) WHERE role = 'admin';

CREATE TABLE invitations (
  id          INTEGER PRIMARY KEY,
  email       TEXT NOT NULL UNIQUE,
  invited_by  INTEGER NOT NULL REFERENCES users(id),
  created_at  TEXT NOT NULL,
  consumed_at TEXT
);

CREATE TABLE sessions (
  token_sha256 TEXT PRIMARY KEY CHECK (length(token_sha256) = 64),
  user_id      INTEGER NOT NULL REFERENCES users(id),
  created_at   TEXT NOT NULL,
  last_seen_at TEXT NOT NULL
);
CREATE INDEX sessions_by_user ON sessions(user_id);

CREATE TABLE settings (
  id                       INTEGER PRIMARY KEY CHECK (id = 1),
  api_key_daily_budget_usd REAL NOT NULL CHECK (api_key_daily_budget_usd >= 0)
);

CREATE TABLE cards (
  ... colonnes de la v3 ...,
  owner_id    INTEGER NOT NULL REFERENCES users(id),
  deleted_at  TEXT,
  CHECK ((failed = 1) = (failure_reason IS NOT NULL)),
  CHECK ((status = 'in_progress') = (stage IS NOT NULL))
);
CREATE INDEX cards_by_owner ON cards(owner_id, id);
```

**Migration** (dans `_migrate`, sous le même verrou et la même transaction qu'aujourd'hui) :
- `foreign_keys = OFF` hors transaction ; `BEGIN IMMEDIATE` ; version relue sous verrou.
- v1 : script v1 → v3 existant, puis v3 → v4. v2 : script v2 → v3 existant, puis v3 → v4. v3 : v3 → v4. Tout dans **la même** transaction.
- v3 → v4 : créer `users` ; insérer l'administrateur (`?` : adresse normalisée, `?` : date de l'horloge ; `admin`, `active`, 3.0) ; créer `invitations`, `sessions`, `settings` ; insérer `settings (1, 5.0)` ; créer `cards_v4` ; copier toutes les colonnes avec `owner_id = (SELECT id FROM users WHERE role = 'admin')` et `deleted_at = NULL` ; `DROP TABLE cards` ; renommer ; index.
- `foreign_key_check` vide, sinon `ROLLBACK` ; `user_version = 4` ; `COMMIT` ; `foreign_keys = ON`.
- v0 sans table : schéma v4 complet, administrateur et réglages. v0 avec tables : `SchemaVersionError` (inchangé). Plus de 4 : `SchemaVersionError`.

**Dépenses** (requêtes paramétrées) :
- par compte : `SUM(CASE WHEN r.status = 'running' THEN COALESCE(r.budget_usd, 0) ELSE COALESCE(r.cost_usd, 0) END)` sur `runs r JOIN cards c ON c.id = r.card_id`, `r.started_at >= ?`, groupé par `c.owner_id`, **sans filtre sur `deleted_at`** ;
- clé API : même somme, jointure avec `users u ON u.id = c.owner_id AND u.role = 'member'` ;
- absolue : `spent_since` inchangée.
Le rôle d'un compte ne change jamais dans cette fonctionnalité : la jointure par rôle est exacte.

**Cookie** : `__Host-session`, 43 caractères (`token_urlsafe(32)`), `HttpOnly; Secure; SameSite=Strict; Path=/; Max-Age=2592000`.

**Configuration** (`.env`) :
- nouvelles : `ADMIN_EMAIL` (obligatoire, variable GitHub), `FIREBASE_PROJECT_ID` (obligatoire, variable GitHub, non secrète) ;
- `ANTHROPIC_API_KEY` (facultative, secret GitHub) et `CLAUDE_CODE_OAUTH_TOKEN` : **les deux** peuvent être remplies ; le commentaire « ANTHROPIC_API_KEY est prioritaire : n'en remplis qu'un des deux » disparaît ;
- `DAILY_BUDGET_USD` : défaut 8 (filet absolu) ;
- plafonds réglables en base : 3 $ (administrateur), 1 $ (chaque proche, à la création), 5 $ (clé API).

## Contrats d'import (ticket 01, `Kind: tooling`)

Ajouts à `[tool.importlinter]` :
- « Le coeur du Kanban est pur » : `app.kanban.accounts` rejoint les `source_modules` ; `forbidden_modules` gagne `app.kanban.http_app`, `app.web`, `app.identity.firebase`, `jwt`, `httpx`, `cryptography`. `hashlib` reste permis.
- Nouveau « Le tableau ignore le web et l identite » : source `app.kanban` ; interdits `app.web`, `app.identity`.
- Nouveau « Le port d identite est pur » : source `app.identity.ports` ; interdits `sqlite3`, `os`, `subprocess`, `socket`, `starlette`, `mcp`, `claude_agent_sdk`, `jwt`, `httpx`, `cryptography`, `app.identity.firebase`, `app.kanban.sqlite_store`.
- Nouveau « Seul l adaptateur Firebase importe JWT et le client HTTP » : sources `app.kanban`, `app.orchestrator`, `app.web`, `app.identity.ports`, `app.server` ; interdits `jwt`, `httpx`, `cryptography`.
- Nouveau « L adaptateur Firebase est isole » : source `app.identity.firebase` ; interdits `app.kanban.board`, `app.kanban.accounts`, `app.kanban.sqlite_store`, `app.kanban.mcp_server`, `app.web`, `app.orchestrator`, `starlette`, `mcp`, `claude_agent_sdk`. Il n'importe que `app.kanban.model` (pour `VerifiedIdentity`) et `app.identity.ports`.
- Nouveau « L adaptateur web n importe ni MCP ni le SDK » : source `app.web` ; interdits `mcp`, `claude_agent_sdk`, `app.kanban.mcp_server`, `app.kanban.http_app`, `app.kanban.sqlite_store`, `app.identity.firebase`, `app.orchestrator.sdk_runner`, `app.orchestrator.reconciler`. Le tableau, le vérificateur et `pause_of` lui sont injectés.
- « Le noyau de l orchestrateur est pur » : interdits `app.web`, `app.identity.firebase`, `jwt`, `httpx`.
- « Seul l adaptateur SDK importe le SDK » : `app.web` et `app.identity` rejoignent les `source_modules`. Le contrat garde `forbidden_modules == ["claude_agent_sdk"]` (test de couverture de durcissement-4).
- « Seul le dessin des graphiques importe matplotlib » : `app.web`, `app.identity` ajoutés.
- « La racine de composition est au sommet » : `app.web`, `app.identity` ajoutés aux sources.

Dépendances : `pyjwt[crypto]` et `httpx` dans `[project].dependencies` et dans `requirements.txt`, avec des bornes compatibles avec `uv.lock` (`pyjwt[crypto]>=2.10,<3`, `httpx>=0.28,<1`) ; `uv lock` régénère le verrou. `tests/test_deploy.py` vérifie leur présence.

## Menaces

Modèle de menaces de la fonctionnalité (skill security-threat-model). Il complète l'étape 3 (M1 à M16), durcissement-4 (D1 à D12) et l'étape 4 (R1 à R17), dont les frontières F1 à F10 restent.

**Actifs ajoutés** : sessions (valent un mot de passe) ; identité des comptes (`uid`, adresse) ; isolation des cartes entre comptes ; rôle administrateur ; conformité de l'abonnement (jamais pour un proche) ; budgets par personne et de la clé API ; `ANTHROPIC_API_KEY` désormais utilisée.

**Frontières nouvelles ou élargies** :
- F11 : navigateur (Internet) → `/api` (cookie) ;
- F12 : jeton d'identité tiers (Firebase) → serveur ; serveur → Google (téléchargement des clés) ;
- F13 : compte proche (semi-fiable) → cœur (isolation) → orchestrateur → facturation ;
- F14 : administrateur → comptes et réglages ;
- F15 : configuration (`ADMIN_EMAIL`, deux secrets Anthropic) → serveur et processus de l'agent ;
- F6 élargie : migration v3 → v4 de la base de production.

| # | Menace | Frontière | Protection | Test |
|---|--------|-----------|------------|------|
| C1 | **Jeton Firebase forgé** : signature d'une autre clé, `alg: none`, confusion `HS256` signée avec la clé publique, `kid` inventé | F12 | `alg == "RS256"` vérifié dans l'en-tête puis `algorithms=["RS256"]` ; clé choisie par `kid` dans les certificats de Google seulement ; clé RSA exigée | Seam 6 (un cas chacun) ; seam 1 (faux vérificateur qui lève → 401) ; critère 2 |
| C2 | **Jeton rejoué ou périmé** | F12 | `exp` futur, `iat` et `auth_time` passés (60 s de tolérance) ; le jeton ne sert qu'au `POST /api/session`, en TLS ; il n'ouvre ensuite qu'une session serveur ; rejeu d'un jeton volé et encore valide : risque accepté | Seam 6 (critère 2) |
| C3 | **Jeton d'un autre projet Firebase** | F12 | `aud` = `FIREBASE_PROJECT_ID` et `iss` exacts ; identifiant de projet validé au démarrage | Seam 6 |
| C4 | **Confusion d'adresse : adresse non vérifiée** (compte Firebase créé avec l'adresse d'un invité ou de l'administrateur) | F12, F13 | `email_verified` exigé dans le cœur avant toute règle (`IdentityRefused`, 401, rien d'écrit) ; l'adaptateur exige un booléen exact | Seam 1, seam 6 (critères 2, 20) |
| C5 | **Confusion d'adresse : changement ou réattribution d'adresse** | F12, F13 | Après la première connexion, l'`uid` fait foi ; même adresse avec un autre `uid` → `AccessDenied` ; l'adresse enregistrée ne change pas | Seam 1 (critère 4) |
| C6 | **Inconnu avec un compte Firebase** | F11, F13 | Invitation exigée par le serveur ; refus dans une transaction sans écriture ; inscriptions publiques fermées côté Firebase si possible, sans s'y fier | Seam 1 (critère 3 : aucune ligne créée) |
| C7 | **Énumération des comptes** (invité, désactivé, inconnu) | F11 | Même `access_denied` et même `detail` fixe pour tous les refus de connexion | Seam 1 (corps identiques) |
| C8 | **Vol de session** (XSS du futur front, base copiée, cookie volé) | F11 | Cookie `HttpOnly` ; base : empreinte SHA-256 seule ; expiration 7 j / 30 j ; désactivation qui coupe tout ; déconnexion qui supprime la ligne ; 256 bits d'aléa | Seam 1 (critères 4, 5, 6, 7, 12) |
| C9 | **Fixation de session** | F11 | Préfixe `__Host-` (ni `Domain`, ni sous-domaine) ; secret tiré par le serveur à chaque connexion ; un cookie reçu n'est jamais adopté ; inconnu → 401 | Seam 1 |
| C10 | **CSRF**, connexion forcée comprise | F11 | `SameSite=Strict` et `Origin` exacte sur toute écriture, `POST /api/session` compris, avant la lecture du corps ; aucun CORS | Seam 1 (critère 8) |
| C11 | **Confusion des modes** : cookie sur `/mcp`, Bearer sur `/api` | F11 | Un seul mode par préfixe ; `SessionGuard` ne lit jamais `Authorization`, `BearerGuard` jamais les cookies | Seam 1 (critère 9) |
| C12 | **Contournement de l'isolation par une route oubliée** | F13 | Isolation dans le cœur : `owner=` obligatoire sur chaque méthode humaine (aucune méthode humaine sans propriétaire), une seule fonction `_owned` ; MCP, stdio, livrable Bearer passent l'administrateur ; orchestrateur sans méthode humaine non scopée | Seam 1 paramétré par action (critère 14), seam 4 (critère 15) |
| C13 | **L'administrateur lit le contenu d'un proche** | F14 | La même isolation s'applique à l'administrateur, par le web et le MCP ; ses routes ne rendent ni carte ni fil | Seams 1, 4 (critères 14, 15) |
| C14 | **Un proche appelle l'administration** (IDOR, escalade de rôle) | F13, F14 | `AdminOnly` dans le cœur, rôle relu en base à chaque appel ; `role` non modifiable (422) ; un seul `admin` (index unique) | Seam 1 (critère 13) |
| C15 | **Identité choisie par le corps** (`owner_id`, `author`…) | F11 | Champs d'identité refusés (422) ; propriétaire et acteur viennent de la session (F-007) | Seam 1 (critère 29) |
| C16 | **L'administrateur s'enferme dehors** | F14 | Refus de se désactiver (409) ; aucun autre compte n'est admin ; le MCP reste ouvert par le jeton | Seam 1 (critère 12) |
| C17 | **Mauvaise source de facturation** (carte d'un proche sur l'abonnement) | F13, F15 | Une seule règle, `billing_source(role)` ; l'orchestrateur ne lance aucune carte `api_key` sans clé ; `build_options` pose les deux variables, la mauvaise à vide, et vide `ANTHROPIC_AUTH_TOKEN` ; `SdkRunner` refuse une source sans valeur ; aucun repli | Seams 2, 3 (critères 18, 19, 20) |
| C18 | **Repli silencieux du CLI sur des identifiants stockés** (`/home/app/.claude`, volume `claude-state`) | F15 | Variables vides explicites ; voir question ouverte 7 (vérifier en production qu'aucun fichier d'identifiants n'existe dans le volume) | Critère 36 (vérification manuelle) |
| C19 | **Dépense hors plafond par un proche** (concurrence, suppression, réglage) | F13 | Contrôle avant chaque lancement : plafond absolu, personnel, clé API ; budget des exécutions en cours compté ; une exécution à la fois ; exécutions des cartes supprimées comptées ; plafonds relus à chaque passage ; plafond absolu hors base ; limite mensuelle dans la console Anthropic | Seam 2 (critères 21, 25), seam 1 (critère 31) |
| C20 | **File bloquée par un proche** (déni de service sur les autres) | F13 | Liste des candidates ; une candidate bloquée passe la main ; pause par source | Seam 2 (critères 22, 23) |
| C21 | **Suppression pendant une exécution**, ou course avec l'orchestrateur | F11, F2 | `delete_card` refuse sous verrou d'exécution, dans une transaction `BEGIN IMMEDIATE` ; `start_run` refuse une carte supprimée ; dossier effacé après le commit, sans suivre de lien | Seam 1 (critères 31, 32), seam 2 (carte supprimée entre deux passages) |
| C22 | **Suppression pour remettre un plafond à zéro** | F13 | Suppression logique ; exécutions gardées et comptées | Seam 1 (critère 31) |
| C23 | **Perte de données ou mauvaise attribution à la migration** | F6 | Une transaction, version relue sous verrou, `foreign_key_check`, refus d'une version future ; toutes les cartes à l'administrateur ; sauvegarde de `/data/kanban.db` avant le déploiement | Seam 5 (critère 16) ; critère 36 |
| C24 | **`ADMIN_EMAIL` fausse ou détournée** : une autre personne prend le rôle admin à la première connexion | F15 | Variable GitHub (administrateurs du dépôt seuls) ; adresse vérifiée exigée ; rattrapage tant que l'administrateur n'est pas lié ; README : se connecter juste après le déploiement. Risque résiduel accepté (une faute de frappe vers une adresse réelle) | Seam 5 (rattrapage), seam 1 (liaison) |
| C25 | **Injection SQL** par une adresse ou `ADMIN_EMAIL` | F11, F15 | SQL paramétré partout, migration comprise ; adresse validée par `normalize_email` | Seam 5 (apostrophe), seam 1 |
| C26 | **Fuite de secret** (jeton Firebase, cookie, clé API, jeton d'abonnement) par un journal, une erreur ou un `repr` | F11, F15 | Jamais journalisés ; erreurs fixes pour 401, 403, 503 et 500 ; `BillingCredentials` sans `repr` des valeurs ; messages de configuration sans valeur | Seam 1 (critères 28, 34), seam 3 (`repr`) |
| C27 | **Déni de service sur `POST /api/session`** (jetons géants, `kid` inconnus en boucle pour forcer des téléchargements) | F11, F12 | Jeton ≤ 8 192 caractères ; corps ≤ 256 Kio ; nouveau téléchargement au plus toutes les 60 s ; délai de 5 s ; pas de limite de débit (hors périmètre, accepté) | Seam 6 (`kid` inconnu deux fois → un seul téléchargement) |
| C28 | **Téléchargement des clés détourné** (redirection, réponse énorme, certificat non RSA, proxy de l'environnement) | F12 | URL HTTPS fixe ; vérification TLS de `httpx` ; `follow_redirects=False`, `trust_env=False` ; corps ≤ 64 Kio ; clé RSA seule | Seam 6 (faux téléchargement) |
| C29 | **L'agent d'un proche lit les fichiers d'une autre carte ou atteint le réseau interne** | F2, F7, F13 | Garde de chemins par carte (inchangée) ; aucun MCP ni jeton pour les agents ; SSRF par DNS : risque connu, désormais déclenchable par un proche (question ouverte 6) | Tests existants (`test_path_guard.py`) |
| C30 | **Compte désactivé qui continue de dépenser** | F14 | Ses cartes ne partent plus (sans commentaire) ; ses sessions sont supprimées ; une exécution déjà en cours va jusqu'au bout (bornée par sa durée et son budget) | Seam 2 (critère 22, cause « désactivé ») |

**Risques acceptés** :
- Un jeton Firebase volé et encore valide (une heure au plus) ouvre une session. Le vol suppose de lire le trafic TLS ou le navigateur.
- Pas de limite de débit sur `/api/session` ni sur la création de cartes : un proche peut remplir la base de cartes, pas dépenser au-delà de ses plafonds.
- Les commentaires d'attente sont dédupliqués en mémoire : après un redémarrage, une carte qui attend peut recevoir un second commentaire.
- L'inactivité se mesure avec `last_seen_at` écrit à l'heure près : une session peut expirer jusqu'à une heure avant 7 jours pleins.
- Les appels SQLite sont synchrones dans les routes asynchrones, comme dans le MCP ; volume faible.
- L'adresse d'un compte n'est pas mise à jour quand elle change chez Firebase (l'`uid` fait foi).
- Sans le front, aucune connexion réelle par navigateur n'est vérifiée en production dans cette fonctionnalité ; la fonctionnalité `interface` la vérifie.

## Décisions (à valider par l'utilisateur)

1. **Bibliothèque JWT** : PyJWT (`pyjwt[crypto]`) et `httpx`, déjà présents par `mcp` ; pas de `firebase-admin`.
2. **Module `accounts` séparé**, exposé par `Board.accounts`, sur le même magasin.
3. **`owner=` obligatoire** sur les méthodes humaines (pas de valeur par défaut), au ticket 05.
4. **Hachage de la session dans le cœur**, tirage du secret dans l'adaptateur web.
5. **Le choix de la carte à lancer reste dans l'orchestrateur** ; `Board.schedule` rend les faits (candidates, dépenses, plafonds), sans décider.
6. **Ordre des tickets** : migration (00) avant l'outillage (01), pour que les contrats citent des modules existants.

## Questions ouvertes

**Toutes tranchées le 2026-11-27.** Les questions 6, 7 et 8 ont été validées par l'élève. Les questions 1 à 5 et 9 à 12 suivent la recommandation, prise par la session principale (choix mineurs).

1. **`owner=` obligatoire ou par défaut ?** L'obligation touche environ 390 appels dans les tests (ajout mécanique au ticket 05). Un défaut « administrateur » éviterait ce travail, mais un oubli dans l'adaptateur web montrerait les cartes de l'administrateur à un proche. *Recommandation* : obligatoire.
2. **`open_board` sans `ADMIN_EMAIL`** (tests, stdio) : quel compte créer ? *Recommandation* : adresse de remplacement `admin@kanban.invalid` ; à chaque démarrage, tant que l'administrateur n'est pas lié, `ADMIN_EMAIL` remplace l'adresse ; refus de démarrer si l'adresse appartient à un autre compte. `create_app` exige toujours `ADMIN_EMAIL`.
3. **Changement d'adresse chez Firebase** (même `uid`) : mettre à jour l'adresse enregistrée ? *Recommandation* : non. L'`uid` fait foi ; `/api/me` montre l'adresse d'invitation. À revoir si un proche le demande.
4. **Code du refus « même adresse, autre `uid` »** (critère 4 ne le fixe pas). *Recommandation* : 403 `access_denied`, le même corps que les autres refus (C7).
5. **Codes hors de la table de la spec** : compte ou invitation inconnus, corps trop gros, méthode non prévue. *Recommandation* : 404 `not_found`, 413 `payload_too_large`, 405 `method_not_allowed`.
6. **SSRF et exfiltration par `WebFetch`** : le risque accepté de l'étape 3 devient déclenchable par un proche. *Recommandation* : poser un pare-feu de sortie du conteneur (hors code) avant d'inviter quelqu'un ; garder les mêmes outils pour tous les comptes. **Tranché le 2026-11-27** : le pare-feu est un ticket `tooling` séparé, hors de `comptes`. Le README (ticket 12) dit « ne pas inviter de proche avant le pare-feu de sortie ».
7. **Identifiants stockés par le CLI** dans le volume `claude-state` : le CLI pourrait s'en servir si les deux variables sont vides. *Recommandation* : ajouter au critère 36 une vérification (aucun `.credentials.json` dans `/home/app/.claude`) ; `build_options` vide aussi `ANTHROPIC_AUTH_TOKEN`. **Tranché le 2026-11-27** : les deux, portés dans la spec (critère 36, section « Orchestrateur et facturation »).
8. **`CLAUDE_CODE_OAUTH_TOKEN` absent** : les cartes de l'administrateur doivent-elles attendre comme celles d'un proche sans clé ? *Recommandation* : non, pas dans cette fonctionnalité. Les tests existants n'ont pas ce jeton ; `SdkRunner` lève alors un plantage (Échec `error`), ce qui signale la configuration. **Tranché le 2026-11-27** : Échec `error`. Le premier test réel en production (critère 36) fait partir une carte de l'administrateur sur l'abonnement, sans clé API posée : un jeton manquant s'y verrait aussitôt.
9. **Retrait du dossier en échec après une suppression réussie** (`OSError`) : 204 ou 500 ? *Recommandation* : 204 et trace `ERROR` ; la carte est supprimée et invisible ; le dossier orphelin ne sert plus.
10. **Plafond absolu atteint** : aujourd'hui, l'orchestrateur s'arrête à la première carte. Avec les candidates, il essaie les suivantes (une carte de tri à 0,05 $ peut encore passer). *Recommandation* : essayer les suivantes, un commentaire par carte bloquée.
11. **Clés de Google expirées et serveur injoignable** : réutiliser le cache périmé ? *Recommandation* : non, 503 (spec). Google change ses clés ; une clé périmée peut avoir été retirée.
12. **Retrait d'une invitation** : supprimer la ligne ou la marquer ? *Recommandation* : supprimer (aucun historique demandé, l'audit est hors périmètre).

## Changements d'architecture

Écarts entre ce plan et le code, notés par le développeur à chaque ticket.

**Ticket 00.**
- `app/kanban/model.py` : `Account`, `AccountRole`, `AccountStatus` ajoutés ; `CardDraft.owner_id` (défaut `0`, car des tests construisent encore `Card` sans propriétaire ; le tableau le pose) et `CardDraft.deleted_at`.
- `app/kanban/errors.py` : `AccountConflict` (adresse d'`ADMIN_EMAIL` prise par un autre compte ; message sans l'adresse).
- `app/kanban/accounts.py` : `normalize_email` (message fixe, sans la valeur reçue) et `Accounts.admin()` ; `Store` importé sous `TYPE_CHECKING` (évite le cycle avec `board`).
- `app/kanban/board.py` : port `Transaction.admin_account()` ; `Board.accounts` ; `create_card` rattache la carte à l'administrateur (provisoire jusqu'au ticket 05).
- `app/kanban/sqlite_store.py` : schéma v4, migrations v1/v2/v3 → v4 en une transaction, `open_board(..., admin_email=)` (adresse normalisée avant tout accès à la base ; adoption de `ADMIN_EMAIL` tant que l'administrateur n'a pas d'`uid`).
- `app/kanban/http_app.py` : passe `ADMIN_EMAIL` (facultatif) à `open_board`.
- `app/server.py` : `ConfigError` ; refus de démarrer sans `ADMIN_EMAIL` ou `FIREBASE_PROJECT_ID` (le message nomme la variable). `FIREBASE_PROJECT_ID` n'est pas encore utilisé (ticket 02).

**Ticket 01.**
- `pyproject.toml`, `requirements.txt`, `uv.lock` : `pyjwt[crypto]>=2.10,<3` et `httpx>=0.28,<1` déclarés ; contrats d'import de la section « Contrats d'import » ajoutés.
- `app/identity/{__init__,ports,firebase}.py` et `app/web/{__init__,session,api}.py` créés vides (docstring seule), pour que les contrats citent des modules existants ; les tickets 02 et suivants les remplissent.
- `.env.example` et `.github/workflows/deploy.yml` : `ADMIN_EMAIL`, `FIREBASE_PROJECT_ID`, `DAILY_BUDGET_USD=8`, commentaire des deux sources.
- Revue 01-1 : le contrat « Seul l adaptateur Firebase importe JWT et le client HTTP » gagne `allow_indirect_imports = true`. Sans cela, la chaîne `app.server -> app.identity.firebase -> jwt` serait refusée, et `create_app` ne pourrait pas construire `FirebaseVerifier`. Un import direct de `jwt`, `httpx` ou `cryptography` dans `app.server`, `app.web` ou `app.kanban` reste interdit.

**Ticket 02.**
- `app/kanban/model.py` : `VerifiedIdentity` ajouté (prévu au plan, absent des squelettes).
- `app/identity/ports.py` : `IdentityVerifier` (Protocol), `IdentityError`, `IdentityUnavailable`.
- `app/identity/firebase.py` : `KeysResponse` (dataclass), `FirebaseVerifier`, `fetch_google_keys` (non testé : aucun point d'injection HTTP). `fetch_keys` vaut `None` par défaut et prend alors `fetch_google_keys`. `load_firebase_project_id` n'est pas encore écrit (ticket 03 ou serveur).


**Ticket 03.**
- `app/kanban/errors.py` : `IdentityRefused` (401) et `AccessDenied` (403, message fixe « Accès sur invitation. »). `AdminOnly`, `AccountNotFound` et `InvitationNotFound` viennent au ticket 04.
- `app/kanban/accounts.py` : `sign_in` (adresse vérifiée, `uid` connu fait foi, liaison de l'administrateur par son adresse), `session_account`, `sign_out`, `purge_expired_sessions`. La branche « invitation consommée » de `sign_in` n'existe pas encore (ticket 04) : un inconnu reçoit `AccessDenied`.
- `app/kanban/board.py`, `sqlite_store.py` : port `Transaction` étendu (`account_by_uid`, `account_by_email`, `save_account`, `insert_session`, `get_session`, `touch_session`, `delete_session`, `delete_expired_sessions`).
- `app/kanban/http_app.py` : purge des sessions expirées au démarrage.
- `app/identity/firebase.py` : `load_firebase_project_id`.
- `app/web/session.py` : `SessionGuard`, `account_of`, `secret_of`, `session_cookie`, `cleared_cookie`, `send_error`. `app/web/api.py` : `create_api(board, verifier)` (sans `files`, `domain` ni `pause_of`, qui viennent avec les tickets 06 et 11) ; routes `POST`/`DELETE /api/session`, `GET /api/me`.
- `app/server.py` : paramètre `verifier` ; `FIREBASE_PROJECT_ID` validé ; route `/api/{rest:path}` gardée par `SessionGuard` (chemin complet conservé, pas de `Mount`).

**Ticket 04.**
- `app/kanban/model.py` : `AccountView`, `Invitation`, `BudgetSettings` ajoutés (prévus au plan).
- `app/kanban/errors.py` : `AdminOnly`, `AccountNotFound`, `InvitationNotFound` ; `AccountConflict` couvre aussi invitation en double, invitation consommée et désactivation de soi.
- `app/kanban/accounts.py` : branche « invitation » de `sign_in` (compte `member` à 1 $, invitation consommée), `list_accounts`, `update_account`, `list_invitations`, `invite`, `revoke_invitation`, `settings`, `update_settings`. Plafond : nombre de 0 à 1 000, booléen refusé.
- `app/kanban/board.py`, `sqlite_store.py` : port `Transaction` étendu (`get_account`, `insert_account`, `list_accounts`, `spent_by_owner`, `*_invitation`, `delete_sessions_of`, `get_settings`, `save_settings`).
- `app/web/api.py` : routes `/api/admin/*` ; `AdminOnly` → 403 `admin_only`, comptes et invitations inconnus → 404.

**Ticket 05.**
- Écart à Q1 (décision de l'utilisateur) : `owner` est `int | None = None` sur `create_card`, `list_cards`, `get_card`, `update_card`, `move_card`, `add_comment`, et `None` désigne l'administrateur. Raison : les environ 390 appels des tests existants (et `orchestrator_fakes.py`) ne peuvent pas être modifiés après le commit rouge. Un ticket de durcissement en fin de fonctionnalité mettra à jour ces appels, puis rendra `owner` obligatoire. `list_cards` type `owner` en `Any` (un test déplie `**dict[str, str]`) ; à resserrer en `int` avec ce ticket.
- `add_comment` garde sa signature `(actor, card_id, body)` (un test existant la fige : `test_add_comment_takes_no_author_argument`) et vaut l'administrateur ; `add_comment_for(..., *, owner)` porte le propriétaire et sert aux adaptateurs. Le ticket de durcissement les fusionne.
- **Part au ticket de durcissement (fin de fonctionnalité)** : (1) ajouter `owner=` dans les appels des tests existants (la limite de l'usine voit tout test modifié comme nouveau, donc la mise à jour mécanique n'a pas pu se faire au ticket 05) ; (2) changer l'attente du test `test_add_comment_takes_no_author_argument` ; (3) rendre `owner` obligatoire (retour à Q1, C12) ; (4) fusionner `add_comment` et `add_comment_for` ; (5) typer `owner: int` sur `list_cards`. Le ticket 06 doit passer `owner=` explicitement dans `web.api`.
- Tests du 05 ajoutés après la review 05-1 : un test de `create_card(owner=<proche>)` sans correction SQL et un test du commentaire de plafond de l'orchestrateur sur la carte d'un proche (F-016).
- `app/kanban/board.py` : `_owner_id` et `_owned` (une seule règle : carte absente, supprimée ou d'un autre compte → `CardNotFound` au même message) ; `Transaction.find_cards(status, role, owner)`.
- `app/kanban/sqlite_store.py` : `find_cards` filtre `owner_id` et `deleted_at IS NULL`.
- `/mcp` (`http_app`), stdio (`create_server`), route Bearer du livrable (`server.py`) passent `owner=` l'identifiant de l'administrateur ; `build_server` et `deliverable_app` acceptent `owner` (facultatif pour les tests existants).
- `app/orchestrator/reconciler.py` : `get_card` passe `owner=card.owner_id` ; les commentaires automatiques utilisent un cache `_owners` (carte → propriétaire, appris au lancement). Une clôture d'exécution orpheline d'une carte jamais vue par ce processus retombe sur l'administrateur : son commentaire est alors refusé et journalisé pour la carte d'un proche (cas rare, après redémarrage).

**Ticket 06.**
- `app/kanban/model.py` : `CardRuns` ajouté. `app/kanban/board.py` : `Board.list_runs` (propriété par `_owned`, coût total des exécutions closes), `meta()` (listes, transitions, acquittement, bornes lus dans le cœur ; clés `roles`, `statuses`, `task_types`, `depths`, `output_formats`, `transitions`, `acknowledge`, `limits`), `Transaction.runs_of` ; `sqlite_store.py` : `runs_of`.
- `app/orchestrator/deliverable_http.py` : `serve_deliverable(board, files, card_id, *, owner)` rend `None` si carte ou livrable absent ; `owner` reste `int | None` (écart du ticket 05).
- `app/web/api.py` : `create_api(board, verifier, files)` ; routes `GET /api/meta`, `GET/POST /api/cards`, `GET/PATCH /api/cards/{id}`, `move`, `comments`, `deliverable`. Chaque route passe `owner=` pris de la session. `GET /api/cards/{id}` ajoute `runs` et `total_cost_usd` à la carte. `app/server.py` crée `files` avant l'API.

**Ticket 07.**
- `app/kanban/board.py` : `Board.delete_card` (acteur `user` seul, propriété par `_owned`, `CardLocked` sous exécution, pose `deleted_at` et `updated_at`) ; `start_run` refuse une carte supprimée (`CardNotFound`). `owner` reste `int | None` (écart du ticket 05).
- `app/kanban/sqlite_store.py` : `save_card` écrit `deleted_at` ; `next_card_to_run` exclut les cartes supprimées. Les dépenses ne filtrent pas `deleted_at`.
- `app/orchestrator/ports.py`, `card_files.py` : `CardFiles.remove` et `LocalCardFiles.remove` (lien ou fichier : `unlink` seul ; dossier : `shutil.rmtree` ; absent : rien).
- `app/web/api.py` : `DELETE /api/cards/{id}` : `delete_card`, puis `files.remove` ; une `OSError` est journalisée en `ERROR` et la réponse reste 204 (question 9).

**Ticket 09.**
- `app/kanban/board.py` : `Transaction.candidates(since)` remplace `candidates()` ; elle rend aussi la dépense du jour. `Board.schedule` saute en silence une carte dont le propriétaire n'a pas de compte.
- `app/kanban/` : `next_card_to_run` est retiré du port ; `Board.schedule` rend les cartes candidates dans l'ordre des `id`.
- `app/orchestrator/sdk_runner.py` : `MissingCredential` est publique (le plan la disait privée). `_billing_env` vide l'autre secret et `ANTHROPIC_AUTH_TOKEN`.

**Ticket 11.**
- `app/orchestrator/reconciler.py` : `_pause_until` devient un dictionnaire par source ; `Orchestrator.pause_until(source)` rend l'heure de reprise ou `None`. Le passage ne s'arrête plus en pause : la candidate d'une source en pause passe sans commentaire. Le commentaire de pause nomme la source (« de l'abonnement » ou « de la clé API »). Plafond de 24 h inchangé.
- `app/kanban/model.py`, `accounts.py` : `Spending` et `Accounts.spending(account_id)` (dépense du jour UTC, plafond, source).
- `app/web/api.py` : `create_api(board, verifier, files, pause_of)` ; route `GET /api/schedule` : `{spent_usd, daily_budget_usd, source, paused_until}` ; le compte vient de la session seule. `app/server.py` crée l'orchestrateur avant l'API et passe `orchestrator.pause_until`. Le plan disait aussi `domain` pour `create_api` : non ajouté, le gardien le porte déjà.

**Ticket 12.**
- Documentation seulement, aucun fichier source touché : `docs/architecture.md` (comptes, routes `/api`, schéma v4, invariants, menaces, écarts provisoires du ticket 05), `GLOSSARY.md` (section « Comptes et facturation » ; Acteur, Plafond quotidien et Limite d'usage mis à jour), `README.md` (section « Les comptes » et procédure « Mettre en place les comptes » : projet Firebase, variables, sauvegarde, vérifications du critère 36, premier test réel, connexion, invitation après le pare-feu de sortie). `DAILY_BUDGET_USD` est documenté à 8 partout (review 10-1) ; le README dit que `ANTHROPIC_API_KEY` n'est lue qu'au démarrage (review 10-security-1).

**Ticket 13.**
- `app/kanban/board.py` : `owner: int` est un argument nommé obligatoire sur `create_card`, `list_cards`, `get_card`, `update_card`, `move_card`, `add_comment`, `list_runs` et `delete_card` ; `_owner_id` (l'administrateur par défaut) est supprimé. `add_comment_for` est fusionné dans `add_comment(actor, card_id, body, *, owner)`. `list_cards` refuse un `owner` qui n'est pas un `int` (booléen compris) par `InvalidInput`.
- `app/kanban/accounts.py` : `normalize_email` refuse toute adresse non ASCII (signe Kelvin et autres).
- `app/web/api.py` : `caller` vérifie le rôle `admin` avant toute lecture du corps ; un `member` reçoit 403 `admin_only` même avec un corps invalide.
- `app/orchestrator/deliverable_http.py` : `deliverable_app` et `serve_deliverable` exigent `owner: int`.
- `app/orchestrator/sdk_runner.py` : `_billing_env(source: BillingSource, ...)` vide aussi `ANTHROPIC_BASE_URL`, `CLAUDE_CODE_USE_BEDROCK` et `CLAUDE_CODE_USE_VERTEX`.
- `app/orchestrator/reconciler.py` : `_comment` appelle `add_comment` ; un propriétaire inconnu (reprise après redémarrage) vaut toujours l'administrateur.
- `app/kanban/mcp_server.py` : `build_server` garde `owner: int | None = None` (décision du ticket 13) ; il résout l'administrateur à la construction.
- Écart : les points 6 et 7 de la section « Part au ticket de durcissement » sont faits ; `PyJWT >= 2.10.1` est fait hors de ce commit (commit `134fe31`).
