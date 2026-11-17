# 03: Modifier une carte, revalidée comme à la création

Status: in-progress
Blocked by: 04
Spec stories: 8, 9, 10, 17, 29
Security boundary: yes
Kind: feature

## What to build
On modifie le titre, la description, les paramètres, la surcharge de workflow ou le budget d'une carte. Les paramètres envoyés sont fusionnés champ par champ avec ceux de la carte, puis l'ensemble est revalidé ; le statut, le compteur de corrections et le badge Échec ne sont jamais modifiables par cette voie. La modification n'est permise que dans les colonnes prévues par la spec.

## Acceptance criteria
- [ ] Chaque champ éditable se modifie, et la carte relue reflète la modification (critère 5)
- [ ] Une modification qui rendrait la carte invalide est refusée avec un message explicite, et la carte est inchangée (critère 2)
- [ ] Envoyer un seul paramètre le fusionne avec les autres ; si le résultat fusionné est invalide, rien n'est modifié
- [ ] Toute tentative de modifier le statut, le compteur de corrections, le badge Échec ou sa raison, ou un champ inconnu, est refusée, et la carte est inchangée (critère 5, menace M4)
- [ ] La modification est refusée hors des colonnes « À faire » et « Besoin de précisions » et hors Échec
- [ ] Une carte en Échec accepte la modification de ses paramètres et de son budget (critère 16)
- [ ] Un budget égal à 0, négatif, infini ou `NaN`, ou un texte trop long, est refusé (menaces M9, M10)

## Seams under test
Le tableau ouvert sur une base en mémoire (seam 1). L'Échec se prépare par les opérations publiques du tableau.

## Notes
Bloqué par 04 : préparer une carte en Échec passe par le déplacement (trois rejets), par les opérations publiques du tableau, sans écrire en base directement.
