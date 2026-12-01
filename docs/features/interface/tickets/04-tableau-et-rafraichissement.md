# 04: Tableau et rafraîchissement

Status: in-progress
Blocked by: 02
Spec stories: 9, 10, 11, 12, 13, 14, 18, 19, 20, 58
Security boundary: yes

## What to build
`Board`, `Column`, `CardTile`, `domain/board.ts`, `domain/labels.ts`, `usePolling`, budget dans `TopBar`.

## Acceptance criteria
- [ ] spec 12, 13, 14, 16, 17
- [ ] titre hostile en texte (I1)
- [ ] temps simulé : 4 requêtes en 15 s visible, aucune en 20 s caché, une aussitôt au retour (I19)
- [ ] fin de pause en heure locale (`TZ=UTC`)
- [ ] Tous les tests existants passent

## Seams under test
2.
