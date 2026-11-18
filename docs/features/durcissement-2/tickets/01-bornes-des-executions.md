# 01: Le coût et la durée d'une exécution sont bornés, et leurs messages tronqués

Status: in-progress
Blocked by: None
Spec stories: 1, 2
Security boundary: yes

## What to build
La clôture d'une exécution refuse proprement, avant toute écriture, un coût supérieur à 1 000 USD ou une durée supérieure à 7 jours, y compris pour des entiers géants qui feraient déborder SQLite. Les valeurs reçues que citent les messages d'erreur de l'ouverture et de la clôture d'une exécution sont tronquées comme partout ailleurs, et la troncature ne lève jamais, même sur un entier de plus de 4 300 chiffres.

## Acceptance criteria
- [ ] Un coût de 1 000 (entier ou décimal) est accepté ; 1000.01, 1001, 1e308, 10**400 et 2**63 sont refusés par `InvalidInput`
- [ ] Une durée de 604 800 000 ms est acceptée ; 604 800 001, 2**63 et 10**400 sont refusées par `InvalidInput`
- [ ] Après chaque refus, l'exécution reste ouverte et la carte reste sans Échec ; aucune `OverflowError` ne traverse
- [ ] Le refus par borne haute nomme la borne dans le message
- [ ] Le type d'exécution (ouverture), le statut, le coût et la durée (clôture) sont cités tronqués à 50 caractères suivis de « … » ; une valeur courte reste intacte
- [ ] Un coût entier de 10**5000 est refusé par `InvalidInput`, avec un message court

## Seams under test
Seam 1 : `open_board(":memory:")`, méthodes publiques de `Board` (aucun adaptateur n'expose encore l'ouverture ni la clôture d'une exécution).

## Notes
Critères 1 et 2 de la spec. Question tranchée 1 (`10**5000`). Relevés de 02-5 et final-security du durcissement de l'étape 1.
