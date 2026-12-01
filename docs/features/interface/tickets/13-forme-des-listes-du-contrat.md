# 13: Forme des listes du contrat

Status: ready
Blocked by: 09
Spec stories: 2, 3, 46
Security boundary: no

## What to build
Le serveur enveloppe ses listes dans un objet : `GET /api/cards` renvoie `{"cards": [...]}` (`app/web/api.py` l. 215). Le client (`listCards` dans `web/src/api/client.ts`) rend ce JSON tel quel, et `BoardPage` attend un tableau. Tous les faux serveurs des tests renvoient un tableau nu : aucun test ne voit que le tableau casse contre le vrai serveur. Trouvé par la review 09-1 (même défaut sur `/api/admin/users` et `/api/admin/invitations`, corrigé au ticket 09).

- Le client déballe `{cards}` et rend un tableau ; les autres réponses de liste du contrat, s'il en reste, aussi.
- Les faux serveurs de `web/tests/` répondent avec la forme du serveur pour chaque liste.
- Une fixture de forme par réponse de liste (`web/tests/fakes/contract/`), comparée par `tests/test_web_contract.py` à la vraie réponse de `create_app` (seam 7, F-018), comme `meta.json`.

## Acceptance criteria
- [ ] Le tableau s'affiche quand `GET /api/cards` répond `{"cards": [...]}` (seam 2, faux serveur à la forme réelle).
- [ ] Chaque fixture de liste a la même forme (clés de l'enveloppe et clés d'un élément) que la réponse de `create_app` ; une fixture qui renvoie un tableau nu fait échouer le test (seam 7).
- [ ] Mutation : `listCards` qui rend le JSON brut met au moins un test au rouge.
- [ ] Tous les tests existants passent

## Seams under test
2, 7.
