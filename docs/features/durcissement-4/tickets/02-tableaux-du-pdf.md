# 02: tableaux du PDF sécables, colonnes à largeur automatique

Status: in-progress
Blocked by: 01
Spec stories: 1, 2
Security boundary: yes

## What to build
La conversion en PDF laisse un tableau se poursuivre sur la page suivante au lieu de déborder, et donne aux colonnes une largeur adaptée à leur contenu. Le correctif vit dans la conversion (filtre Lua ou réglage passé à pandoc), jamais dans le prompt ni dans un fichier du dossier de la carte (R-001). Le filtre garde ses refus actuels (images, contenu brut, métadonnées).

## Acceptance criteria
- [ ] Un `rapport.md` avec un tableau de 60 lignes donne un PDF dont la première et la dernière ligne du tableau sont sur des pages différentes
- [ ] Le texte extrait de chaque ligne du tableau est intact (aucune ligne imprimée par-dessus une autre)
- [ ] Dans un tableau à trois colonnes dont la première ne contient que des numéros courts, la première colonne est plus étroite que les autres
- [ ] Les tests de sécurité de la conversion (contenu brut, images, métadonnées, `init.lua`, `template:`) passent sans changement
- [ ] Retirer le réglage de sécabilité rend le test des 60 lignes rouge (F-016)

## Seams under test
Seam : `convert_report(card_dir, "pdf", timeout=…)` sur un dossier temporaire ; PDF lu par `pypdf` (texte par page).

## Notes
Critères 1 et 2 de la spec. Vérifié à la main par l'architecte : 60 lignes, de 2 pages qui débordent à 4 pages lisibles.
