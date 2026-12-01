# 07: Création d'une carte

Status: in-progress
Blocked by: 06
Spec stories: 39, 40, 41, 42, 43, 44, 45
Security boundary: no

## What to build
`CardForm`, `domain/cardForm.ts`, mode création du tiroir.

## Acceptance criteria
- [ ] spec 25, 26, 27
- [ ] une valeur ajoutée à la fixture `meta` apparaît dans la liste (listes venues du serveur)
- [ ] longueurs maximales de `meta.limits`
- [ ] formulaire incomplet : aucune requête (refus testé par l'entrée exposée, F-014)
- [ ] 422 → message sous le champ cité et dans le résumé
- [ ] corps de `POST /api/cards` sans clé pour un champ vide
- [ ] nouvelle carte annoncée et visible dans « À faire »
- [ ] Tous les tests existants passent

## Seams under test
2.
