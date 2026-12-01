# 05: Mouvement, agent au travail, annonces

Status: in-progress
Blocked by: 04
Spec stories: 15, 16, 17, 56
Security boundary: no

## What to build
`CardTile` (Motion), `AgentWorking`, `LiveRegion`, `MotionConfig` dans `App`.

## Acceptance criteria
- [ ] spec 15 (carte présente une seule fois, dans sa nouvelle colonne, avec et sans `reduce`)
- [ ] phase « tri », « travail » ou « relecture » affichée
- [ ] barre `progressbar` indéterminée, absente sous `reduce`
- [ ] changement de statut annoncé dans la région polie, pas au premier chargement (spec 32)
- [ ] Tous les tests existants passent

## Seams under test
2.

## Notes
budget du paquet à surveiller (`LazyMotion`).
