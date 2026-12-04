# Journal du projet

## 2026-11-17 : socle

- Ticket 00 : outillage `make check` (ruff, mypy strict, import-linter, gitleaks, pytest), CI GitHub Actions, `uv.lock`.
- Ticket 01 : `docs/architecture.md` décrit l'existant (modules, invariants, limites).
- Ticket 02 : correction du démarrage de `app.main` (`response_model=None` sur `read_job_file`), ajout de `tests/test_startup.py`, ancrage de l'exception `.env` de gitleaks.
- Reste ouvert (non bloquant) : `permissions:` et épinglage dans `ci.yml`, section « Menaces » du socle, invariants de sécurité sans test.

## 2026-11-18 : Kanban étape 1 (serveur MCP + SQLite)

- Nouveau paquet `app/kanban/` : cœur pur (`model`, `errors`, `board`), adaptateur SQLite (WAL, transactions `BEGIN IMMEDIATE`) et adaptateur MCP stdio (`python -m app.kanban`).
- Six outils : `list_cards`, `get_card`, `create_card`, `update_card`, `move_card`, `add_comment`. Identité par `KANBAN_ACTOR`, base par `KANBAN_DB` ; aucun outil de suppression ni d'exécution.
- Machine à états, badge `too_many_rejections` au 3e rejet, verrou pendant une exécution, nettoyage des exécutions interrompues au démarrage.
- Contrats import-linter (cœur pur, API et Kanban indépendants), dépendances `mcp` et `pydantic` explicites, 211 tests.
- Reste ouvert : passage du dépôt en public (après `gitleaks git` sur l'historique), permissions par acteur (étape 3), serveur HTTP unique (étape 2).

## 2026-11-18 : durcissement de l'étape 1

- Messages d'erreur bornés : valeurs citées tronquées à 50 caractères, 10 erreurs de validation au plus.
- Types stricts : `max_budget_usd` refuse booléens et chaînes (`create_card`, `update_card`, schéma MCP `anyOf`) ; `finish_run` valide `cost_usd`, `duration_ms` et `session_id` (200 caractères max) sans écrire en cas de refus.
- Nettoyage au démarrage : une `started_at` sans fuseau est lue comme UTC, le serveur ne plante plus.
- 249 tests. Reste ouvert (mineur, un ticket de backlog recommandé) : plafond de la liste des champs inconnus de `update_card`, bornes hautes de `finish_run`, `_clip` dans `start_run`/`finish_run`, `started_at` non ISO.

## 2026-11-18 : durcissement 2 (avant l'étape 3)

- `finish_run` refuse un `cost_usd` > 1 000 et un `duration_ms` > 7 jours avant toute écriture (plus d'`OverflowError`) ; `_clip` ne lève jamais.
- `start_run` et `finish_run` tronquent à 50 caractères les valeurs citées ; `update_card` liste au plus 10 champs inconnus puis « … N autres omis ».
- Toutes les dates sont lues par `_parse_datetime` (sans fuseau = UTC) ; une `runs.started_at` illisible est lue comme `None` et le démarrage nettoie l'exécution (`interrupted`, durée 0).
- Test de caractérisation : `create_card` accepte un budget entier ou décimal par MCP. 283 tests.
- Reste ouvert (mineur) : `ended_at` lu strictement, `_clip` n'attrape que `ValueError`, pas de log de la date illisible, pas de test de `finish_run` sur `started_at` illisible ; F-014 à appliquer à l'étape 3.

## 2026-11-18 : Kanban étape 2 (MCP en HTTP)

- Le tableau est servi sur `/mcp` en MCP HTTP, dans le même processus que l'API (`app/server.py`, `create_app`) ; l'API garde ses routes.
- Quatre jetons (`KANBAN_TOKEN_USER/_TRIAGE/_WORKER/_REVIEWER`, 32 caractères au moins, distincts) fixent l'acteur ; sans jeton valide, 401, y compris depuis localhost ; configuration invalide : refus de démarrer sans citer de valeur. Hosts autorisés depuis `DOMAIN`.
- Les six outils sont écrits une fois (`build_server`) pour stdio et HTTP. Nettoyage des exécutions interrompues au démarrage.
- Déploiement : volume `kanban-data`, `sqlite3` dans l'image, `mcp`/`pydantic` dans `requirements.txt`, README (jetons, rotation, sauvegarde, `claude mcp add`, bloc `.mcp.json`).
- 365 tests. Reste ouvert : critères 15 et 20 (après déploiement), retirer les jetons de l'environnement de l'agent avant l'étape 3, test du 403 sur Origin, `GET /mcp`, erreurs inattendues hors métier.

## 2026-11-19 : durcissement 3 (avant l'étape 3)

- Jetons : `load_tokens` refuse un `KANBAN_TOKEN_*` égal à `AGENT_TOKEN` ; `BearerGuard` refuse un jeton vide.
- `agent_options` met les cinq variables de jetons à `""` dans l'environnement de l'agent `/run` ; test que le `Dockerfile` finit par `USER app`.
- `/mcp` n'accepte que `POST` (405 et `Allow: POST` sinon, après le 401) ; 403 sur `Origin` inconnu désormais testé.
- Erreur imprévue d'un outil MCP : message générique `Erreur interne du serveur.`, détail et pile dans les journaux (`ERROR`).
- 415 tests. Reste ouvert (mineur) : test comparant les listes de noms de jetons, épinglage de `claude_agent_sdk` et `mcp`, `HEAD`/`OPTIONS` non testés, isolation réelle de l'agent (étape 3).

## 2026-11-20 : Kanban étape 3 (orchestrateur et agents)

- Nouveau paquet `app/orchestrator/` : `Orchestrator` (`reconcile_once`, file par `id`, une exécution à la fois) lance un agent de tri (`triage`, sans outils) puis un agent de réalisation (`work`, fichiers et web) pour les cartes « En cours » ; prompts versionnés, résultats structurés revalidés, livrable `rapport.md` déposé par le serveur, conversion PDF (pandoc puis Typst) et Word isolée.
- Garde de chemins (`PreToolUse`), agents sans `Bash`, sans MCP et sans jeton ; garde-fous : durée, budget par exécution, plafond quotidien `DAILY_BUDGET_USD` (3 $), pause sur limite d'usage, annulation par l'utilisateur.
- Tableau : schéma v2 (migration automatique depuis v1), phase `stage`, issues d'exécution, `Board.schedule`, horloge injectée.
- Nouvelle route `GET /cards/{id}/deliverable` ; l'orchestrateur démarre et s'arrête avec le lifespan de `app.server`.
- Retraits : `app/main.py` (API `/run`), la page web, `AGENT_TOKEN`, `MODEL` et les jetons `triage`/`worker`/`reviewer` ; un seul jeton `KANBAN_TOKEN_USER`. pandoc et Typst épinglés dans le `Dockerfile` et la CI.
- 859 tests. Reste ouvert (mineur) : épingler `claude-agent-sdk`, accolades du garde de chemins, SSRF par `WebFetch`, borne de `resets_at`. Critère 32 (rapport PDF de bout en bout) à vérifier après déploiement ; sauvegarder `/data/kanban.db` avant, supprimer ensuite les anciens secrets GitHub.

## 2026-11-22 : durcissement 4 (après l'étape 3)

- Tableaux du PDF sécables, en-tête répétée, largeurs de colonnes proportionnelles au contenu ; attributs `typst:*` et apparentés retirés par le filtre (M7).
- `path_guard` garde tous les outils : motifs à `{`, `}` ou `..` refusés ; `WebFetch` limité aux URL `https` publiques (IP littérales non globales, formes entières, octales, hexadécimales, IPv6 embarquées, `\`, identifiants, noms sans point ou `.localhost`), messages sans l'URL.
- Orchestrateur : pause de limite d'usage plafonnée à 24 h ; annulation d'une exécution orpheline sans relire la carte.
- Livrable ouvert en `O_NOFOLLOW` et servi depuis le descripteur (course lien symbolique).
- Ménage : `fastapi` retiré des dépendances (gardé dans les contrats), `pypdf` en dépendance de dev, commentaire du `Caddyfile`, `AGENT_TOKEN` hors des tests ; test de couverture du contrat SDK ; test du vrai CLI (`setting_sources=[]`, témoin positif et négatif). Architecture de l'étape 3 : M16 et SSRF par DNS.
- 958 tests. Reste ouvert (mineur, un ticket recommandé) : `[.][.]/*` et `.\./*`, formes IPv6 SIIT et site-local, liste de refus des attributs Lua, dossier de carte lié. Pare-feu de sortie du conteneur (SSRF par DNS) : ticket tooling à part.

## 2026-11-26 : Kanban étape 4 (le relecteur)

- Un **juge** (`review`, Sonnet, aucun outil, 0,15 $, 120 s) relit le rendu du livrable (pages PNG pour PDF et Word, rapport et notes de graphiques) et rend un verdict. La carte reste « En cours » en phase `review` après la réalisation ; `satisfied` mène « En revue », `needs_fixes` relance une retouche (2 au plus, `retouch_count`), puis « En revue » au plafond. Le commentaire du juge est composé par le serveur.
- Un juge en échec (plantage, sortie invalide, durée, tours, budget, rendu impossible, redémarrage) laisse la carte « En revue » sans badge, avec « Relecture impossible : <cause> ». Une retouche en échec pose l'Échec.
- Seul `user` passe une carte « Terminé » (refus dans le cœur, quelle que soit l'entrée).
- Graphiques : blocs ```` ```chart ```` (barres, courbes, camembert) décrits par l'agent, validés (`charts.py`) puis dessinés par matplotlib dans un processus séparé (`chart_draw.py`) ; seules les images de la liste exacte entrent dans le PDF ou le Word. Le format `md` produit un `livrable.md` dérivé (graphiques en tableaux) ; `rapport.md` n'est jamais modifié.
- Schéma SQLite v3 (`retouch_count`, phase `review`) : migration automatique depuis v1 et v2. `matplotlib` épinglé ; contrats import-linter ajoutés.
- 1 330 tests. Reste ouvert : critère 26 (rapport PDF chiffré de bout en bout en production, envoi réel des images au CLI) ; sauvegarder `/data/kanban.db` avant le déploiement (migration v3) ; retirer la contrainte `fonttools<4.69` quand une version complète paraîtra.

## 2026-11-26 : durcissement 5 (après l'étape 4)

- Commentaire du juge : les dix séparateurs de ligne de `str.splitlines` deviennent une espace (plus de fausse critique ni de faux en-tête).
- `expand_charts` ne construit que 10 notes et construit lui-même la ligne d'omission (pluriel accordé) ; il refuse un `nonce` hors de `[0-9a-f]{32}`.
- `render_pages` coupe à `max_pages` en Python, par numéro, et ignore un nom de fichier inattendu.
- `requirements.txt` porte `fonttools<4.69`, comme `pyproject.toml`.
- Tests : rapport hostile par le rendu des pages, redémarrage prouvé par `create_app`, tests de durée indépendants de la charge. 1 359 tests.

## 2026-11-30 : Kanban étape 5a (les comptes)

- Comptes sur invitation : un administrateur et des proches. Firebase prouve l'identité (PyJWT, `httpx`, port `IdentityVerifier`). Le serveur ouvre sa propre session (cookie `__Host-session`, empreinte SHA-256 en base, 7 jours sans usage, 30 jours au plus).
- Isolation dans le cœur : `owner: int` obligatoire sur toutes les méthodes humaines de `Board`, une seule fonction `_owned`, carte d'un autre compte ou supprimée = `CardNotFound`. Le MCP, le stdio et la route Bearer du livrable agissent comme l'administrateur.
- Nouveau cœur pur `app/kanban/accounts.py`, paquets `app/identity` et `app/web`, API JSON `/api` (session, cartes, suppression logique, administration, `schedule`).
- Facturation par source : abonnement pour l'administrateur, clé API pour les proches, sans repli. Trois plafonds (absolu 8 $, personnel, clé API) et pause de limite d'usage par source. La file ne bloque plus : la première carte qui peut partir est lancée.
- Paramètres de rapport facultatifs (`subject`, `goal`, `audience`), `depth` à `summary` par défaut.
- Schéma SQLite v4, migration automatique depuis v1, v2 et v3. `ADMIN_EMAIL` et `FIREBASE_PROJECT_ID` obligatoires.
- 1 977 tests. Reste ouvert : critère 36 (production) ; sauvegarder `/data/kanban.db` avant le déploiement (l'ancien code refuse une base v4) ; pare-feu de sortie du conteneur avant d'inviter un proche ; mineurs dans `docs/features/comptes/durcissement-reporte.md`.

## 2026-12-02 : Kanban étape 5b (l'interface web)

- Front React d'une page dans `web/` (Vite, TypeScript, Tailwind, shadcn sur Radix, Motion) : connexion Firebase (lien e-mail et Google), tableau à quatre colonnes rafraîchi toutes les 5 s, tiroir de détail, création, actions, administration, mobile et accessibilité. Un seul client de l'API, aucun texte du serveur rendu en HTML.
- Serveur : `app/web/static.py` sert le build sur la même origine (CSP avec nonce de style par réponse, `/app-config.json`, retour sur `index.html`, chemins hostiles refusés). Aucune route métier nouvelle. `FIREBASE_API_KEY` devient obligatoire (`FIREBASE_AUTH_DOMAIN` facultative).
- Outillage : `make check` couvre aussi le front (tsc, ESLint, Vitest, build, budget de 200 Ko gzip : 153 412 octets) ; Dockerfile en deux étapes (Node épinglé, absent de l'image finale) ; `scripts/e2e_server.py` et `web/e2e/capture.mjs` pour le bout en bout léger.
- Correction en cours de route : la balise du nonce, que Vite écrit avec `/>`, empêchait le démarrage sur le vrai build (ticket 15).
- 2246 tests Python, 200 tests Vitest. Reste ouvert : critère 36 (production) ; variable GitHub `FIREBASE_API_KEY` et domaine autorisé dans Firebase ; mineurs listés dans `docs/architecture.md`, « Limites » (dont `DELETE /api/session`).

## 2026-12-04 : pare-feu de sortie du conteneur

- Le conteneur `agent` vit seul sur le réseau Docker `interne` (`internal: true`, passerelle IPv4 `isolated`). Sa seule sortie est le service `proxy` (`app/egress/proxy.py`, bibliothèque standard seule) : `CONNECT` vers 443 seul, adresses non globales refusées après une résolution unique, une ligne de log par refus, fermé en cas de panne.
- Le proxy est passé de façon explicite au vérificateur Firebase et au SDK (`EGRESS_PROXY_URL`) ; `EgressUnavailable` donne un Échec `error` lisible.
- Preuves : job CI `pare-feu` (vraie pile Compose, `scripts/egress_stack_check.py`) et sondes `egress_probe.py` à chaque déploiement, après `/health`. Docker 28.0 au moins requis sur le serveur.
- Acceptation : `pass`, `make check` vert (2484 tests Python, 217 tests web).
- Reste ouvert : critère 23 en production (Google, puis une carte Rapport) avant d'inviter un proche ; mineurs reportés dans `docs/features/interface/durcissement-reporte.md` (preuve de E6 par sonde, deux `[cost]` du proxy, sonde en conteneur jetable, actions épinglées par empreinte) ; CI du job `pare-feu` non lue, branche non poussée.
