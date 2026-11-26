# 06: Matière du juge

Status: in-progress
Blocked by: 05
Spec stories: 3, 4, 5, 7
Security boundary: yes

## What to build
`render_pages` rend les pages du livrable Typst en PNG (10 pages au plus, 100 ppi, page de plus de 3 Mo écartée, dossier temporaire hors de la carte). `LocalCardFiles.review_material` rassemble le rapport (tronqué à 50 000 caractères), les notes de graphiques et les pages ; rien pour un livrable `md`.

## Acceptance criteria
- [ ] Un livrable PDF ou Word donne au plus 10 images de pages ; un livrable `md` n'en donne aucune
- [ ] Le rapport est tronqué à 50 000 caractères
- [ ] Aucun fichier n'est écrit dans le dossier de la carte, aucune configuration n'y est lue (R-001)
- [ ] Retirer chaque plafond rend un test rouge (F-016)
- [ ] Tous les tests existants passent

## Seams under test
`LocalCardFiles.review_material` sur un dossier temporaire.

## Notes
Partie fichiers du critère 2.
