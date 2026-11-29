# 11: Pause par source et dépense du jour

Status: in-progress
Blocked by: 10
Spec stories: 45, 46
Security boundary: yes

## What to build
La pause de limite d'usage devient une pause par source : `subscription` et `api_key` ont chacune leur heure de reprise. `GET /api/schedule` rend la dépense du jour du compte connecté, son plafond et la fin de la pause de sa source.

## Acceptance criteria
- [ ] Une limite d'usage sur une exécution « abonnement » met en pause les cartes de l'abonnement seulement ; une carte d'un proche démarre pendant cette pause ; l'inverse est vrai (critère 23)
- [ ] `GET /api/schedule` rend la dépense du jour, le plafond et la fin de pause de la source du compte connecté (critère 24)
- [ ] Tous les tests existants passent

## Seams under test
`Orchestrator.reconcile_once()` ; `create_app` pour la route.

## Notes
La pause reste en mémoire, comme aujourd'hui (plafonnée à 24 h).
