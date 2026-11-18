# 01: Les messages d'erreur bornent les valeurs reçues

Status: in-progress
Blocked by: None
Spec stories: 1
Security boundary: yes

## What to build
Les messages `InvalidInput` ne recopient plus une valeur reçue en entier : noms de champs inconnus (`update_card`), valeurs de filtre (`list_cards`, statut demandé de `move_card`) et chemins d'erreur de validation sont tronqués, et le nombre d'erreurs listées est plafonné.

## Acceptance criteria
- [ ] Un nom de champ inconnu de 300 caractères revient tronqué à 50 caractères suivis de « … »
- [ ] Une valeur de filtre de 300 caractères revient tronquée de la même façon, pour `list_cards` et pour le statut demandé de `move_card`
- [ ] Une valeur courte (50 caractères ou moins) revient intacte, sans « … »
- [ ] Une création avec plus de 10 erreurs de validation liste 10 erreurs puis indique le nombre d'erreurs omises
- [ ] Les messages restent explicites : ils nomment toujours le champ et les valeurs permises

## Seams under test
Seam 1 : `open_board(":memory:")`, méthodes publiques de `Board`.

## Notes
Relevé en 02-2, 02-security-1, 03-security-1 et final-security (M9).
