# Architecture : durcissement de l'étape 1

Status: approved
Spec : [spec.md](spec.md)

## Plan
Trois tickets indépendants dans le cœur, sans nouveau module : 01 (messages bornés), 02 (types stricts du budget et de la clôture d'exécution), 03 (dates sans fuseau au nettoyage). L'architecture de l'étape 1 (`docs/features/kanban-etape-1-mcp/architecture.md`) reste la référence pour les modules, les ports et l'ordre des contrôles.

## Interfaces
Aucune signature ne change. Modules modifiés : `app/kanban/board.py` (formatage des erreurs, contrôles de `finish_run`, nettoyage), `app/kanban/model.py` (type strict du budget), éventuellement `app/kanban/sqlite_store.py` (lecture des dates).

Fichiers de squelette autorisés pour le test writer :

```factory-skeleton
```

## Seams
- Seam 1 : `open_board(":memory:")` puis les méthodes publiques de `Board`.
- Seam 2 : `open_board(<fichier>)` pour le nettoyage, avec une ligne `runs` écrite directement en SQL par le test.

## Menaces
Frontière franchie : arguments des outils MCP (E1) et, à l'étape 3, données des orchestrateurs vers `finish_run`.
- M9 (taille) : renforcée par les critères 1 et 2 ; tests au seam 1.
- M10 (budget) : renforcée par le critère 3 ; tests au seam 1.
- Télémétrie d'exécution corrompue : critère 4 ; tests au seam 1.
- Déni de service au démarrage par une ligne `runs` mal datée (E3, fichier de base) : critère 5 ; test au seam 2.

## Changements d'architecture
Écarts entre ce plan et le code, notés par le software engineer à chaque ticket.

- Ticket 02 : `app/kanban/mcp_server.py`, outil `create_card`, le paramètre `max_budget_usd` passe de `float | None` à `StrictFloat | StrictInt | None`, pour que le SDK MCP ne convertisse plus `True` ou `"2"` avant `Board.create_card`. Le schéma d'entrée publié change : `number` devient `anyOf: [number, integer, null]`.
- Ticket 03 : `app/kanban/sqlite_store.py`, nouvelle fonction privée `_parse_datetime` ; les dates `runs` lues sans fuseau sont interprétées comme UTC. Aucune signature publique ne change.

## Questions ouvertes
Aucune.
