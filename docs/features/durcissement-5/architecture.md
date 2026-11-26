# Architecture : durcissement 5 (après l'étape 4)

Status: approved
Spec : [spec.md](spec.md) ; architecture de référence : [../kanban-etape-4-relecteur/architecture.md](../kanban-etape-4-relecteur/architecture.md) (seams 1 à 10, menaces R1 à R17) ; review d'origine : [../kanban-etape-4-relecteur/reviews/final-security-2.md](../kanban-etape-4-relecteur/reviews/final-security-2.md) ; architecture du projet : [../../architecture.md](../../architecture.md)

## Plan

Pas de nouveau module, pas de nouvelle signature publique. Chaque correctif va dans le module qui porte déjà la règle : le commentaire du juge dans `results.review_comment`, les notes et le `nonce` dans `charts.expand_charts`, la coupe des pages dans `conversion.render_pages`, la contrainte de dépendance dans `requirements.txt`. Ce qui change, ce sont des invariants et des refus (interface au sens large).

Un seul déplacement de responsabilité : la ligne d'omission des notes de graphiques (« … N autres blocs de graphique omis ») passe de `card_files.review_material` à `charts.expand_charts`. Raison : `expand_charts` seul sait quand il arrête de construire des notes ; la borne et sa ligne vivent donc au même endroit (locality). `review_material` ne coupe plus rien.

| Ticket proposé | Kind | Stories | Critères | Fichiers source | Security boundary | Blocked by |
|----------------|------|---------|----------|-----------------|-------------------|------------|
| 01 : rendu des pages borné en Python, noms inattendus ignorés, rapport hostile sur le rendu ; tests de durée indépendants de la charge | feature | 3, 4, 5, 9 | 3, 4, 5, 9 | `app/orchestrator/conversion.py` | **yes** | None |
| 02 : commentaire du juge sur une seule ligne quel que soit le séparateur ; redémarrage prouvé par `create_app` | feature | 1, 6 | 1, 6 | `app/orchestrator/results.py` | **yes** | None |
| 03 : notes de graphiques bornées à la construction, pluriel de la ligne d'omission, `nonce` vérifié | feature | 2, 7, 10 | 2, 7, 10 | `app/orchestrator/charts.py`, `app/orchestrator/card_files.py` | **yes** | None |
| 04 : contrainte `fonttools<4.69` dans `requirements.txt`, comparée par un test | tooling | 8 | 8 | `requirements.txt` | no | None |

Le critère 11 (tous les tests existants passent) s'applique à chaque ticket.

Ordre conseillé : 01 d'abord. Il rend les deux tests de durée indépendants de la charge ; chaque ticket suivant risque donc moins un faux refus. Ensuite 02, 03 et 04 dans n'importe quel ordre : leurs fichiers source sont disjoints. Les tickets 02 et 03 modifient tous deux `tests/test_judge_bounds.py`, à des tests différents ; l'usine traite un ticket à la fois, donc il n'y a pas de conflit.

Regroupements, et pourquoi :
- **Story 9 (tests de durée) dans le ticket 01.** Le correctif ne touche que des tests : un ticket à lui seul n'aurait aucun test rouge. Les deux tests visés sont dans `tests/test_review_material.py` et `tests/test_conversion.py`, que le 01 modifie déjà, et ils protègent la même chaîne (`_run`, tué au délai).
- **Story 5 (rapport hostile sur le rendu) dans le ticket 01.** Ses tests sont verts d'avance : la chaîne pandoc → Typst est partagée aujourd'hui. Les stories 3 et 4 fournissent les tests rouges.
- **Story 6 (redémarrage par `create_app`) dans le ticket 02.** Le comportement existe (nettoyage au démarrage) : test vert d'avance, caractérisation par l'entrée exposée (F-014). Il protège le juge (R14), comme la story 1, qui fournit les tests rouges.
- **Stories 2, 7 et 10 dans le ticket 03.** Les trois portent sur `expand_charts` et sa ligne d'omission.
- **Ticket 04 en `Kind: tooling`** (F-012, consigne de la session) : il touche `requirements.txt`.

### Fichiers touchés (liste fermée)

| Fichier | Nature | Ticket |
|---------|--------|--------|
| `app/orchestrator/conversion.py` | `render_pages` : noms de page filtrés par expression régulière ASCII, tri par numéro, coupe à `max_pages` avant l'omission des pages de plus de 3 Mo | 01 |
| `app/orchestrator/results.py` | `_flat` remplace par une espace chaque séparateur de ligne reconnu par `str.splitlines` | 02 |
| `app/orchestrator/charts.py` | `expand_charts` : `nonce` vérifié à l'entrée ; au plus `MAX_CHARTS` notes construites, puis une ligne d'omission accordée en nombre | 03 |
| `app/orchestrator/card_files.py` | `review_material` ne coupe plus les notes (la coupe et la ligne viennent de `expand_charts`) ; import de `MAX_CHARTS` retiré s'il ne sert plus | 03 |
| `requirements.txt` | ligne `fonttools<4.69` ajoutée | 04 |
| Tests modifiés | `tests/test_review_material.py::test_a_rendering_over_its_time_is_killed` et `tests/test_conversion.py::test_a_conversion_over_its_time_is_killed` (preuve par le PID du spy, voir seam 5) | 01 |
| Tests modifiés | `tests/test_judge_bounds.py::test_one_block_over_the_cap_is_counted_in_the_omission_line` (attente au singulier, voir plus bas) | 03 |
| Tests ajoutés | `tests/test_review_material.py` (01) ; `tests/test_judge_bounds.py`, `tests/test_orchestrator_review.py`, `tests/test_server_orchestrator.py` (02) ; `tests/test_charts.py`, `tests/test_judge_bounds.py` (03) ; `tests/test_deploy.py` (04) | 01 à 04 |

Inchangés : `ports.py` (`ReviewMaterial`, `PageRenderer` gardent leur forme), `reconciler.py`, `prompts.py` et les prompts, `server.py`, `http_app.py`, tout `app/kanban/`, `no_images.lua`, `chart_draw.py`, `pyproject.toml`, `uv.lock`, `Dockerfile`, CI, `Makefile`, `.gitleaks.toml`.

### Tests existants dont l'attente change (spec, pas affaiblissement)

- `tests/test_judge_bounds.py::test_one_block_over_the_cap_is_counted_in_the_omission_line` attend aujourd'hui « … 1 autres blocs de graphique omis ». Le critère 10 exige « … 1 autre bloc de graphique omis ». Le développeur change l'attente à l'étape « tests » du ticket 03 ; le test devient rouge, ce qui est voulu. L'assertion reste aussi stricte (égalité exacte) : F-002 est respecté.
- Les deux tests de durée (ticket 01) gardent leur nom et leur promesse : le processus lancé est tué après le délai. Seule la façon d'obtenir le PID change ; l'assertion devient plus sûre, pas plus lâche.

### Correspondance des stories

| Stories | Module |
|---------|--------|
| 1 | `results.review_comment` (fonction privée `_flat`), observé aussi par `Orchestrator.reconcile_once` |
| 2, 7, 10 | `charts.expand_charts` (et `card_files.LocalCardFiles.review_material`, qui le consomme) |
| 3, 4 | `conversion.render_pages` |
| 5 | `card_files.LocalCardFiles.review_material` → `conversion.render_pages` |
| 6 | `server.create_app` (lifespan, nettoyage des exécutions interrompues) |
| 8 | `requirements.txt`, `pyproject.toml` (`[tool.uv].constraint-dependencies`, lu seulement) |
| 9 | `conversion._run` (tué au délai), observé par `convert_report` et `review_material` |

## Interfaces

Aucune signature publique ne change.

### Ticket 01 : `render_pages(card_dir, *, timeout, max_pages=10, ppi=100) -> list[bytes]` (`app/orchestrator/conversion.py`)

Nouvel invariant : la liste rendue a au plus `max_pages` éléments, par numéro de page croissant, quoi que Typst ait écrit.

- Seuls les fichiers dont le nom correspond exactement à `page-<chiffres>.png` comptent. Le motif est `re.fullmatch(r"page-([0-9]+)\.png", name)` : `[0-9]` et non `\d`, car `\d` accepte les chiffres Unicode (`page-٣.png`, que `int` lit 3). `fullmatch` et non `match` avec `$`, car `$` accepte un saut de ligne final. Tout autre nom (`page-x.png`, `autre.png`, `page-1.png.tmp`, `page-.png`) est ignoré sans exception.
- Les pages retenues sont triées par `int(numéro)`, puis coupées à `max_pages`. L'omission des pages de plus de 3 Mo et des entrées qui ne sont pas des fichiers réguliers vient **après** la coupe : une page trop lourde ne laisse pas entrer la page 11. Le test existant `test_pages_come_in_order_and_a_page_over_three_megabytes_is_left_out` (4 pages, la 2 omise) reste vert.
- L'option Typst `--pages 1-<max_pages>` reste : la coupe Python s'y ajoute (défense en profondeur), elle ne la remplace pas.
- Deux numéros égaux (`page-1.png` et `page-01.png`) : les deux sont gardés, dans un ordre non défini entre eux, puis la coupe s'applique. Typst n'écrit pas ce cas, et le dossier temporaire est créé par le serveur hors de la carte ; il n'a pas besoin de règle à part.
- Story 9 : aucun code. `_run` tue déjà le processus sur `BaseException` et attend sa fin.

### Ticket 02 : `review_comment(result, *, retouch_count) -> str` (`app/orchestrator/results.py`)

Nouvel invariant : chaque critique occupe exactement une ligne, au sens de `str.splitlines`, quel que soit le texte du juge.

- `_flat` remplace par une espace chacun de ces caractères : `\n`, `\r`, `\v` (`\x0b`), `\f` (`\x0c`), `\x1c`, `\x1d`, `\x1e`, `\x85`, U+2028, U+2029. C'est la liste exacte des séparateurs de `str.splitlines`. Mécanisme conseillé : une table `str.maketrans` constante, appliquée par `str.translate`.
- Un caractère est remplacé par **une** espace : `\r\n` donne deux espaces, comme aujourd'hui (le test `test_line_breaks_in_a_critique_field_become_spaces` attend `"a b c  d"`). Ne pas utiliser `" ".join(text.splitlines())` : il fusionne `\r\n` et retire un séparateur final.
- `Critique` garde `str_strip_whitespace=True`. Python compte ces séparateurs comme espaces : en tête et en fin de champ, ils sont déjà retirés. Les tests les placent donc au milieu du texte.
- Story 6 : aucun code. `create_app` nettoie déjà les exécutions interrompues au démarrage (`Board.recover_interrupted_runs`).

### Ticket 03 : `expand_charts(markdown, *, target, nonce) -> ChartExpansion` (`app/orchestrator/charts.py`)

Nouveaux invariants :

1. **`nonce` vérifié à l'entrée**, avant toute lecture du Markdown, quel que soit `target` et même sans bloc `chart`. Forme acceptée : `re.fullmatch(r"[0-9a-f]{32}", nonce)`, soit la forme exacte de `secrets.token_hex(16)`. Sinon : `ValueError` avec un message fixe qui ne recopie pas la valeur (par exemple « nonce invalide »). Refusés : chaîne vide, 31 ou 33 caractères, `g` ou tout caractère non hexadécimal, majuscules (décision 1), `/`, `..`, saut de ligne final (`fullmatch`, pas `$`). Les deux appelants (`card_files.py`, `conversion.py`) passent déjà `secrets.token_hex(16)` ; le test existant `test_charts.py` utilise `"ab" * 16`, valide.
2. **Notes bornées à la construction.** `ChartExpansion.notes` contient au plus `MAX_CHARTS` notes de bloc, puis, s'il reste des blocs `chart`, une seule ligne d'omission : « … 1 autre bloc de graphique omis » pour 1, « … N autres blocs de graphique omis » pour N ≥ 2. Au-delà de `MAX_CHARTS`, `expand_charts` compte les blocs sans construire de note. Le Markdown réécrit ne change pas : chaque bloc au-delà de la limite reste remplacé par « Graphique N non dessiné : trop de graphiques, 10 au plus. ».
3. `review_material` ne coupe plus : il prend `expansion.notes` tel quel. Le résultat vu par le juge reste identique, au pluriel près (critère 2).

Le nombre de notes n'est pas un nouveau champ de `ChartExpansion` : la forme du dataclass ne change pas (pas de squelette, pas d'`AttributeError` dans un test rouge).

### Ticket 04 : `requirements.txt`

- Ligne ajoutée : `fonttools<4.69`, avec un commentaire court qui renvoie à `[tool.uv]` de `pyproject.toml`. `pip install -r requirements.txt` (Dockerfile) installe alors fonttools sous la même borne que `uv.lock`.
- `pyproject.toml` ne change pas. Le test **lit** `[tool.uv].constraint-dependencies` par `tomllib` (F-018) et exige que chaque contrainte figure à l'identique dans les lignes de code de `requirements.txt` (espaces retirées, nom en minuscules). Retirer la contrainte quand fonttools publiera ses roues demandera donc de la retirer des deux fichiers.

## Squelettes

Aucun fichier source nouveau, aucune fonction publique nouvelle. Rien à déclarer.

```factory-skeleton
```

## Seams

Seams de l'étape 4, réutilisés tels quels :

- **Seam 4 — `expand_charts` et `ChartSpec`** (fonctions pures, `tests/test_charts.py`). Ticket 03 :
  - `nonce` : chaque cas refusé du critère 7 (`""`, `"ab" * 15 + "a"`, `"ab" * 16 + "a"`, `"g" * 32`, `"AB" * 16`, `"../" + "a" * 29`, `"a" * 15 + "/" + "a" * 16`, `"ab" * 16 + "\n"`) lève `ValueError`, avec `target="image"` et `target="table"`, sur un Markdown sans bloc `chart` ; `"0123456789abcdef" * 2` passe. Attente d'exception écrite en `try/except` puis `raise AssertionError` (F-015).
  - Notes : `MAX_CHARTS + 5` blocs → `len(notes) == MAX_CHARTS + 1`, dernière note exacte « … 5 autres blocs de graphique omis » ; `MAX_CHARTS + 1` blocs → « … 1 autre bloc de graphique omis » ; `MAX_CHARTS` blocs → aucune ligne d'omission ; rapport de près de 2 Mo fait de blocs vides (```` ```chart ```` puis ```` ``` ````) → `MAX_CHARTS + 1` notes, la dernière donne le nombre exact des blocs restants (calculé dans le test : nombre de blocs moins `MAX_CHARTS`). Le Markdown réécrit garde « non dessiné » pour le bloc `MAX_CHARTS + 1`.
  - Mutations (F-016) : retirer le contrôle du `nonce` ; remplacer `fullmatch` par `match` (le cas `"\n"` final passe) ; retirer l'arrêt des notes ; retirer l'accord du singulier.
- **Seam 5 — `render_pages`, `LocalCardFiles.review_material`, `convert_report`** avec les vrais pandoc et Typst sur `tmp_path` ; faux `typst` par `fake_typst` de `tests/test_review_material.py` quand le test choisit les fichiers écrits. Ticket 01 :
  - Critère 3 : le faux `typst` écrit `page-1.png` à `page-12.png` (contenus distincts, `printf "p<n>"`), en ignorant `--pages`. `render_pages(..., max_pages=10)` et `review_material(1, "pdf")` rendent 10 pages, `p1` à `p10` dans l'ordre. Variante : pages écrites dans le désordre et numéros à zéros (`page-02.png`, `page-10.png`) → ordre numérique, pas alphabétique.
  - Critère 4 : le faux `typst` écrit `page-1.png`, `page-x.png`, `autre.png`, `page-٣.png` → une seule page, aucune exception. Le test attrape `ValueError` et lève `AssertionError` (F-015) : aujourd'hui `int("x")` lève `ValueError`, qui n'est pas une raison rouge acceptée.
  - Critère 5 (vert d'avance, `factory_green_ok(reason="la chaîne pandoc → Typst est partagée avec convert_report")`) : rapport hostile dans la carte : PNG déposés sous `chart.png` et `.graphiques-<32 zéros>/1.png`, image `data:image/png;base64,…`, image `http://127.0.0.1:<port>/x.png` (port du `listener` du test), bloc ```` ```{=typst} ```` avec `#read(...)`, bloc ```` ```chart ```` valide. `review_material(1, "pdf")` via `LocalCardFiles` ; un `wrap_tool` sur `typst` copie le `.typ` lu. Attendus : au moins une page ; la source Typst contient le texte témoin et une seule occurrence de `image(`, celle du graphique du serveur (son chemin n'est ni `chart.png` ni le dossier au nonce zéro) ; ni `#read` ni `data:` ; aucune connexion reçue sur le port. Les helpers `hostile_markdown`, `hostile_images`, `listener`, `no_connection` et `wrap_tool` de `tests/test_conversion.py` sont recopiés ou déplacés dans un module d'aide des tests (au choix du développeur, sans modifier les tests existants).
  - Critère 9 : voir « Tests de durée » ci-dessous.
  - Mutations (F-016) : retirer la coupe `[:max_pages]` ; remplacer `[0-9]+` par `\d+` (`page-٣.png` entre) ; revenir à `glob("page-*.png")` avec `int(path.stem[5:])` ; placer l'omission des pages lourdes avant la coupe (test : page 3 de plus de 3 Mo parmi 12 pages → toujours 9 pages, `p1`, `p2`, `p4` à `p10`).
- **Seam 6 — `review_comment`** (fonction pure). Ticket 02 : paramétré sur les dix séparateurs de la story 1 (liste écrite dans le test : c'est la liste de la spec). Pour chacun, un champ `"a<sep>2. [Page 9] faux"` dans `location`, `problem` et `fix` donne un commentaire de 2 lignes (`splitlines`), sans ligne qui commence par `2. `. Un test de couverture parcourt aussi tous les points de code (`range(0x110000)`, sauf les substituts) et, pour chaque caractère `c` tel que `len(("a" + c + "b").splitlines()) > 1`, vérifie que le commentaire garde 2 lignes : il échoue si Python ajoute un jour un séparateur. Mutation : retirer un séparateur de la table (critère 1).
- **Seam 8 — `Orchestrator.reconcile_once()` + `wait_idle()`**, `FakeRunner(review=…)` de `tests/orchestrator_fakes.py`, comme `tests/test_orchestrator_review.py`. Entrée exposée de la story 1 (F-014) : le juge rend `needs_fixes` avec une critique dont `problem` contient U+2028 puis `2. [Page 9] faux`, et une autre avec `\x85`. Le commentaire signé `reviewer` dans le fil a exactement 3 lignes (en-tête et deux critiques), aucune ne commence par `2. [Page 9]`.
- **Seam 9 — `create_app(env, runner=FakeRunner(), clock=…)`** avec `TestClient`, comme `tests/test_server_orchestrator.py` (`server_env`, `build_app`). Ticket 02, vert d'avance (`factory_green_ok(reason="le nettoyage au démarrage existe depuis l'étape 4 ; caractérisation par l'entrée exposée")`). Préparation : `open_board(tmp_path / "kanban.db")`, une carte créée par `user`, passée « En cours », puis `start_run("reviewer", id, "review")` (comme `tests/test_kanban_runs.py`, story 29), et le tableau fermé. Puis `with TestClient(build_app(server_env(tmp_path))) as client:` et lecture de la carte par `get_card` en MCP (`POST /mcp`, jeton `user`). Attendus : statut `in_review`, `failed` faux, dernier commentaire « Relecture interrompue : … » signé `reviewer`. Mutation : retirer l'appel du nettoyage au démarrage rend ce test rouge (et les tests du cœur restent verts : c'est ce que le test ajoute).
- **Seam 10 — fichiers du dépôt** (`tomllib`, texte), comme `tests/test_deploy.py`. Ticket 04 : `fonttools<4.69` présent dans `requirements.txt` ; chaque élément de `[tool.uv].constraint-dependencies` lu dans `pyproject.toml` figure dans `requirements.txt`. Mutations (F-016, F-018) : retirer la ligne de `requirements.txt` ; changer la contrainte de `pyproject.toml` en `fonttools<4.70` (le test lit la vraie valeur, donc il rougit).

### Tests de durée (ticket 01, story 9)

Cause probable des échecs sous charge : le faux `pandoc` écrit son PID (`echo $$ > pid`) puis dort ; quand la machine est chargée, le délai de 0,5 s tombe avant que le shell ait écrit le fichier. Le processus est bien tué, mais `pidfile.read_text()` lève `FileNotFoundError`. Le test dépend donc de la vitesse du shell, pas du code.

Forme retenue :
- Un spy sur `asyncio.create_subprocess_exec` (motif déjà utilisé dans `tests/test_review_material.py`) appelle la vraie fonction et garde chaque `Process` rendu. Le PID vient de l'objet `Process`, connu dès le lancement, et non d'un fichier écrit par le script.
- Le faux `pandoc` reste `exec sleep 30`, sans fichier de PID.
- Délai porté à 2 s : le lancement de `pandoc` a lieu bien avant, même sous charge, et la durée du test reste courte.
- Attendus : la conversion lève `ConversionError` (ou `DeliveryError` par `review_material`) ; au moins un processus a été lancé ; pour chacun, `returncode` n'est pas `None` et `os.kill(pid, 0)` lève `ProcessLookupError`.
- Mutation (F-016) : retirer `process.kill()` dans `_run` rend les deux tests rouges (le processus dort encore). À rejouer par le développeur et par le reviewer.
- Preuve de la story 9 : le développeur lance deux fois la suite en parallèle (par exemple `make test & make test; wait`, au moins 5 fois) et cite le résultat dans son rapport.
- Les noms des deux tests ne changent pas. Si le garde de l'étape « tests » les compte comme nouveaux et verts, ils portent `factory_green_ok(reason="test de durée réécrit : le code tue déjà le processus")`.

Tests verts d'avance attendus (F-010) : critère 5 (rapport hostile sur le rendu) ; critère 6 (redémarrage par `create_app`) ; `autre.png` ignoré (le motif `page-*.png` l'écarte déjà) ; `nonce` valide accepté ; `MAX_CHARTS` blocs sans ligne d'omission ; les deux tests de durée réécrits.

## Menaces

Modèle de menaces de la fonctionnalité (skill security-threat-model). Il complète celui de l'étape 4 (R1 à R17), dont les frontières restent : F3 orchestrateur → tableau ; F4 `rapport.md` → pandoc et Typst ; F8 blocs `chart` de l'agent → serveur ; F9 juge → orchestrateur ; F10 commentaire du juge → réalisateur suivant. Aucune frontière nouvelle.

| # | Menace | Frontière | Protection | Test |
|---|--------|-----------|------------|------|
| H1 | Juge détourné (injection dans le rapport) qui écrit `\v`, `\f`, `\x1c`-`\x1e`, `\x85`, U+2028 ou U+2029 dans une critique : fausse critique numérotée ou faux en-tête (« Relecture satisfaisante ») dans un commentaire signé `reviewer`, lu par l'utilisateur et le réalisateur suivant | F9, F10 | `_flat` remplace tous les séparateurs de `str.splitlines` ; test de couverture sur tous les points de code ; le verdict seul décide de la suite (R1, R3 tiennent) | Seams 6 et 8 (critère 1) |
| H2 | Rapport de 2 Mo fait de blocs ```` ```chart ```` vides : environ 146 000 notes construites puis jetées (CPU, mémoire) à chaque relecture | F8 | Au-delà de `MAX_CHARTS`, les blocs sont comptés, pas décrits ; `rapport.md` ≤ 2 Mo (inchangé) | Seam 4 (critère 2) |
| H3 | Coût du juge qui dépend d'une seule option de Typst : une régression de `--pages` (mise à jour de Typst, changement d'argument) joint des dizaines de pages | F4, F9 | Coupe Python à `max_pages`, en plus de `--pages` ; page de plus de 3 Mo omise après la coupe | Seam 5 (critère 3) |
| H4 | Fichier au nom inattendu dans le dossier des pages (`page-x.png`) : `ValueError` non prévue, relecture en échec (« Relecture impossible ») sans raison utile | F4 | Motif `fullmatch` ASCII ; tout autre nom ignoré | Seam 5 (critère 4) |
| H5 | Les chaînes de conversion du livrable et du rendu divergent un jour : une image de l'agent (`chart.png`, faux dossier de graphiques, `data:`, URL locale) ou du Typst brut entre dans les pages vues par le juge, ou le rendu ouvre une connexion locale (SSRF) | F4, F9 | Filtre `no_images.lua` et liste exacte `KANBAN_IMAGES` partagés (R5, R10) ; désormais prouvé aussi sur le chemin du rendu | Seam 5 (critère 5) |
| H6 | Régression du nettoyage au démarrage invisible tant que seuls le cœur et `reconcile_once` sont testés : une carte bloquée « En cours » après un redémarrage pendant une relecture | F3 | Test par `create_app` (entrée exposée, F-014) | Seam 9 (critère 6) |
| H7 | Un futur appelant passe à `expand_charts` un `nonce` venu de l'agent : `../` dans les noms d'image `.graphiques-<nonce>/N.png`, donc une image hors du dossier admise par le filtre ; ou, dans `conversion._convert`, `mkdir` puis `rmtree` d'un chemin choisi par l'agent | F8, F4 | `nonce` refusé hors de `[0-9a-f]{32}` (`fullmatch`), avant tout traitement ; `_convert` appelle `expand_charts` avant `mkdir`, donc le même `nonce` est vérifié avant toute écriture | Seam 4 (critère 7) |
| H8 | L'image Docker installe un fonttools que les tests n'ont jamais vu (`pip` ignore `[tool.uv]`) : comportement de matplotlib différent en production | Chaîne d'approvisionnement | `fonttools<4.69` dans `requirements.txt`, comparé à `pyproject.toml` par un test qui lit la vraie configuration | Seam 10 (critère 8) |
| H9 | Tests de durée instables : la tentation de les assouplir ou de les sauter retire la preuve que le processus est tué au délai (R6, déni de service par la conversion) | F4 | PID tiré du `Process`, délai de 2 s, mutation `process.kill()` rejouée ; aucun `skip` (F-002) | Seam 5 (critère 9) |
| H10 | La ligne d'omission recopie du texte de l'agent | F8, F9 | Phrase fixe et un nombre calculé par le serveur ; aucun texte du bloc | Seam 4 (critères 2, 10) |

Risques acceptés, inchangés ou précisés :
- **R15 (sauvegarde de `/data/kanban.db` avant un déploiement)** : hors périmètre (spec). La sauvegarde de chaque nuit et la sauvegarde manuelle avant une fusion restent la protection.
- **Mineures du durcissement 4** (classes glob `[.][.]`, IPv6 SIIT, liste blanche des attributs Lua, pare-feu de sortie du conteneur) : hors périmètre, ticket à part.
- **Séparateurs visuels hors `splitlines`** (U+0085 est couvert ; tabulations, espaces de largeur nulle, caractères de direction U+202E) : ils ne créent pas de ligne au sens de `splitlines`. Un client peut encore afficher un texte trompeur sur la même ligne. Le verdict seul décide, et le commentaire reste signé `reviewer` (R3).
- **Majuscules hexadécimales refusées dans le `nonce`** (décision 1) : aucun appelant n'en produit.

## Changements d'architecture

Écarts entre ce plan et le code, notés par le développeur à chaque ticket.

## Décisions (prises par l'architecte, à confirmer par la session principale)

1. **`nonce` en minuscules seulement** (`[0-9a-f]{32}`) : c'est la forme exacte de `secrets.token_hex(16)`, seule source du `nonce` ; une forme unique évite deux noms de dossier pour le même nonce.
2. **Ligne d'omission construite par `expand_charts`**, non par `review_material` : la borne et sa ligne au même endroit. La forme de `ChartExpansion` ne change pas.
3. **Coupe des pages avant l'omission des pages lourdes** : « les `max_pages` premières pages » s'entend par numéro, pas par pages réellement jointes.
4. **Tests de durée : PID tiré du spy, délai de 2 s**, sans changement de code.
5. **Story 9 dans le ticket 01, stories 5 et 6 rattachées à des tickets qui ont des tests rouges** (même raisonnement qu'au durcissement 4).
