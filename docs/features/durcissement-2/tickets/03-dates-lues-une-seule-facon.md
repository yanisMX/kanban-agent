# 03: Les dates sont lues d'une seule façon, et le démarrage résiste à une date illisible

Status: in-progress
Blocked by: None
Spec stories: 4
Security boundary: no

## What to build
Toutes les dates de la base (cartes, commentaires, exécutions) sont lues de la même façon : une date sans fuseau est lue comme UTC. Une exécution en cours dont la date de début est illisible ne bloque plus le démarrage : le nettoyage la traite comme interrompue, avec une durée inconnue enregistrée à 0.

## Acceptance criteria
- [ ] Les dates de création et de modification d'une carte, et la date de création d'un commentaire, écrites sans fuseau, sont relues en UTC avec la même heure murale
- [ ] Une exécution en cours dont la date de début vaut « pas une date », une chaîne vide ou un BLOB est nettoyée sans erreur : exécution en `failed`, durée 0, carte en Échec `interrupted`
- [ ] Un second nettoyage ne renvoie rien
- [ ] Le serveur MCP démarre sur une telle base, et la carte est ensuite en Échec `interrupted`
- [ ] La valeur illisible reste en base telle quelle

## Seams under test
Seam 2 : `open_board(<fichier>)` avec des lignes réécrites en SQL brut. Seam 3 : `create_server(env)` pour le démarrage.

## Notes
Critères 4 et 5 de la spec. Questions tranchées 2 et 3.
