# 04: Déplacer une carte selon le cycle de vie

Status: in-progress
Blocked by: 02
Spec stories: 11, 12, 13, 14, 27, 28
Security boundary: no
Kind: feature

## What to build
On déplace une carte d'une colonne à l'autre, selon la machine à états de la spec et seulement elle. Un renvoi de « En revue » vers « En cours » compte une correction ; au troisième, le déplacement est accepté et la carte passe en Échec avec la raison `too_many_rejections`. Une carte en Échec refuse toute transition sauf l'acquittement vers « À faire » ou « En cours », qui efface le badge et remet le compteur à 0.

## Acceptance criteria
- [ ] Chaque transition permise par la machine à états est acceptée, dont « Besoin de précisions » vers « En cours » (critère 6, story 27)
- [ ] Un échantillon de transitions interdites, dont « À faire » vers « Terminé » et toute sortie de « Terminé », est refusé avec un message listant les transitions possibles (critère 6, menace M5)
- [ ] Deux renvois sont acceptés et comptés ; le troisième est accepté, la carte passe « En cours » avec un compteur à 3 et le badge `too_many_rejections` (critère 7)
- [ ] Une carte en Échec refuse toute transition autre que « À faire » ou « En cours » ; ces deux-là effacent le badge et remettent le compteur à 0 (critère 15)

## Seams under test
Le tableau ouvert sur une base en mémoire (seam 1).

## Notes
Machine à états : spec, section « Implementation Decisions ».
