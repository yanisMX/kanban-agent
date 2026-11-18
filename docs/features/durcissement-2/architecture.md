# Architecture : durcissement 2 (avant l'étape 3)

Status: approved
Spec : [spec.md](spec.md)

## Plan
Pas de nouveau module, pas de nouveau fichier source. Trois tickets indépendants, dans le cœur et l'adaptateur SQLite. L'architecture de l'étape 1 (`docs/features/kanban-etape-1-mcp/architecture.md`) reste la référence pour les modules, les ports et l'ordre des contrôles (acteur → forme → existence → verrou → règle ; un refus n'écrit rien).

| Ticket proposé | Critères | Stories | Fichiers source modifiés | Security boundary |
|----------------|----------|---------|--------------------------|-------------------|
| 01 : bornes et messages bornés de `start_run` / `finish_run` | 1, 2 | 1, 2 | `app/kanban/board.py` | yes |
| 02 : liste des champs inconnus plafonnée, budget MCP accepté | 3, 6 | 3, 5 | `app/kanban/board.py` (critère 6 : aucun, test seul) | yes |
| 03 : dates lues d'une seule façon, démarrage robuste | 4, 5 | 4 | `app/kanban/sqlite_store.py`, `app/kanban/model.py`, `app/kanban/board.py` | no |

Le critère 7 s'applique aux trois tickets : `make check` vert, aucun test existant modifié.

Fichiers source que la fonctionnalité modifie, et rien d'autre :
- `app/kanban/board.py` : `_clip`, `Board.update_card`, `Board.start_run`, `Board.finish_run`, `Board.recover_interrupted_runs`.
- `app/kanban/sqlite_store.py` : `_card`, `_comment`, `_run`, `_parse_datetime`.
- `app/kanban/model.py` : `Run.started_at`.

`app/kanban/mcp_server.py` n'est pas modifié. Les tests nouveaux vont dans des fichiers `tests/test_kanban_*.py` (nouveau fichier conseillé par ticket, par exemple `tests/test_kanban_run_bounds.py`, `tests/test_kanban_unknown_fields.py`, `tests/test_kanban_dates.py`).

## Interfaces
Aucune signature publique de `Board`, `open_board` ou `create_server` ne change. Ce qui change dans l'interface (au sens large : invariants, erreurs, messages) :

### Ticket 01 : `Board.finish_run` et `Board.start_run` (`app/kanban/board.py`)
- Nouvelles constantes privées : `_MAX_COST_USD = 1_000` et `_MAX_DURATION_MS = 604_800_000` (7 jours).
- `finish_run` ajoute deux refus `InvalidInput`, avant l'ouverture de la transaction (donc sans écriture) : `cost_usd > 1000` et `duration_ms > 604_800_000`. Les bornes elles-mêmes (`1000`, `1000.0`, `604_800_000`) sont acceptées.
- Ordre des contrôles du coût : type (booléen ou non numérique) → fini (`float` seulement : `math.isfinite` sur un `int` géant lèverait `OverflowError`) → négatif → borne haute. Une comparaison `int > 1000` ne déborde jamais, quelle que soit la taille de l'entier : `10**400` et `2**63` sont refusés par la borne avant d'atteindre SQLite. Mettre des parenthèses explicites autour du test `isinstance(...) and not math.isfinite(...)` (relevé mineur de la revue 02-5).
- Ordre des contrôles de la durée : type (booléen ou non entier) → négatif → borne haute.
- Les messages de `start_run` (`kind`) et `finish_run` (`status`, `cost_usd`, `duration_ms`) citent la valeur reçue par `_clip`, avec la même forme que les filtres : `{_clip(valeur)!r}`. Conséquence voulue : une valeur numérique est désormais citée entre guillemets (`'1.5'`), comme une chaîne. Les messages gardent leur texte actuel (« Coût invalide : … Un nombre positif ou nul est attendu. ») ; le refus par borne haute nomme la borne, par exemple « Coût invalide : '1000.5'. Un nombre de 0 à 1000 est attendu. » et « Durée invalide : '604800001'. Un entier de 0 à 604800000 ms (7 jours) est attendu. ».
- `_clip` ne lève jamais : `str()` d'un entier de plus de 4 300 chiffres lève `ValueError` en Python 3.11+ (limite `sys.int_info.str_digits_check_threshold`). `_clip` intercepte ce `ValueError` et renvoie un texte fixe court (par exemple « (nombre trop long) »). Voir la question ouverte 1.

### Ticket 02 : `Board.update_card` (`app/kanban/board.py`)
- La liste des champs inconnus cite au plus `_MAX_ERRORS` (10) noms, chacun passé par `_clip`, dans l'ordre de `changes`. Au-delà, elle se termine par `, … N autres omis`, où N est le nombre de noms non cités. Avec exactement 10 noms, rien n'est omis et le suffixe est absent. La suite du message (« Champs modifiables : … ») ne change pas.
- Forme : `Champ non modifiable ou inconnu : a, b, …(10 noms), … 990 autres omis. Champs modifiables : title, description, params, workflow_override, max_budget_usd.`
- Le critère 6 ne change aucun code : l'outil `create_card` (`app/kanban/mcp_server.py`, `max_budget_usd: StrictFloat | StrictInt | None`) accepte déjà `2` et `0.5`. Le test est vert d'avance et porte `factory_green_ok(reason="caractérisation : le type strict du ticket 02 de durcissement-etape-1 accepte déjà 2 et 0.5")`.

### Ticket 03 : lecture des dates (`app/kanban/sqlite_store.py`, `app/kanban/model.py`, `app/kanban/board.py`)
- `_parse_datetime(value)` reste la seule façon de lire une date en base : `_card` (`created_at`, `updated_at`), `_comment` (`created_at`) et `_run` (`started_at`, `ended_at`) l'appellent. Une date sans fuseau est lue comme UTC. Pour une carte ou un commentaire, une date illisible lève toujours (hors périmètre de la spec).
- Seule exception tolérée : `runs.started_at`. `_run` lit une valeur illisible (`ValueError` ou `TypeError` de `fromisoformat`, par exemple `"pas une date"` ou un BLOB) comme `None`, sans lever.
- `app/kanban/model.py` : `Run.started_at` passe de `datetime` à `datetime | None`. Docstring : « `None` si la date enregistrée est illisible ; une exécution ouverte par le serveur a toujours une date. » `start_run` renvoie toujours une date.
- `Board.recover_interrupted_runs` : si `run.started_at is None`, la durée enregistrée est `0` (inconnue, plutôt qu'inventée) ; sinon le calcul actuel `max(elapsed, 0)`. L'exécution passe en `failed`, la carte reçoit le badge `interrupted`, comme pour toute exécution interrompue. `save_run` ne réécrit pas `started_at` : la valeur illisible reste en base, telle quelle (trace de l'anomalie).
- `finish_run` sur une exécution à `started_at` illisible fonctionne comme sur une autre (il n'utilise pas la date de début).

Fichiers de squelette autorisés pour le test writer : aucun, aucun fichier source n'est créé.

```factory-skeleton
```

## Seams
- Seam 1 : `open_board(":memory:")` puis les méthodes publiques de `Board`. Critères 1, 2, 3.
- Seam 2 : `open_board(<fichier dans tmp_path>)` avec des lignes `cards`, `comments` ou `runs` réécrites en SQL brut par le test (même technique que `seed_running_run` dans `tests/test_kanban_naive_dates.py`). Critères 4 et 5 : lecture par `get_card`, `list_cards`, `recover_interrupted_runs`.
- Seam 3 : `create_server(env)` avec `call_tool` en mémoire (comme `tests/test_kanban_mcp.py`). Critère 3 (outil `update_card` avec des milliers de clés inconnues dans `changes`, F-014 : c'est l'entrée exposée du refus), critère 4 (« au démarrage » : `create_server` sur un fichier dont une exécution `running` a un `started_at` non ISO ne lève pas, puis la carte est en Échec `interrupted`), critère 6.
- `start_run` et `finish_run` ne sont exposés par aucun adaptateur aujourd'hui : leur entrée exposée est `Board` lui-même (seam 1). F-014 sera à appliquer à l'étape 3 sur l'adaptateur des orchestrateurs.

Cas limites que les tests doivent couvrir :
- Critère 1 : `cost_usd` à `1000`, `1000.0` acceptés ; `1000.01`, `1001`, `1e308`, `10**400`, `2**63` refusés ; `duration_ms` à `604_800_000` accepté ; `604_800_001`, `2**63`, `10**400` refusés. Chaque refus : `InvalidInput`, l'exécution reste `running`, la carte reste sans Échec (helper `assert_run_still_open` de `tests/test_kanban_strict_types.py` en exemple).
- Critère 2 : une valeur de 51 caractères ou plus est coupée à 50 puis `…` ; une valeur courte reste intacte ; pour `cost_usd` et `duration_ms`, un entier hors borne de plus de 50 chiffres sert d'entrée longue.
- Critère 3 : 11 noms inconnus → 10 cités et « … 1 autres omis » (forme imposée par la spec, même au singulier) ; 10 noms → aucun suffixe ; 1 000 noms → message court (borne raisonnable, par exemple moins de 1 000 caractères), au seam 1 et au seam 3.
- Critère 4 : `started_at` à `"pas une date"`, `""` et un BLOB ; le nettoyage renvoie l'exécution en `failed` avec `duration_ms == 0`, la carte a `failure_reason == "interrupted"`, un second nettoyage renvoie `[]`.
- Critère 5 : `created_at` et `updated_at` d'une carte, `created_at` d'un commentaire, écrits sans fuseau en SQL brut, sont relus avec `tzinfo` UTC et la même heure murale.

Les tests rouges attendent un refus par `try/except` + `raise AssertionError(...)`, jamais `pytest.raises` (F-015).

## Menaces
Frontières franchies : arguments des outils MCP produits par un LLM (E1) ; fichier SQLite lisible et modifiable par les processus locaux de l'utilisateur (E3) ; à l'étape 3, données des orchestrateurs vers `start_run` et `finish_run` (E4, pas encore exposée).

| Menace | Entrée | Réponse | Critère, seam |
|--------|--------|---------|---------------|
| Déni de service ou transaction plantée par un coût ou une durée démesurés (`OverflowError` dans SQLite, entier > 2^63) | E4 | Bornes hautes contrôlées avant la transaction | 1, seam 1 |
| Télémétrie de coût faussée (coût aberrant qui fausserait un futur cumul budgétaire) | E4 | Borne de 1 000 USD par exécution | 1, seam 1 |
| Amplification d'un message d'erreur par une valeur longue (contexte du LLM appelant saturé, journaux gonflés) | E1, E4 | `_clip` sur toute valeur citée ; liste des champs inconnus plafonnée à 10 | 2, 3, seams 1 et 3 |
| Exception non métier qui traverse vers le client (`ValueError` de `str()` sur un entier de plus de 4 300 chiffres, dans `_clip`) | E4 | `_clip` ne lève jamais | 1, seam 1 (question ouverte 1) |
| Serveur qui ne démarre plus à cause d'une ligne `runs` corrompue (`started_at` non ISO) | E3 | Lecture tolérante de `started_at` seulement ; l'exécution est nettoyée | 4, seams 2 et 3 |
| Dates incohérentes (date sans fuseau lue comme locale, comparaisons naïves/aware qui lèvent `TypeError`) | E3 | Toutes les lectures passent par `_parse_datetime` | 5, seam 2 |
| Régression du type strict du budget à l'entrée MCP | E1 | Test de caractérisation par `create_server` | 6, seam 3 |

Risques acceptés, inchangés : une date illisible dans `cards` ou `comments` fait encore échouer la lecture de cette carte (spec, hors périmètre ; la base n'est écrite que par le serveur) ; le refus Pydantic du SDK pour un budget mal typé garde son format ; le `CHECK` de la base sur le budget attend l'étape 2. La durée calculée par le nettoyage n'est pas bornée par `_MAX_DURATION_MS` : elle vient de l'horloge du serveur, pas d'un appelant.

## Changements d'architecture
Écarts entre ce plan et le code, notés par le software engineer à chaque ticket.

## Questions tranchées
Toutes tranchées par l'élève le 2026-11-18 ; la recommandation est retenue pour chacune.

1. `_clip` doit-il intercepter le `ValueError` levé par `str()` sur un entier de plus de 4 300 chiffres (`10**5000` en `cost_usd`) ? La spec ne cite que `10**400`, qui passe. Recommandation : oui, dans le ticket 01, avec un cas limite `10**5000` refusé par `InvalidInput` ; c'est la même famille de bug que l'`OverflowError` et cela coûte trois lignes.
2. Durée enregistrée par le nettoyage quand `started_at` est illisible. Recommandation : `0`, documenté comme « inconnue » ; inventer une date de début (époque Unix, date du jour) fausserait la télémétrie.
3. `Run.started_at` devient `datetime | None` : faut-il plutôt garder `datetime` et remplacer la valeur illisible par une date de repli dans l'adaptateur ? Recommandation : non, `None` rend l'anomalie visible au type et dans le cœur. Aucun code ni test existant ne lit `started_at` hors du nettoyage.
4. Accord grammatical de « … N autres omis » pour N = 1. Recommandation : garder la forme de la spec telle quelle, comme `_describe` le fait déjà (« … 1 autres erreurs omises »), pour un format unique et testable. Décision : forme de la spec gardée, « … 1 autres omis » compris.
