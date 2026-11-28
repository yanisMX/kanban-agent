# 06: API des cartes

Status: in-progress
Blocked by: 05
Spec stories: 30, 48, 49, 50, 51, 52, 53, 54
Security boundary: yes

## What to build
Les routes de cartes de `/api` : lister, lire (avec commentaires, exécutions et coût total), créer, modifier (`params` fusionné champ par champ), déplacer, commenter, télécharger le livrable (même service que la route Bearer). Le cœur gagne la liste des exécutions d'une carte et les listes du modèle (`GET /api/meta`). Un champ d'identité dans le corps est refusé. Le contrat d'erreurs est complet.

## Acceptance criteria
- [ ] Pour deux comptes A et B, chaque action de A sur une carte de B (lire, modifier, déplacer, commenter, télécharger, lister les exécutions) répond 404 avec le corps d'une carte inexistante ; `GET /api/cards` de A ne contient aucune carte de B (critère 14, hors suppression)
- [ ] Chaque route fait ce que font l'outil MCP et la route du livrable, avec les mêmes refus (critère 26)
- [ ] `GET /api/meta` égale les listes et bornes du modèle (critère 27)
- [ ] Chaque erreur du cœur a la forme et le code de la table de la spec ; une exception imprévue donne 500 générique et une trace `ERROR` (critère 28)
- [ ] `author`, `owner_id`, `actor` ou `user_id` dans le corps : 422 ; le commentaire est signé par la session (critère 29)
- [ ] `web.api` passe toujours `owner=` explicitement, pris de la session, à chaque méthode du cœur ; le test paramétré du critère 14 est joué avec A = un proche et B = l'administrateur, si bien qu'une route qui oublie `owner=` (défaut provisoire : administrateur, ticket 05) rend un test rouge (reviews 05-2 et 05-security-1)
- [ ] Tous les tests existants passent

## Seams under test
`create_app(..., verifier=FakeVerifier)`.

## Notes
Codes hors table : 413 pour un corps trop gros, 405 pour une méthode non prévue (architecture, question 5).
