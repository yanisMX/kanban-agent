# 12: Documentation des comptes

Status: ready
Blocked by: 02, 08, 11
Spec stories: 65
Security boundary: no
Kind: docs

## What to build
`docs/architecture.md`, `GLOSSARY.md` et `README.md` décrivent les comptes, les sessions, les sources de facturation, les plafonds et les nouvelles variables. Le README explique : créer le projet Firebase, poser les variables, inviter un proche, sauvegarder la base avant la migration, se connecter juste après le déploiement, **ne pas inviter de proche avant le pare-feu de sortie**, et le premier test réel (une carte de l'administrateur sur l'abonnement, sans clé API posée).

## Acceptance criteria
- [ ] Les documents décrivent les comptes et les nouvelles variables (critère 35)
- [ ] Le glossaire contient les termes de la spec (« Documentation ») et met à jour Acteur, Plafond quotidien et Limite d'usage
- [ ] Le README contient la règle du pare-feu et la procédure du premier test réel (critère 36)
- [ ] Tous les tests existants passent

## Seams under test
Aucun (documentation).

## Notes
La spec dit « utilisateur » pour une personne ; le glossaire réserve ce mot à l'acteur `user` : employer « compte ».
