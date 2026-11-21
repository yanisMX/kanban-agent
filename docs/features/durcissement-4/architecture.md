# Architecture : durcissement 4 (après l'étape 3)

Status: approved
Spec : [spec.md](spec.md) ; architecture de référence : [../kanban-etape-3-agents/architecture.md](../kanban-etape-3-agents/architecture.md) (seams 3 à 7, menaces M1 à M16) ; architecture du projet : [../../architecture.md](../../architecture.md)

## Plan

Pas de nouveau module, pas de nouvelle interface publique. Chaque correctif se place dans le module qui porte déjà la règle : la conversion dans son filtre Lua, les refus d'outils dans `check_tool_call`, la pause et l'annulation dans `Orchestrator`, l'ouverture du fichier dans la route du livrable. Les signatures restent celles de l'étape 3 ; ce qui change, ce sont des invariants et des refus (interface au sens large).

| Ticket proposé | Kind | Stories | Critères | Fichiers source | Security boundary | Blocked by |
|----------------|------|---------|----------|-----------------|-------------------|------------|
| 01 : ménage et outillage (retrait de `fastapi`, commentaire du `Caddyfile`, `AGENT_TOKEN` hors des tests, `pypdf` en dépendance de dev, test de couverture du contrat SDK) | tooling | 10, 11 | 10, 11 | `requirements.txt`, `pyproject.toml`, `uv.lock`, `Caddyfile` | no | None |
| 02 : tableaux du PDF sécables, largeurs automatiques | feature | 1, 2 | 1, 2 | `app/orchestrator/no_images.lua` (et `conversion.py` au besoin) | **yes** | 01 |
| 03 : garde des outils de l'agent : motifs à accolades ou `..`, URL de `WebFetch` ; preuve que le CLI ignore la configuration du dossier | feature | 3, 4, 5, 6 | 3, 4, 5, 6 | `app/orchestrator/path_guard.py` | **yes** | None |
| 04 : orchestrateur : pause plafonnée à 24 h, annulation d'un orphelin sans relire la carte | feature | 7, 8 | 7, 8 | `app/orchestrator/reconciler.py` | no | None |
| 05 : livrable ouvert sans suivre de lien symbolique, servi depuis le descripteur | feature | 9 | 9 | `app/orchestrator/deliverable_http.py` | **yes** | None |
| 06 : architecture de l'étape 3 : M16 « routes en 404 (seam 7) », SSRF par résolution DNS parmi les risques acceptés | docs | 12 | 12 | — (document) | no | 03 |

Le critère 13 (tous les tests existants passent) s'applique à chaque ticket.

Ordre conseillé : 01 d'abord (il change `uv.lock` et ajoute `pypdf`, dont le 02 a besoin pour lire le PDF), puis 02 à 05 dans n'importe quel ordre (fichiers source disjoints), puis 06 après le 03 (le document décrit la protection réellement livrée).

Regroupements, et pourquoi :
- Le critère 6 (CLI hors ligne) est rattaché au ticket 03 et non à un ticket à lui seul : ses tests sont verts d'avance (le comportement existe déjà, on le caractérise), et un ticket sans test rouge n'aurait rien à commiter en rouge (même raisonnement que le critère 10 de durcissement-3). Les deux protègent la même chose : ce que l'agent atteint depuis son dossier.
- Le critère 10 (couverture du contrat SDK) est rattaché au ticket 01 : il lit `[tool.importlinter]`, que le 01 modifie, et il est lui aussi vert d'avance. Le critère 11 fournit les tests rouges du ticket.
- Le 01 est `Kind: tooling` (F-012) : il touche `pyproject.toml` (dont `[tool.importlinter]`), `uv.lock`, `requirements.txt` et le `Caddyfile`.

### Fichiers touchés (liste fermée)

| Fichier | Nature | Ticket |
|---------|--------|--------|
| `requirements.txt` | `fastapi` retiré | 01 |
| `pyproject.toml` | `fastapi` retiré de `dependencies` (il **reste** dans les listes `forbidden_modules` des contrats, décision 1) ; `pypdf` ajouté au groupe `dev` | 01 |
| `uv.lock` | régénéré par `uv lock` | 01 |
| `Caddyfile` | commentaire du `read_timeout` réécrit (la valeur ne change pas) | 01 |
| `app/orchestrator/no_images.lua` | largeurs de colonnes par défaut, règle Typst qui rend les tableaux sécables | 02 |
| `app/orchestrator/conversion.py` | seulement si le filtre ne suffit pas (commentaire, argument pandoc) ; sinon inchangé | 02 |
| `app/orchestrator/path_guard.py` | refus des motifs à accolades ou `..`, contrôle d'URL de `WebFetch` | 03 |
| `app/orchestrator/reconciler.py` | `_pause` plafonnée, `_cancel` sans `get_card` | 04 |
| `app/orchestrator/deliverable_http.py` | ouverture `O_NOFOLLOW`, réponse servie depuis le descripteur | 05 |
| `docs/features/kanban-etape-3-agents/architecture.md` | M16 et risques acceptés | 06 |
| Tests modifiés | `tests/test_deliverable.py`, `test_server_orchestrator.py`, `test_server_e2e.py`, `test_retraits.py`, `test_server.py`, `test_kanban_methods.py` (fixture `setenv("AGENT_TOKEN", …)` retirée) ; `tests/test_kanban_contracts.py` (ajout du test du critère 10 ; les listes d'interdits gardent `fastapi`, décision 1) ; `tests/test_deploy.py` (ajouts) | 01 |
| Tests ajoutés | `tests/test_conversion.py` (02), `tests/test_path_guard.py` (03), `tests/test_sdk_cli_settings.py` (nouveau, 03), `tests/test_orchestrator_guards.py` (04), `tests/test_deliverable.py` (05), `tests/test_kanban_contracts.py` et `tests/test_deploy.py` (01) | 01 à 05 |

Inchangés : `app/orchestrator/card_files.py` et le port `CardFiles` (`deliverable()` garde sa signature et son contrôle, la route ajoute l'ouverture sûre), `sdk_runner.py` (`build_options` déjà à `setting_sources=[]`), `ports.py`, `profiles.py`, `server.py`, tout `app/kanban/`, `Dockerfile`, CI, `Makefile`, `.gitleaks.toml`, les prompts.

### Correspondance des stories

| Stories | Module |
|---------|--------|
| 1, 2 | `conversion.convert_report` (filtre `no_images.lua`) |
| 3, 4, 5 | `path_guard.check_tool_call` (branché par le hook de `sdk_runner.build_options`) |
| 6 | `sdk_runner.SdkRunner` / `build_options` (`setting_sources=[]`) face au vrai CLI |
| 7, 8 | `reconciler.Orchestrator` (`reconcile_once`) |
| 9 | `deliverable_http.deliverable_app` |
| 10 | contrat import-linter « Seul l adaptateur SDK importe le SDK » (`pyproject.toml`) |
| 11 | `requirements.txt`, `pyproject.toml`, `uv.lock`, `Caddyfile`, tests |
| 12 | `docs/features/kanban-etape-3-agents/architecture.md` |

## Interfaces

Aucune signature publique ne change. Ce qui change dans l'interface au sens large :

### Ticket 01 : ménage et outillage

- `fastapi` disparaît de `requirements.txt` et de `[project].dependencies`. Il **reste** dans les listes `forbidden_modules` des contrats « Le coeur du Kanban est pur », « Le noyau de l orchestrateur est pur » et « Le gardien est un module ASGI pur », et dans les listes paramétrées de `tests/test_kanban_contracts.py` (décision 1) : interdire un paquet absent ne coûte rien et protège s'il revient. Si `lint-imports` refuse un module interdit non installé, le développeur le signale (`needs-input`) au lieu de retirer un cas de test. `uv lock` régénère `uv.lock` ; `test_the_lock_file_matches_the_dependencies` le vérifie.
- `pypdf` entre dans `[dependency-groups].dev` (lecture du texte des PDF par page et des positions de texte, ticket 02). Pur Python, aucune dépendance système, identique sur le Mac et en CI.
- `Caddyfile` : le commentaire « Les tâches d'agent peuvent durer plusieurs minutes » (ancienne API `/run` en flux) est remplacé par une phrase sur ce qui existe (requêtes `/mcp` et téléchargement du livrable). La valeur `read_timeout 15m` ne change pas (hors périmètre).
- Tests : les fixtures `autouse` qui font `monkeypatch.setenv("AGENT_TOKEN", …)` sont retirées (elles servaient à l'import de l'ancienne `app.main`). Les tests qui **refusent** un ancien jeton (`RETIRED` de `test_retraits.py` et `test_kanban_guard.py`, passé dans le dictionnaire `env` de `create_app`/`load_tokens`, jamais dans l'environnement du processus) restent : ils prouvent un refus, F-002. Les `monkeypatch.delenv("AGENT_TOKEN", …)` devenus inutiles peuvent rester ou partir.
- Ces retraits se font à l'étape « tests » (l'étape « code » ne touche aucun test). Le test « aucun test ne pose `AGENT_TOKEN` » est donc vert dès son commit : marqueur `factory_green_ok(reason="les fixtures sont retirées dans le même commit")`. Le test du critère 10 l'est aussi (`reason="le contrat couvre déjà chaque module"`). Les tests rouges du ticket sont ceux de `fastapi` et du `Caddyfile`.
- Critère 10 : le test parse `pyproject.toml` (`tomllib`), trouve le contrat dont `forbidden_modules == ["claude_agent_sdk"]`, liste les sous-modules par `pkgutil.iter_modules(app.orchestrator.__path__)` (le paquet `__init__` n'y figure pas, il est vide) et exige que chaque `app.orchestrator.<nom>` sauf `sdk_runner` soit dans `source_modules`. Il ne passe pas par `lint-imports` : il vérifie la liste, les tests `_lint_with_import` existants vérifient déjà que la liste est appliquée.

### Ticket 02 : `convert_report(card_dir, fmt, *, timeout)` (`app/orchestrator/conversion.py`)

Nouvel invariant : dans le PDF, un tableau se poursuit sur les pages suivantes et ses colonnes ont une largeur automatique. Rien ne change pour l'appelant.

Mécanisme retenu (vérifié avec pandoc 3.14 et Typst 0.15.1 le 2026-11-21 : un tableau de 60 lignes passe de 2 pages débordantes à 4 pages lisibles) :
- pandoc écrit un tableau Markdown en `#figure(align(center)[#table(columns: (33.33%, 33.33%, 33.33%), …)])` : largeurs égales tirées des tirets de la ligne de séparation, et une `figure` n'est pas sécable.
- Le filtre `no_images.lua` gagne une fonction `Table` qui remplace la largeur de chaque `colspec` par `pandoc.ColWidthDefault` : pandoc écrit alors `columns: 3`, des colonnes `auto` dimensionnées par Typst selon leur contenu. Pour le Word, l'effet est le même (largeurs automatiques), ce qui est voulu.
- Pour la sortie Typst seulement (`FORMAT == "typst"`), le filtre insère en tête du document un bloc brut **constant** : `#show figure.where(kind: table): set block(breakable: true)`. Ce bloc est ajouté **après** la suppression des `RawBlock`/`RawInline` de l'agent : le filtre rend une liste ordonnée de deux filtres (d'abord le nettoyage existant, ensuite l'ajout), pour que l'ordre ne dépende pas du parcours par défaut de pandoc. Aucun texte de l'agent n'entre dans ce bloc.
- Variante équivalente si le développeur la préfère : `-V header-includes=…` dans `argv` de `conversion.py` (les variables de ligne de commande ne sont pas des métadonnées, que le filtre vide). Une seule des deux, notée dans « Changements d'architecture ».
- Aucune configuration lue dans le dossier de la carte (R-001) : le filtre est celui du paquet, `--data-dir` et `HOME` restent vides.

### Ticket 03 : `check_tool_call(tool_name, tool_input, root) -> str | None` (`app/orchestrator/path_guard.py`)

Le module devient la garde de **tous** les appels d'outils de l'agent (son nom reste `path_guard`, pour ne pas toucher aux imports ; sa docstring le dit). Nouveaux refus, en plus des règles actuelles :

**Motifs.** `Glob.pattern` et `Grep.glob` sont refusés s'ils contiennent `{`, `}` ou la sous-chaîne `..` n'importe où (`a..b.md` compris : refus assumé, spec). `*`, `?`, `[]` restent permis. Message existant : « Motif hors du dossier de la carte. »

**`WebFetch`.** Sort de `OPEN_TOOLS` ; `WebSearch` et `StructuredOutput` y restent. Le contrôle porte sur `tool_input["url"]` seul, sans résolution DNS, avec `urllib.parse.urlsplit` et `ipaddress`, jamais par expression régulière sur l'adresse. Refus, dans cet ordre :
1. `url` absent, non chaîne ou vide.
2. Un caractère de contrôle ASCII, une espace ou `\` n'importe où dans l'URL (le CLI analyse l'URL à la manière WHATWG, qui lit `\` comme `/` : `https://127.0.0.1\.evil.com/` vise `127.0.0.1` pour lui, `…evil.com` pour `urlsplit`).
3. Schéma autre que `https` (comparé en minuscules).
4. `@` dans la partie autorité (identifiants), ou `hostname` absent ou vide, ou port illisible (`ValueError` de `.port`).
5. Hôte entre crochets : `ipaddress.IPv6Address` (zone `%…` comprise) ; refus si non global, ou si une adresse IPv4 qu'il embarque est non globale : `ipv4_mapped`, `sixtofour`, `teredo`, préfixe compatible `::/96` et NAT64 `64:ff9b::/96` (Python juge `::7f00:1` et `64:ff9b::7f00:1` globales, vérifié).
6. Sinon l'hôte est normalisé par le codec `idna` de Python (chiffres et points pleine chasse ramenés en ASCII, comme le fait le CLI ; `UnicodeError` → refus), puis : caractères hors `a-z`, `0-9`, `-`, `.` → refus (couvre `%2e`, `_`, `*`) ; points finaux retirés (`localhost.`, `agent.`).
7. Hôte qui est une IPv4 en notation standard : `ipaddress.IPv4Address` ; refus si `is_global` est faux (`0.0.0.0`, `10/8`, `100.64/10`, `127/8`, `169.254/16`, `172.16/12`, `192.168/16`, réservées).
8. Hôte qui ressemble à un nombre sous une autre forme : dernier label fait seulement de chiffres, ou `0x` suivi de chiffres hexadécimaux (aucun domaine public ne finit ainsi) → refus. Couvre `2130706433`, `0x7f.0.0.1`, `0177.0.0.1`, `127.1`.
9. Hôte sans point → refus (`localhost`, `agent`, `caddy`) ; hôte `localhost` ou finissant par `.localhost` → refus (RFC 6761, décision 3).

Messages fixes et courts, sans l'URL ni l'hôte (critère 5) : par exemple « URL refusée : https obligatoire. », « URL refusée : identifiants interdits. », « URL refusée : adresse interne ou non publique. », « URL invalide. ». Acceptés : `https://example.com/page`, `https://93.184.215.14/`, `https://example.com:8443/x`.

**Critère 6 (aucun code).** `build_options` passe déjà `setting_sources=[]`. Vérifié à la main le 2026-11-21 avec le CLI embarqué du SDK 0.2.183 : sans identifiants et `ANTHROPIC_BASE_URL` vers un port fermé, le CLI démarre, lance le hook `SessionStart` d'un `.claude/settings.json` du dossier avec les sources par défaut, et ne le lance pas avec `--setting-sources ""`. Les deux tests de `tests/test_sdk_cli_settings.py` sont verts d'avance (`factory_green_ok`, caractérisation exigée par R-001).

### Ticket 04 : `Orchestrator.reconcile_once()` (`app/orchestrator/reconciler.py`)

- Pause : la reprise vaut `min(resets_at, maintenant + 24 h)` (constante privée `timedelta(hours=24)`), appliquée après la règle existante (absente, naïve lue UTC, ou passée → 15 min). Le commentaire « reprise vers HH:MM UTC » affiche l'heure plafonnée.
- Exécution orpheline annulée : `_cancel` n'appelle plus `Board.get_card` ; il clôt avec `run.card_id`. Le passage ne lève plus sur une carte illisible. Le reste (`_close`, `_comment`, `_file_names`) rattrape déjà ses erreurs (`KanbanError`, `OSError`).

### Ticket 05 : `deliverable_app(board, files)` (`app/orchestrator/deliverable_http.py`)

- `files.deliverable(card_id, fmt)` reste le contrôle (fichier régulier, non lien, dans le dossier). La route ouvre ensuite le chemin elle-même avec `os.open(path, O_RDONLY | O_NOFOLLOW | O_NONBLOCK | O_CLOEXEC)`, vérifie par `os.fstat` que c'est un fichier régulier (`S_ISREG`), et sert le contenu **depuis ce descripteur** ; toute `OSError` à l'ouverture (dont `ELOOP` pour un lien) ou un type autre que régulier donne le 404 existant (`{"detail": "Livrable introuvable."}`). `O_NONBLOCK` évite qu'un FIFO bloque l'ouverture.
- `FileResponse` (qui rouvre par chemin) est remplacé par une réponse en flux sur le descripteur, morceaux de 64 Kio lus hors de la boucle (par exemple `StreamingResponse` sur un itérateur synchrone, que Starlette lit dans un fil), `Content-Length` tiré de `fstat`. En-têtes identiques à l'étape 3 : `content-type`, `content-disposition: attachment; filename="carte-<id>.<fmt>"`, `nosniff`, `no-store` (les tests existants les comparent). Le descripteur est fermé dans tous les cas (fin, erreur, client parti) ; s'il n'est jamais remis à la réponse, il est fermé avant de répondre 404.

### Ticket 06 : documentation

Dans `docs/features/kanban-etape-3-agents/architecture.md` : la ligne M16 dit « routes en 404 (seam 7) » au lieu du contrat sur `app.main` (qui n'existe pas) ; « Risques acceptés » gagne une ligne : « SSRF par résolution DNS : `WebFetch` refuse les adresses littérales non publiques et les noms sans point, mais un nom public qui résout vers une adresse privée passe ; remède hors code : pare-feu de sortie du conteneur. » Document approuvé : seules ces deux lignes changent, sans toucher au `Status:`.

## Squelettes

Aucun fichier source nouveau, aucune fonction publique nouvelle : tout se passe dans des fonctions existantes ou privées. Rien à déclarer.

```factory-skeleton
```

## Seams

- **Seam 1 — `convert_report(dossier, "pdf", timeout=...)`** avec les vrais pandoc et Typst, comme `tests/test_conversion.py`. Le test écrit `rapport.md` avec un tableau de 60 lignes au moins (texte de chaque ligne unique, par exemple `ligne-01 …`), puis lit `rapport.pdf` avec `pypdf` : texte par page (`page.extract_text()`), première et dernière ligne sur des pages différentes, et chaque texte de ligne présent intact (une ligne imprimée sur une autre donne un texte mêlé). Critère 2 : tableau à trois colonnes, première colonne de numéros courts ; positions horizontales du texte (`extract_text(visitor_text=…)`) : l'écart entre le début de la colonne 1 et celui de la colonne 2 est plus petit que l'écart entre les colonnes 2 et 3. Les tests hostiles existants (contenu brut, gabarit, `init.lua`) restent verts : ils prouvent que l'ajout du bloc Typst n'a pas rouvert le contenu brut de l'agent. Mutations (F-016) : retirer la fonction `Table` (critère 2 rouge) ; retirer l'ajout du bloc `breakable` (critère 1 rouge).
- **Seam 2 — `check_tool_call(tool, tool_input, root)`** (fonction pure, `tmp_path`), comme `tests/test_path_guard.py`, avec chaque URL de la liste du critère 4, chaque cas du critère 5, et les cas limites ci-dessous. **Entrée exposée (F-014)** : le hook `PreToolUse` construit par `build_options` (`_decision(workdir, tool, tool_input)` de `tests/test_path_guard.py`), qui doit rendre `permissionDecision: "deny"` pour au moins `{..,x}/{..,y}/*` (`Glob`), `*.{md,txt}` (`Grep.glob`), `http://example.com`, `https://169.254.169.254/`, `https://[::ffff:127.0.0.1]/`, `https://0x7f.0.0.1/`, `https://user@example.com/` et `https://caddy/`. Le message de refus ne contient pas l'URL testée. Mutations : retirer le test de `{`/`}` ; remettre `WebFetch` dans `OPEN_TOOLS` ; retirer le contrôle `is_global` ; retirer la règle du dernier label numérique ; retirer le refus de `\`.
- **Seam 3 — `SdkRunner()` avec le vrai `claude_agent_sdk.query`** (CLI embarqué du SDK épinglé), sur une `AgentRequest` de profil `work` dont `workdir` contient `.claude/settings.json` avec un hook `SessionStart` `touch <tmp_path>/temoin` (chemin absolu hors du dossier). Environnement du test (`monkeypatch`) : `ANTHROPIC_API_KEY`, `CLAUDE_CODE_OAUTH_TOKEN` et `ANTHROPIC_AUTH_TOKEN` retirés ; `HOME` et `CLAUDE_CONFIG_DIR` vers des dossiers vides de `tmp_path` ; `ANTHROPIC_BASE_URL=http://127.0.0.1:9` (port fermé : aucun appel ne part, même si une session du Mac traîne) ; `DISABLE_AUTOUPDATER=1`, `CLAUDE_CODE_DISABLE_NONESSENTIAL_TRAFFIC=1`. Assertion : `temoin` n'existe pas après `run` (qui rend une issue en échec ou lève : l'un comme l'autre est accepté, le test ne regarde que le témoin). Test témoin : `SdkRunner(query=q)` où `q` appelle le vrai `query` avec `dataclasses.replace(options, setting_sources=None)` ; assertion : `temoin` existe. Si le CLI ne démarre pas, le témoin manque et le test témoin échoue (critère 6 : aucun saut, aucun `skipif`). Durée bornée par `asyncio.wait_for` (60 s). Mutation : `setting_sources=None` dans `build_options` rend le premier test rouge.
- **Seam 4 — `Orchestrator.reconcile_once()` + `wait_idle()`** sur un vrai tableau, `FakeRunner` et `FakeClock` de `tests/orchestrator_fakes.py`, comme `tests/test_orchestrator_guards.py`. Pause : issue `rate_limited` avec `resets_at = T0 + 3 jours` ; horloge à `T0 + 24 h - 1 s` → rien ne démarre ; à `T0 + 24 h` → la carte suivante démarre ; `resets_at = T0 + 2 h` → reprise à 2 h, pas avant (test existant à garder vert). Orphelin : `env.board.get_card` remplacé (`monkeypatch.setattr` sur l'instance) par une fonction qui lève à chaque appel (`sqlite3.OperationalError` et `KanbanError`, deux cas) ; deux passages ne lèvent pas, l'exécution est close `cancelled` au coût de son budget (estimé), comme `test_an_orphan_cancelled_run_is_closed_without_a_task`. Mutations : retirer le `min(…)` ; remettre l'appel à `get_card`.
- **Seam 5 — `create_app(env, runner=FakeRunner(), clock=FakeClock())`** avec `TestClient` et le `Host` public, comme `tests/test_deliverable.py`. Lien symbolique simple : déjà couvert (`test_a_symlinked_deliverable_pointing_outside_is_404`, vert). Course : `monkeypatch.setattr(LocalCardFiles, "deliverable", …)` par une fonction qui appelle l'originale (le contrôle passe sur un fichier régulier), puis remplace `rapport.<fmt>` par un lien vers un fichier marqueur hors du dossier, et rend le chemin ; attendu : 404 et marqueur absent du corps. Cas 200 existants : mêmes en-têtes, même contenu, `content-length` juste. Mutation : retirer `O_NOFOLLOW` (ou revenir à `FileResponse(path)`) rend la course rouge.
- **Seam 6 — fichiers du dépôt** (`tomllib`, lecture de texte), comme `tests/test_kanban_contracts.py` et `tests/test_deploy.py` : `fastapi` absent de `requirements.txt` et de `pyproject.toml` (texte entier, critère 11) ; les commentaires du `Caddyfile` ne contiennent ni « tâches d'agent » ni `/run` ; aucun fichier `tests/*.py` ne contient `setenv("AGENT_TOKEN"` (chaîne construite dans le test, pour qu'il ne se trouve pas lui-même) ; couverture du contrat SDK (critère 10). Le démarrage du serveur sans `fastapi` est couvert par `tests/test_startup.py` et `test_server.py` existants. Mutation du critère 10 : retirer `app.orchestrator.conversion` de `source_modules` rend le test rouge.

Cas limites à couvrir :
- Motifs : `{..,x}/{..,y}/*`, `a/../../b`, `{a,b}`, `x}`, `..` seul, `a..b`, `Grep` `glob="{..,x}/*"` refusés ; `**/*.md`, `notes/*.txt`, `[ab]?.md`, `Grep` sans `glob` permis.
- URL : `HTTPS://Example.com/` permis ; `https://localhost./`, `https://agent.:8000/`, `https://LOCALHOST/`, `https://127.0.0.1\.evil.com/`, `https://127%2e0%2e0%2e1/`, `https://１２７．０．０．１/` (pleine chasse), `https://127.1/`, `https://[fe80::1%25eth0]/`, `https://[::7f00:1]/`, `https://[64:ff9b::7f00:1]/`, `https://[2002:7f00:1::]/`, `https://100.64.0.1/`, `https://example.com:99999/`, `https:///x`, `ftp://example.com/`, `file:///etc/passwd`, `url` absent ou entier refusés.
- Pause : `resets_at` naïve à 3 jours → plafonnée aussi.
- Livrable : `rapport.pdf` remplacé par un dossier ou un FIFO après le contrôle → 404 sans blocage.

Tests verts d'avance attendus (`factory_green_ok`, F-010) : les deux tests du critère 6 ; le test du critère 10 ; « aucun test ne pose `AGENT_TOKEN` » ; `a/../../b`, `../**` et `Grep` `glob="../*"` (déjà refusés) ; `https://example.com` permis ; le lien symbolique simple du livrable ; la reprise à 2 h.

## Menaces

Modèle de menaces de la fonctionnalité (skill security-threat-model). Il complète celui de l'étape 3 (M1 à M16), dont les frontières restent : F1 contenu web et carte → agent ; F2 agent → système de fichiers ; F3 agent → orchestrateur → tableau ; F4 `rapport.md` → pandoc/Typst ; F5 Internet → route du livrable. Ajout : F7 agent → réseau (requêtes sortantes de `WebFetch`, exécutées par le CLI dans le conteneur du serveur).

| # | Menace | Frontière | Protection | Test |
|---|--------|-----------|------------|------|
| D1 | Injection de consigne qui fait lister à l'agent des noms de fichiers hors de sa carte par des accolades (`{..,x}/{..,y}/*`) | F1, F2 | Refus de `{`, `}` et `..` dans `Glob.pattern` et `Grep.glob` | Seam 2 et hook (critère 3) |
| D2 | SSRF : `WebFetch` vers les métadonnées du serveur (`169.254.169.254`), la boucle locale (port 8000 de l'application, sans jeton du point de vue réseau) ou le réseau Docker | F1, F7 | `https` seul ; IP littérales non globales refusées, y compris mappées, embarquées, entières, octales, hexadécimales ; noms sans point refusés | Seam 2 et hook (critères 4, 5) |
| D3 | Contournement de D2 par une différence d'analyse entre `urlsplit` (garde) et l'analyseur WHATWG du CLI : `\`, `%2e`, chiffres pleine chasse, point final, identifiants | F7 | Refus de `\`, des caractères de contrôle et des espaces ; normalisation `idna` ; alphabet d'hôte fermé ; points finaux retirés avant la règle « sans point » ; `@` refusé | Seam 2 (cas limites) |
| D4 | URL citée dans le message de refus, relue par l'agent ou recopiée dans un journal ou un commentaire | F3 | Messages fixes, sans URL ni hôte | Seam 2 (critère 5) |
| D5 | Configuration du CLI lue dans le dossier de la carte (`.claude/settings.json` écrit par l'agent : hooks, permissions, serveurs MCP), donc exécution de commandes avec les droits du serveur après une mise à jour du SDK | F2 | `setting_sources=[]` ; test du vrai CLI avec témoin positif et négatif, dans `make check` et la CI | Seam 3 (critère 6, R-001) |
| D6 | Le test du critère 6 lui-même appelle l'API avec un vrai jeton (coût, fuite) ou lit la configuration du développeur | — | Identifiants retirés de l'environnement, `HOME` et `CLAUDE_CONFIG_DIR` vides, `ANTHROPIC_BASE_URL` vers un port fermé | Seam 3 |
| D7 | Course sur le livrable : l'agent (ou un processus) remplace `rapport.<fmt>` par un lien vers `/data/kanban.db` ou `/proc/self/environ` entre le contrôle et la lecture | F2, F5 | Ouverture `O_NOFOLLOW` et `fstat` régulier, contenu servi depuis ce descripteur ; `O_NONBLOCK` contre un FIFO | Seam 5 (critère 9) |
| D8 | Le bloc Typst ajouté par le filtre rouvre le contenu brut : un bloc ```` ```{=typst} ```` de l'agent passerait si l'ordre suppression → ajout s'inversait | F4 | Bloc constant, ajouté par un second filtre après le nettoyage ; sortie Typst seulement ; tests hostiles existants | Seam 1 (tests hostiles de `test_conversion.py`) |
| D9 | Déni de service par la conversion : un tableau sécable très long donne beaucoup de pages | F4 | Bornes existantes : 2 Mo en entrée, 60 s puis `kill`, une exécution à la fois | Tests de délai existants |
| D10 | Orchestrateur suspendu indéfiniment par un `resets_at` absurde (valeur du SDK ou de l'API) | F3 | Pause plafonnée à 24 h | Seam 4 (critère 7) |
| D11 | Une carte illisible fait échouer chaque passage : plus aucune carte ne tourne (indisponibilité) | F3 | Annulation d'un orphelin par `run.card_id`, sans lecture de carte | Seam 4 (critère 8) |
| D12 | Un nouveau module de l'orchestrateur importe le SDK sans que le contrat le voie (seule la liste explicite le protège) | — | Test de couverture du contrat | Seam 6 (critère 10) |

Risques acceptés, nouveaux ou précisés :
- **SSRF par résolution DNS** (choix A de la spec) : un nom public qui résout vers une adresse privée (ou un DNS rebinding) passe le garde. Remède : pare-feu de sortie du conteneur, hors périmètre.
- **Redirections** : le garde ne voit que l'URL demandée. Le CLI de Claude Code ne suit pas une redirection vers un autre hôte (il rend la nouvelle URL à l'agent, qui doit refaire un `WebFetch`, donc repasser par le garde) ; ce comportement du CLI n'est pas testé ici (il demanderait le réseau). S'il changeait, une page publique pourrait rediriger vers une adresse interne.
- **IPv6 globale qui route vers l'intérieur** (6to4 ou NAT64 vers une IPv4 publique, adresses IPv6 du réseau Docker si IPv6 y est activé) : non couverte au-delà des règles ci-dessus ; le réseau Docker du projet est en IPv4.
- Le refus de `..` comme sous-chaîne refuse aussi un nom de fichier légitime comme `a..b.md` dans un motif ; l'agent peut lister sans motif.
- `CLAUDE.md` du dossier n'est observable qu'avec un appel au modèle : il reste couvert par `setting_sources=[]` seul (spec).
- Course sur le livrable : `O_NOFOLLOW` ne protège que le dernier composant ; le dossier de la carte lui-même remplacé par un lien n'est pas couvert. L'agent n'a aucun outil qui crée un lien ni ne renomme un dossier (pas de `Bash`).
- `WebFetch` reste un canal d'exfiltration vers une URL publique (inchangé depuis l'étape 3, Q3).

## Changements d'architecture

Écarts entre ce plan et le code, notés par le développeur à chaque ticket.

- **Ticket 02 : largeurs proportionnelles avec plancher, pas `pandoc.ColWidthDefault`.** Le filtre `app/orchestrator/no_images.lua` fixe lui-même les largeurs (PDF et Word) au lieu de laisser des colonnes `auto`. Raison : avec `auto`, l'en-tête « Numéro » rend la colonne 1 aussi large que la colonne 2 (54,2 contre 53,4 pt), ce qui fait échouer le critère 2 de la spec (troisième case du ticket). Chaque colonne reçoit une part proportionnelle à sa cellule la plus longue, avec un plancher (son mot le plus long, en-tête compris, plus 2 caractères) puis renormalisation, pour qu'une colonne de texte long n'écrase pas les colonnes courtes. Le bloc Typst constant de sécabilité est ajouté par un second filtre, après le nettoyage des blocs bruts (D8).
- **Ticket 02 : attributs `typst:*` retirés (02-security-1).** Le premier filtre de `no_images.lua` retire de chaque élément (`Table`, `Div`, `Span`, `Figure`, `Header`, `Code`, `CodeBlock`, `Link`, `Cell`, `Row`, `TableHead`, `TableFoot`) tout attribut dont la clé commence par `typst:`, `tex:`, `latex:` ou `html:` : l'écrivain Typst les recopie en code évalué, ce qui contournait l'absence de contenu brut (M7).

## Décisions (validées par l'utilisateur le 2026-11-21)

1. **`fastapi` dans les contrats et leurs tests** : il reste dans les listes d'interdits (contrats de `pyproject.toml` et listes paramétrées de `tests/test_kanban_contracts.py`) ; il ne quitte que les dépendances. Aucun cas de test n'est retiré (le garde de l'étape tests refuse toute suppression).
2. **Lecture du PDF** : `pypdf` en dépendance de dev (ticket 01).
3. **Noms en `.localhost`** : refusés au ticket 03 (critère 5 mis à jour).
4. **Nom du module `path_guard`** : gardé ; seule sa docstring change.
