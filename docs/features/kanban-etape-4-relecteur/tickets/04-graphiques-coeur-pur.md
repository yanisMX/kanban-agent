# 04: Graphiques : le cœur pur

Status: in-progress
Blocked by: 01
Spec stories: 36, 38, 39, 40
Security boundary: yes

## What to build
`ChartSpec` valide un bloc de graphique JSON (types, bornes de la décision 3). `expand_charts` repère les blocs d'un rapport et remplace chacun par une image (référence fournie par l'appelant), un tableau Markdown des mêmes données, ou un message d'erreur visible à son emplacement. Il produit aussi les notes de diagnostic pour le juge.

## Acceptance criteria
- [ ] Un bloc valide donne une référence d'image (PDF, Word) ou un tableau Markdown des mêmes données (md)
- [ ] Un bloc invalide ou hors bornes donne un message d'erreur à son emplacement, sans exception
- [ ] Chaque borne (graphiques, séries, points, libellés, titre, taille, valeurs) a son test de refus, rouge si la borne est retirée (F-016)
- [ ] Une note de diagnostic par bloc
- [ ] Tous les tests existants passent

## Seams under test
Fonctions pures de `charts`.

## Notes
Partie pure des critères 19 et 20.
