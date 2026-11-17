# Architecture : Kanban agentique, étape 1 (serveur MCP stdio + SQLite)

Status: approved
Spec : [spec.md](spec.md) ; vision : [../kanban-vision/spec.md](../kanban-vision/spec.md) ; langue du domaine : [GLOSSARY.md](../../../GLOSSARY.md)

## Plan

Un nouveau paquet `app/kanban/`, à côté de `app/main.py`, qui n'y touche pas. Trois couches, de l'intérieur vers l'extérieur :

```
Claude Code / MCP Inspector
        │  JSON-RPC sur stdio (arguments produits par un LLM : non fiables)
        ▼
app/kanban/mcp_server.py      adaptateur MCP : env → acteur, 6 outils, erreurs métier → ToolError
        │  Board.<opération>(actor, ...)
        ▼
app/kanban/board.py           cœur : Board (règles, validation, machine à états, verrou, acteur)
app/kanban/model.py           types : littéraux, modèles Pydantic des cartes, commentaires, exécutions
app/kanban/errors.py          erreurs métier
        │  Store / Transaction (port, Protocol)
        ▼
app/kanban/sqlite_store.py    adaptateur SQLite : schéma, WAL, BEGIN IMMEDIATE, SQL paramétré ; open_board()
        │
        ▼
fichier SQLite (KANBAN_DB) ou ":memory:"
```

Le cœur (`model`, `errors`, `board`) n'importe ni `sqlite3`, ni `mcp`, ni `os`, ni rien d'entrée-sortie (F-006) ; un contrat import-linter le vérifie. Il voit le stockage à travers un port (`Store`, `Transaction`) dont l'unique adaptateur est SQLite. Ce port n'a qu'un adaptateur : il existe pour la règle F-006 et pour que la règle « vérifier puis écrire » s'exprime dans le cœur sous la forme `with store.transaction(write=True)`, pas parce que quelque chose varie derrière lui. Les tests ne le traversent pas : ils passent par `Board`, construit par `open_board(":memory:")` ou sur un fichier.

Ordre des tickets proposé (le main session les écrit avec to-tickets) :

| # | Ticket | Kind | Stories | Security boundary |
|---|--------|------|---------|-------------------|
| 00 | Types d'interface et squelettes : `app/kanban/__init__.py`, `model.py`, `errors.py`, squelettes de `board.py`, `sqlite_store.py`, `mcp_server.py` | prep | 22, 23 | no |
| 01 | Contrats import-linter (cœur pur, `app.main` et `app.kanban` indépendants, `sqlite_store` sans `mcp`) ; dépendances explicites `mcp>=2.3,<3` et `pydantic>=2` dans `[project]`, `uv.lock` régénéré | tooling | 22, 25 | no |
| 02 | Créer, lister, lire une carte ; schéma `cards`/`comments`/`runs` ; persistance ; WAL | feature | 1–7, 21, 22, 23, 24, 33 | **yes** |
| 03 | Modifier une carte (revalidation, champs interdits, colonnes autorisées, budget) | feature | 8, 9, 10, 17, 29 | **yes** |
| 04 | Déplacer une carte : machine à états, rejets, Échec `too_many_rejections`, acquittement | feature | 11–14, 27, 28 | no |
| 05 | Commenter une carte (auteur = acteur, ordre chronologique) | feature | 7, 15, 16 | **yes** |
| 06 | Exécutions : ouvrir, clôturer, nettoyer ; verrou ; ouverture concurrente | feature | 30, 31, 32 | **yes** |
| 07 | Adaptateur MCP : `create_server`, 6 outils, identité par l'environnement, refus de démarrer, nettoyage au démarrage, traduction des erreurs ; `python -m app.kanban` | feature | 16, 18, 19, 20, 31 | **yes** |
| 08 | README : section serveur MCP, branchement sur Claude Code, badge CI ; `.gitignore` des fichiers de base | docs | 20, 26 | no |

Chemin critique : 00 → 01 → 02 → (03, 04, 05, 06 dans n'importe quel ordre, tous sur `board.py` et `sqlite_store.py`, donc en série) → 07 → 08. La CI (story 25, critère 14 pour la partie `pytest`) existe déjà : `make check` tourne à chaque push depuis le socle ; les tests du paquet y entrent sans changement.

Correspondance des stories :

| Stories | Module |
|---------|--------|
| 1–5, 9, 17 (validation) | `model.py` (formes) + `Board.create_card` / `Board.update_card` (validation) |
| 6, 7 | `Board.list_cards`, `Board.get_card` |
| 8, 10, 29 | `Board.update_card` |
| 11–14, 27, 28 | `Board.move_card` |
| 15, 16 | `Board.add_comment` (auteur = acteur reçu) ; `mcp_server` (acteur = `KANBAN_ACTOR`, aucun argument d'auteur) |
| 18, 19, 20 | `mcp_server.create_server` (6 outils, descriptions, pas de suppression ni d'exécutions) |
| 21, 24, 33 | `sqlite_store.open_board` (fichier, schéma, WAL) |
| 22, 23 | Découpage cœur / adaptateurs ; chaque opération de `Board` reçoit `actor` |
| 25, 26 | CI existante ; ticket 08 (README) |
| 30, 32 | `Board.start_run`, `Board.finish_run` ; verrou vérifié par `update_card` et `move_card` |
| 31 | `Board.recover_interrupted_runs`, appelé par `mcp_server.create_server` |

## Interfaces

### `app/kanban/model.py` — types (ticket 00, `Kind: prep`)

Littéraux (alias de module, sans appel) :

```python
Actor = Literal["user", "triage", "worker", "reviewer"]
Role = Literal["report"]
Status = Literal["todo", "in_progress", "needs_info", "in_review", "done"]
FailureReason = Literal["error", "budget_exceeded", "max_turns", "too_many_rejections", "interrupted"]
RunKind = Literal["triage", "work", "review"]
RunStatus = Literal["running", "success", "failed", "budget_exceeded", "max_turns"]
TaskType = Literal["create_report", "benchmark", "market_study", "case_study"]
Depth = Literal["summary", "in_depth"]
OutputFormat = Literal["md", "pdf", "docx"]
```

Modèles Pydantic (les contraintes vont dans le corps des classes, `Field(...)` et `model_config = ConfigDict(...)` y sont permis par le contrôle des tickets de préparation ; un alias de module qui contient un appel, comme `Annotated[..., Field(discriminator=...)]`, ne l'est pas) :

| Modèle | Champs | Contraintes |
|--------|--------|-------------|
| `ReportParams` | `task_type: TaskType`, `subject: str`, `goal: str`, `audience: str`, `depth: Depth`, `output_format: OutputFormat` | `extra="forbid"`, `str_strip_whitespace=True` ; chaque texte 1 à 1 000 caractères. |
| `NewCard` | `role: Role`, `title: str`, `description: str`, `params: ReportParams`, `workflow_override: str \| None = None`, `max_budget_usd: float \| None = None` | `extra="forbid"`, `str_strip_whitespace=True` ; `title` 1 à 200, `description` 1 à 10 000, `workflow_override` 1 à 10 000 s'il est fourni ; `max_budget_usd` > 0 et fini (`allow_inf_nan=False`). Forme d'entrée de `create_card`. |
| `CardDraft` | tous les champs de `Card` sauf `id` | Ce que le cœur remet au port pour insertion. |
| `Card(CardDraft)` | `id: int`, `role: Role`, `title`, `description`, `status: Status`, `failed: bool`, `failure_reason: FailureReason \| None`, `revision_count: int`, `workflow_override: str \| None`, `max_budget_usd: float \| None`, `params: ReportParams`, `created_at: datetime`, `updated_at: datetime` | Horodatages UTC avec fuseau. Invariant : `failed` ⇔ `failure_reason is not None`. |
| `Comment` | `id: int`, `card_id: int`, `author: Actor`, `body: str`, `created_at: datetime` | |
| `CardDetail(Card)` | `comments: list[Comment]` | Commentaires par `id` croissant (ordre d'insertion = ordre chronologique). |
| `Run` | `id: int`, `card_id: int`, `kind: RunKind`, `status: RunStatus`, `cost_usd: float \| None`, `duration_ms: int \| None`, `session_id: str \| None`, `started_at: datetime`, `ended_at: datetime \| None` | `cost_usd`, `duration_ms`, `ended_at` renseignés dès que `status != "running"`. |

Le modèle de modification (`CardChanges` : `title`, `description`, `params`, `workflow_override`, `max_budget_usd`, tous facultatifs, `extra="forbid"`) peut vivre dans `model.py` ou rester privé à `board.py` ; il n'est pas une interface. Quand un deuxième rôle arrivera, `NewCard` deviendra une union discriminée sur `role` (un modèle par rôle) dans le code d'implémentation, pas dans un ticket de préparation.

### `app/kanban/errors.py` — erreurs métier (ticket 00)

Classes vides, toutes filles de `KanbanError(Exception)`. Le message (`str(exc)`) est en français, destiné à un humain ou à un modèle, et ne contient ni SQL, ni chemin, ni trace.

| Erreur | Levée quand | Message attendu (contenu minimum) |
|--------|-------------|-----------------------------------|
| `InvalidInput` | Donnée invalide : rôle, type de tâche, format, profondeur, statut, type ou statut d'exécution hors liste ; champ obligatoire manquant ; texte vide ou trop long ; champ inconnu ou non modifiable (`status`, `revision_count`, `failed`, `failure_reason`, `role`, `id`…) ; modification vide ; budget ≤ 0 ou non fini ; coût ou durée négatifs. | Le ou les champs en cause et la règle (valeurs permises, longueur maximale). |
| `UnknownActor` | Acteur hors de `Actor`, au démarrage du serveur ou à l'entrée d'une opération. | Les acteurs connus. |
| `CardNotFound` | Identifiant de carte inconnu. | L'identifiant. |
| `RunNotFound` | Identifiant d'exécution inconnu. | L'identifiant. |
| `TransitionRefused` | Déplacement hors de la machine à états. | Statut actuel, statut demandé, et la liste des statuts possibles depuis l'état actuel. |
| `EditRefused` | Modification d'une carte hors « À faire », « Besoin de précisions » ou Échec. | Le statut actuel et les cas où la modification est permise. |
| `CardLocked` | Déplacement, modification ou ouverture d'exécution sur une carte qui a une exécution `running`. | Que la carte est verrouillée par l'exécution n° X. |
| `CardFailed` | Ouverture d'exécution sur une carte en Échec. | La raison d'Échec et le remède (acquittement). |
| `RunNotRunning` | Clôture d'une exécution déjà clôturée. | Son statut actuel. |

### `app/kanban/board.py` — le cœur (squelette au ticket 00, implémenté aux tickets 02 à 06)

```python
class Transaction(Protocol):  # port, interne au paquet
    def get_card(self, card_id: int) -> Card | None: ...
    def find_cards(self, status: Status | None, role: Role | None) -> list[Card]: ...
    def insert_card(self, draft: CardDraft) -> Card: ...
    def save_card(self, card: Card) -> None: ...
    def comments_of(self, card_id: int) -> list[Comment]: ...
    def insert_comment(self, card_id: int, author: Actor, body: str, at: datetime) -> Comment: ...
    def get_run(self, run_id: int) -> Run | None: ...
    def running_run(self, card_id: int) -> Run | None: ...
    def running_runs(self) -> list[Run]: ...
    def insert_run(self, card_id: int, kind: RunKind, at: datetime) -> Run: ...
    def save_run(self, run: Run) -> None: ...


class Store(Protocol):
    def transaction(self, *, write: bool) -> AbstractContextManager[Transaction]: ...
    def close(self) -> None: ...


def parse_actor(value: str | None) -> Actor: ...  # UnknownActor si absent ou inconnu


class Board:
    def __init__(self, store: Store) -> None: ...
    def create_card(self, actor: str, data: Mapping[str, Any]) -> Card: ...
    def list_cards(
        self, actor: str, *, status: str | None = None, role: str | None = None
    ) -> list[Card]: ...
    def get_card(self, actor: str, card_id: int) -> CardDetail: ...
    def update_card(self, actor: str, card_id: int, changes: Mapping[str, Any]) -> Card: ...
    def move_card(self, actor: str, card_id: int, status: str) -> Card: ...
    def add_comment(self, actor: str, card_id: int, body: str) -> Comment: ...
    def start_run(self, actor: str, card_id: int, kind: str) -> Run: ...
    def finish_run(
        self,
        actor: str,
        run_id: int,
        *,
        status: str,
        cost_usd: float,
        duration_ms: int,
        session_id: str | None = None,
    ) -> Run: ...
    def recover_interrupted_runs(self, actor: str) -> list[Run]: ...
    def close(self) -> None: ...
```

Les arguments sont des `str` et des `Mapping` bruts, pas des modèles déjà validés : c'est le cœur qui valide, pour que toute porte d'entrée (MCP aujourd'hui, HTTP et orchestrateurs demain) passe par la même validation et reçoive les mêmes messages. `actor` est typé `str` pour la même raison et vérifié à chaque appel (`UnknownActor`).

Interface, au-delà des signatures :

- **Atomicité.** Chaque opération d'écriture se fait dans une seule `store.transaction(write=True)` (côté SQLite : `BEGIN IMMEDIATE`) qui englobe la lecture de la carte, la vérification du verrou, la décision et l'écriture. En cas de refus, rien n'est écrit (la transaction est annulée). Les lectures (`list_cards`, `get_card`) utilisent `write=False`.
- **Ordre des contrôles** (le premier qui échoue donne l'erreur) : acteur → validation de la forme (`InvalidInput`) → existence (`CardNotFound`) → verrou (`CardLocked`) → règle de l'opération (`TransitionRefused`, `EditRefused`, `CardFailed`).
- **`create_card`** : valide `data` contre `NewCard` ; carte en `todo`, `failed = False`, `failure_reason = None`, `revision_count = 0`, `created_at = updated_at = maintenant`.
- **`list_cards`** : toutes les cartes par `id` croissant ; filtres combinables ; une valeur de filtre hors liste donne `InvalidInput` (pas une liste vide silencieuse).
- **`get_card`** : la carte et ses commentaires dans l'ordre chronologique.
- **`update_card`** : `changes` ne contient que des champs éditables (`title`, `description`, `params`, `workflow_override`, `max_budget_usd`) ; tout autre champ, y compris `status`, donne `InvalidInput`. `params` est fusionné champ à champ sur les paramètres actuels, puis le tout est revalidé comme à la création. `workflow_override: None` et `max_budget_usd: None` effacent la valeur (budget vide = limite du serveur) ; `None` pour `title`, `description` ou `params` est invalide. Permis seulement si la carte n'est pas verrouillée **et** (statut `todo` ou `needs_info`, **ou** badge Échec). Ne touche jamais `status`, `revision_count`, `failed`, `failure_reason`. Met à jour `updated_at`.
- **`move_card`** : machine à états de la spec, exactement :

  | Carte | Depuis | Vers | Effet |
  |-------|--------|------|-------|
  | sans Échec | `todo` | `in_progress` | |
  | sans Échec | `in_progress` | `needs_info`, `in_review` | |
  | sans Échec | `needs_info` | `todo`, `in_progress` | |
  | sans Échec | `in_review` | `done` | |
  | sans Échec | `in_review` | `in_progress` | rejet : `revision_count += 1` ; si le compteur atteint 3, `failed = True`, `failure_reason = "too_many_rejections"` |
  | avec Échec | tout statut | `todo`, `in_progress` | acquittement : `failed = False`, `failure_reason = None`, `revision_count = 0` |

  Toute autre demande, y compris vers le statut actuel d'une carte sans Échec et toute sortie de `done`, donne `TransitionRefused` avec les statuts possibles. Le troisième rejet est **accepté** (pas un refus) : la carte passe `in_progress` avec le badge (voir question ouverte 2). Les permissions par acteur ne sont pas appliquées à cette étape ; `actor` est seulement vérifié.
- **`add_comment`** : `body` 1 à 10 000 caractères après retrait des espaces ; `author = actor` ; permis sur toute carte existante, verrouillée ou non (un commentaire n'est pas une modification de la carte).
- **`start_run`** : `kind` dans `RunKind` ; refusé si la carte a déjà une exécution `running` (`CardLocked`) ou porte le badge Échec (`CardFailed`) ; crée un `Run` `running` avec `started_at`. Deux appels concurrents sur la même carte, depuis deux connexions, ne créent qu'une exécution : l'autre reçoit `CardLocked`.
- **`finish_run`** : `status` dans `RunStatus` sauf `running` ; `cost_usd ≥ 0` et `duration_ms ≥ 0`, toujours enregistrés ; `ended_at = maintenant`. Dans la même transaction : `success` ne touche pas la carte ; `failed`, `budget_exceeded`, `max_turns` posent le badge Échec avec la raison `error`, `budget_exceeded`, `max_turns` ; la carte garde son statut et son compteur. Le verrou est levé. Exécution inconnue : `RunNotFound` ; déjà clôturée : `RunNotRunning`.
- **`recover_interrupted_runs`** : en une transaction, chaque exécution `running` passe `failed` (`ended_at = maintenant`, `cost_usd = 0`, `duration_ms` = écart depuis `started_at`, faute de mieux) et sa carte prend le badge `interrupted`. Renvoie les exécutions nettoyées ; idempotent.
- **Fil d'exécution.** `Board` est sûr entre fils d'un même processus (le SDK MCP 2.x exécute les outils synchrones dans un fil de travail via `anyio.to_thread`) : l'adaptateur SQLite sérialise ses transactions par un verrou.

Les règles elles-mêmes (table des transitions, effets, colonnes éditables) peuvent être extraites dans un module privé pur (par exemple `app/kanban/rules.py`) par le software engineer ; ce n'est pas un seam de test.

### `app/kanban/sqlite_store.py` — adaptateur SQLite (squelette au ticket 00, implémenté au ticket 02 et suivants)

```python
def open_board(database: str | Path) -> Board: ...  # ":memory:" pour une base en mémoire
```

Interface :

- Ouvre une connexion `sqlite3` (bibliothèque standard, sans ORM) avec `isolation_level=None` (transactions explicites), `check_same_thread=False`, `timeout` de 5 s (attente du verrou d'écriture d'une autre connexion plutôt qu'une erreur immédiate).
- À chaque ouverture : `PRAGMA foreign_keys = ON` ; pour un fichier, `PRAGMA journal_mode = WAL` (une base en mémoire reste en mode `memory`) ; création du schéma s'il est absent (`CREATE TABLE IF NOT EXISTS`) ; `PRAGMA user_version = 1` pour les migrations futures. Le dossier parent du fichier est créé s'il manque.
- `transaction(write=True)` ouvre `BEGIN IMMEDIATE`, `write=False` ouvre `BEGIN` ; `COMMIT` à la sortie normale, `ROLLBACK` sur exception.
- Toute valeur passe par des paramètres `?` ; aucun SQL n'est construit par formatage de chaînes avec des valeurs.
- Une violation de l'index unique des exécutions en cours (voir Données) est traduite en `CardLocked`.
- Classe interne `SqliteStore`, qui satisfait `Store` ; elle n'est pas une interface publique.

### `app/kanban/mcp_server.py` — adaptateur MCP (squelette au ticket 00, implémenté au ticket 07)

Le SDK installé est `mcp` 2.3 : `FastMCP` y est renommé `MCPServer` (`from mcp.server.mcpserver import MCPServer`), avec la même API de décorateur `@server.tool()`.

```python
def create_server(env: Mapping[str, str]) -> MCPServer: ...
def main() -> None: ...
```

Interface :

- `create_server(env)` : lit `KANBAN_ACTOR` par `parse_actor` (absent ou inconnu → `UnknownActor`, le serveur ne démarre pas) ; lit `KANBAN_DB` (chemin du fichier ; défaut : voir question ouverte 3) ; appelle `open_board`, puis `board.recover_interrupted_runs(actor)` ; enregistre les 6 outils et renvoie le serveur, sans le lancer.
- `main()` : `create_server(os.environ)` puis `.run("stdio")` ; une `KanbanError` au démarrage est écrite sur la sortie d'erreur et le processus sort avec le code 1. Rien n'est jamais écrit sur la sortie standard, qui porte le protocole. `app/kanban/__main__.py` appelle `main()` (`python -m app.kanban`), créé par le software engineer, hors squelette.
- Outils, exactement six, tous liés à l'acteur capturé au démarrage :

  | Outil | Paramètres | Appel au cœur | Annotation |
  |-------|-----------|---------------|------------|
  | `list_cards` | `status: str \| None = None`, `role: str \| None = None` | `list_cards` | lecture seule |
  | `get_card` | `id: int` | `get_card` | lecture seule |
  | `create_card` | `role: str`, `title: str`, `description: str`, `params: dict[str, Any]`, `workflow_override: str \| None = None`, `max_budget_usd: float \| None = None` | `create_card` | |
  | `update_card` | `id: int`, `changes: dict[str, Any]` | `update_card` | |
  | `move_card` | `id: int`, `status: str` | `move_card` | |
  | `add_comment` | `id: int`, `body: str` | `add_comment` | |

  Aucun paramètre `author`, `actor` ni chemin de base. Aucun outil de suppression, d'ouverture ou de clôture d'exécution ; ni resources ni prompts.
- Les paramètres sont des types JSON simples : toute la validation reste dans le cœur. Chaque description, écrite pour un modèle, dit quand utiliser l'outil et énumère les valeurs permises, tirées des littéraux de `model.py` (`typing.get_args`) pour ne pas les dupliquer.
- Résultat : le `model_dump(mode="json")` du modèle renvoyé par le cœur (`list_cards` : `{"cards": [...]}`).
- Erreurs : une `KanbanError` devient `ToolError(str(exc))`, lisible par le modèle ; toute autre exception est laissée au SDK, qui renvoie au client le seul message générique `Error executing tool <name>` et garde la trace côté serveur.

## Seams

Tests automatisés (`pytest`), tous par des interfaces publiques :

1. **`Board`, construit par `open_board(":memory:")`** — seam principal, une base neuve par test (tickets 02 à 06). Toutes les règles s'y vérifient : création et validation, filtres, ordre des commentaires, modification et champs interdits, chaque transition permise et un échantillon de transitions refusées, rejets et Échec, acquittement, verrou, ouverture refusée, clôture et ses raisons, nettoyage, auteur des commentaires. Le verrou et le nettoyage se préparent par `start_run`, sans agent.
2. **`open_board(<fichier dans tmp_path>)`** — ce que la mémoire ne montre pas (tickets 02 et 06) : persistance après `close()` et réouverture ; mode WAL et présence des tables `cards`, `comments`, `runs`, lus par une connexion `sqlite3` brute sur le fichier (le fichier de base est un artefact externe observable) ; ouverture concurrente d'exécution depuis deux `Board` sur le même fichier, dans deux fils lancés ensemble : une seule exécution `running`, l'autre appel lève `CardLocked`.
3. **`create_server(env)`** — l'adaptateur MCP par le serveur en mémoire, sans stdio (ticket 07) : `create_server({})` et un acteur inconnu lèvent `UnknownActor` ; `await server.list_tools()` donne exactement les 6 noms, chacun avec une description, et aucun schéma d'entrée ne contient `author` ni `actor` ; `await server.call_tool("add_comment", ...)` produit un commentaire dont l'auteur est `KANBAN_ACTOR` ; un déplacement interdit lève `ToolError` dont le message liste les statuts possibles ; une exécution `running` laissée dans le fichier passe `failed` et sa carte prend le badge `interrupted` après `create_server`. Les tests asynchrones utilisent `asyncio.run` dans un test synchrone (aucun greffon pytest à ajouter). Voir la question ouverte 1 : la spec ne prévoyait pas de tests de l'adaptateur.

Vérifications manuelles (critères 10, 11, 20) : MCP Inspector (`npx @modelcontextprotocol/inspector uv run python -m app.kanban` avec `KANBAN_ACTOR=user`) et le scénario de bout en bout dans Claude Code, menés par l'acceptation.

```factory-skeleton
app/kanban/__init__.py
app/kanban/model.py
app/kanban/errors.py
app/kanban/board.py
app/kanban/sqlite_store.py
app/kanban/mcp_server.py
```

## Données

Schéma SQLite, `user_version = 1`, créé par `sqlite_store` :

```sql
CREATE TABLE cards (
  id                INTEGER PRIMARY KEY,
  role              TEXT NOT NULL CHECK (role IN ('report')),
  title             TEXT NOT NULL,
  description       TEXT NOT NULL,
  status            TEXT NOT NULL CHECK (status IN ('todo','in_progress','needs_info','in_review','done')),
  failed            INTEGER NOT NULL DEFAULT 0 CHECK (failed IN (0,1)),
  failure_reason    TEXT CHECK (failure_reason IN ('error','budget_exceeded','max_turns','too_many_rejections','interrupted')),
  revision_count    INTEGER NOT NULL DEFAULT 0 CHECK (revision_count >= 0),
  workflow_override TEXT,
  max_budget_usd    REAL CHECK (max_budget_usd > 0),
  params            TEXT NOT NULL,            -- JSON de ReportParams, validé par le cœur à chaque écriture
  created_at        TEXT NOT NULL,            -- ISO 8601 UTC
  updated_at        TEXT NOT NULL,
  CHECK ((failed = 1) = (failure_reason IS NOT NULL))
);
CREATE TABLE comments (
  id         INTEGER PRIMARY KEY,
  card_id    INTEGER NOT NULL REFERENCES cards(id),
  author     TEXT NOT NULL CHECK (author IN ('user','triage','worker','reviewer')),
  body       TEXT NOT NULL,
  created_at TEXT NOT NULL
);
CREATE TABLE runs (
  id          INTEGER PRIMARY KEY,
  card_id     INTEGER NOT NULL REFERENCES cards(id),
  kind        TEXT NOT NULL CHECK (kind IN ('triage','work','review')),
  status      TEXT NOT NULL CHECK (status IN ('running','success','failed','budget_exceeded','max_turns')),
  cost_usd    REAL CHECK (cost_usd >= 0),
  duration_ms INTEGER CHECK (duration_ms >= 0),
  session_id  TEXT,
  started_at  TEXT NOT NULL,
  ended_at    TEXT
);
CREATE INDEX comments_by_card ON comments(card_id, id);
CREATE UNIQUE INDEX one_running_run_per_card ON runs(card_id) WHERE status = 'running';
```

Les contraintes `CHECK` et l'index unique sont une défense en profondeur : la règle vit dans le cœur, la base refuse ce qui l'aurait contournée. Pas de `ON DELETE` : aucune suppression n'existe à cette étape.

Configuration (variables d'environnement, lues par `mcp_server` seulement) : `KANBAN_ACTOR` (obligatoire, un des 4 acteurs), `KANBAN_DB` (chemin du fichier). Déclarées dans la configuration MCP de Claude Code, par exemple :

```
claude mcp add kanban -e KANBAN_ACTOR=user -e KANBAN_DB=$HOME/.kanban-agent/kanban.db \
  -- uv run --directory <chemin du dépôt> python -m app.kanban
```

Formes renvoyées en MCP : JSON des modèles de `model.py` (dates en ISO 8601).

## Menaces

**Actifs.** L'intégrité du tableau (statuts, compteur de corrections, badges : ils décideront demain du déclenchement d'agents payants) ; l'authenticité des auteurs de commentaires (le fil sera la mémoire transmise aux agents) ; l'historique des exécutions (coûts, futur suivi de budget) ; l'existence même des données (aucune suppression) ; le fichier de base ; le canal stdio du protocole.

**Points d'entrée.**
- E1 : arguments des 6 outils MCP, produits par un LLM (Claude Code), lui-même influençable par une injection de consigne venue de tout contenu qu'il a lu (page web, fichier, carte).
- E2 : variables d'environnement `KANBAN_ACTOR`, `KANBAN_DB`, fixées par l'utilisateur dans sa configuration MCP.
- E3 : le fichier SQLite sur disque, accessible aux autres processus locaux de l'utilisateur (dont d'autres serveurs stdio lancés par d'autres sessions Claude Code).
- E4 (étape 3, hors périmètre) : le texte des cartes et des commentaires, transmis plus tard aux agents.

**Frontières de confiance.** Client MCP (LLM) → adaptateur (E1, non fiable) ; adaptateur → cœur (le cœur revalide tout) ; cœur → SQLite (paramètres seulement) ; configuration de lancement → processus (E2, fiable : c'est l'utilisateur) ; plus tard, tableau → agents (E4).

| # | Menace | Entrée | Protection | Test |
|---|--------|--------|-----------|------|
| M1 | Injection SQL par un titre, une description, un paramètre ou un filtre | E1 | Requêtes paramétrées uniquement ; filtres validés contre les littéraux avant tout SQL | Ticket 02 : une carte au titre `x'); DROP TABLE cards;--` se relit à l'identique et les tables existent toujours ; un filtre hors liste lève `InvalidInput`. |
| M2 | Usurpation d'identité : écrire sous l'auteur `reviewer` ou `triage` (F-007) | E1 | Aucun outil n'accepte d'auteur ; l'acteur vient de `KANBAN_ACTOR` au démarrage ; `Board` vérifie l'acteur à chaque appel | Ticket 05 : l'auteur est l'acteur passé au cœur. Ticket 07 : aucun schéma d'entrée ne contient `author`/`actor` ; `add_comment` via `call_tool` porte l'acteur de l'environnement. |
| M3 | Démarrage sous une identité par défaut | E2 | Échec fermé : `KANBAN_ACTOR` absent ou inconnu → `UnknownActor`, pas de serveur | Ticket 07 : `create_server({})` et `create_server({"KANBAN_ACTOR": "admin", ...})` lèvent `UnknownActor`. Ticket 02 : `Board` refuse un acteur inconnu. |
| M4 | Contournement de la machine à états par la modification (`status`, `failed`, `revision_count` dans `changes`) ou par des champs inconnus | E1 | `extra="forbid"` ; liste fermée des champs éditables | Ticket 03 : chaque champ protégé dans `changes` lève `InvalidInput` et la carte est inchangée. |
| M5 | Contournement de la machine à états par un déplacement (`todo → done`, sortie de `done`, sortie d'Échec vers autre chose qu'`todo`/`in_progress`) | E1 | Table de transitions fermée dans le cœur | Ticket 04 : transitions permises acceptées, échantillon de refus, Échec. |
| M6 | Modification ou déplacement d'une carte pendant une exécution, ou deux exécutions simultanées (course entre vérification et écriture) | E1, E3 | Transaction `BEGIN IMMEDIATE` englobant vérification et écriture ; index unique partiel sur les exécutions `running` | Ticket 06 : `move_card`/`update_card` lèvent `CardLocked` ; deux ouvertures concurrentes depuis deux connexions sur un fichier n'en créent qu'une. |
| M7 | Destruction de données par un client ou un agent | E1 | Aucun outil de suppression ; aucun `DELETE` dans le code | Ticket 07 : la liste des outils est exactement les 6 noms. |
| M8 | Falsification de la télémétrie ou levée du verrou par le client (ouvrir, clôturer, nettoyer des exécutions) | E1 | Opérations d'exécution absentes de l'adaptateur MCP | Ticket 07 : aucun outil d'exécution dans la liste. |
| M9 | Saturation par des textes énormes | E1 | Longueurs maximales sur chaque texte (200, 1 000, 10 000) | Tickets 02, 03, 05 : un texte au-delà de la limite lève `InvalidInput`, rien n'est écrit. |
| M10 | Budget détourné (négatif, nul, `inf`, `NaN`) pour fausser le futur plafonnement | E1 | `max_budget_usd` > 0 et fini ; `CHECK` en base | Tickets 02, 03 : `0`, `-1`, `inf`, `nan` lèvent `InvalidInput`. |
| M11 | Fuite d'informations internes (SQL, chemins, traces) dans les erreurs renvoyées au modèle | E1 | Seuls les messages des `KanbanError` traversent ; les autres exceptions deviennent le message générique du SDK | Revue (ticket 07) ; pas de test dédié. |
| M12 | Corruption du protocole ou fuite par la sortie standard | — | Rien n'écrit sur stdout ; journaux et erreurs de démarrage sur stderr | Revue (ticket 07). |
| M13 | Carte verrouillée pour toujours après un arrêt brutal (déni de service sur la carte) | E3 | Nettoyage au démarrage | Ticket 06 (cœur) et ticket 07 (appel au démarrage). |

**Risques acceptés à cette étape.**
- Chaque session Claude Code lance son propre processus serveur, qui nettoie au démarrage : il marquerait « interrompue » l'exécution vivante d'un autre processus. Sans risque tant qu'aucune exécution réelle n'existe (étape 1) ; le serveur HTTP unique de l'étape 2 règle le cas (noté dans la spec).
- N'importe quel processus de l'utilisateur peut lire ou écrire le fichier de base, et `KANBAN_ACTOR` peut valoir `reviewer` sans contrôle : la protection d'identité vaut contre le LLM client, pas contre l'utilisateur local, qui est le propriétaire. Les permissions par acteur arrivent à l'étape 3.
- Le contenu des textes n'est pas filtré : une carte peut contenir une injection de consigne destinée aux futurs agents (E4). La défense prévue par la vision est la limitation des outils et des permissions des agents, à l'étape 3.
- `list_cards` n'est pas paginé ; volume mono-utilisateur.
- Fichier de base créé avec l'umask par défaut (amélioration possible : droits `0600`, mineur).

Tickets qui franchissent une frontière (`Security boundary: yes`) : 02, 03, 05, 06, 07.

## Invariants vérifiés par l'outillage (ticket 01, `Kind: tooling`)

Contrats import-linter ajoutés à `pyproject.toml` (détection des modules de la bibliothèque standard vérifiée : `include_external_packages = true` les voit) :

1. Cœur pur : `app.kanban.model`, `app.kanban.errors`, `app.kanban.board` (et tout module de règles privé) n'importent ni `sqlite3`, `os`, `subprocess`, `socket`, `mcp`, `fastapi`, `starlette`, `claude_agent_sdk`, ni `app.kanban.sqlite_store`, `app.kanban.mcp_server`, `app.main`.
2. L'API existante n'est pas touchée : `app.main` n'importe pas `app.kanban`, et `app.kanban` n'importe pas `app.main`.
3. `app.kanban.sqlite_store` n'importe pas `mcp`.

Le même ticket ajoute `mcp>=2.3,<3` et `pydantic>=2` aux dépendances de `[project]` (aujourd'hui présents seulement par transitivité, via `claude-agent-sdk` et `fastapi`) et régénère `uv.lock`. `requirements.txt` (image Docker) n'a pas besoin de changer à cette étape : le serveur tourne sur le Mac.

## Changements d'architecture

## Questions ouvertes

Tranchées avec l'utilisateur le 2026-11-18 ; la spec est mise à jour en conséquence.

1. **Tests de l'adaptateur MCP** : oui, seam 3 (`create_server(env)` + `list_tools`/`call_tool` en mémoire, sans stdio), limité aux protections M2, M3, M7, M8 et à la traduction des erreurs.
2. **Statut après le troisième rejet** : le déplacement est accepté ; la carte passe `in_progress`, `revision_count = 3`, badge `too_many_rejections`.
3. **Chemin par défaut de la base** : `KANBAN_DB` facultatif, défaut `~/.kanban-agent/kanban.db`, dossier créé s'il manque.
4. **Modification de `params`** : fusion champ à champ puis revalidation complète ; rien n'est modifié si le résultat est invalide.
5. **Exécution sur une carte `done`** : aucune règle à l'étape 1 ; question reportée à l'étape 3 (permissions par acteur).
6. **Badge CI** : ajouté au README dès le ticket 08, avec une note « visible quand le dépôt sera public » ; le passage en public est une décision séparée (après `gitleaks git` sur l'historique), à reprendre à la fin de l'étape 1 ou 2.
