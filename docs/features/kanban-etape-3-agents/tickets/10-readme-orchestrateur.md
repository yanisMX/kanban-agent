# 10: README de l'orchestrateur, des agents et des garde-fous

Status: ready
Blocked by: 09
Spec stories: 58
Security boundary: no
Kind: docs

## What to build
Le README explique à un recruteur comment une carte passe du tri à la réalisation, ce que chaque agent peut et ne peut pas faire, les garde-fous (limites par profil, plafond quotidien, limite d'usage, durée maximale, annulation), la conversion isolée, le téléchargement du livrable depuis le Mac, le retrait de l'ancienne API et les limites assumées (usage personnel du jeton d'abonnement, `WebFetch`, agent sous le même utilisateur que le serveur).

## Acceptance criteria
- [ ] Le README décrit l'orchestrateur, les deux agents, les garde-fous et la conversion
- [ ] Il donne la commande de téléchargement du livrable avec le jeton lu dans le trousseau, sans jamais afficher un jeton
- [ ] Il liste les limites assumées, dont l'usage personnel du jeton d'abonnement
- [ ] Plus aucune mention de `/run`, `AGENT_TOKEN` ni des jetons retirés

## Seams under test
Aucun : documentation, relue en revue.

## Notes
Critère 33 de la spec.
