# 01: Le gardien refuse en 401 toute requête sans jeton d'acteur valide et transmet l'acteur reconnu

Status: in-progress
Blocked by: None
Spec stories: 2, 3, 4, 5, 11, 15, 16, 17, 18, 19, 31
Security boundary: yes

## What to build
Un gardien ASGI, indépendant de MCP, qui lit les quatre jetons d'acteur dans la configuration et refuse de les accepter s'ils sont dangereux (manquant, vide, moins de 32 caractères, doublon), avec un message qui nomme les variables sans jamais citer une valeur. Placé devant une application, il répond lui-même 401 à toute requête sans jeton Bearer valide, d'où qu'elle vienne, et transmet l'acteur reconnu à l'application, qui le relit par une fonction dédiée.

## Acceptance criteria
- [ ] Sans en-tête `Authorization`, avec un jeton inconnu, avec un schéma autre que Bearer, avec `Bearer` sans jeton, avec deux en-têtes `Authorization` ou avec un jeton non ASCII : 401, corps identique, et l'application derrière n'est jamais appelée
- [ ] Une requête venue de `127.0.0.1` sans jeton valide reçoit 401
- [ ] Chacun des quatre jetons donne l'acteur correspondant ; deux requêtes successives avec deux jetons donnent deux acteurs
- [ ] Le schéma `Bearer` est accepté quelle que soit sa casse ; le jeton est comparé exactement, en temps constant et en octets
- [ ] La configuration est refusée si une variable manque ou est vide, si un jeton fait 31 caractères, ou si deux variables ont la même valeur ; 32 caractères est accepté
- [ ] Le message de refus rassemble toutes les violations, nomme les variables, et ne contient aucune des valeurs fournies

## Seams under test
Seam 1 de l'architecture : le gardien devant une application factice (classe ASGI du test), et la lecture des jetons appelée directement.

## Notes
Critères 1, 2, 3, 8, 9, 10 de la spec, au niveau du gardien (ils seront rejoués par l'entrée exposée au ticket 03, F-014). Question ouverte 7 (casse du schéma). Piège : `compare_digest` sur des `str` non ASCII lève `TypeError`.
