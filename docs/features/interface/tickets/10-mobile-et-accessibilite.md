# 10: Mobile et accessibilité

Status: in-progress
Blocked by: 08
Spec stories: 52, 53, 54, 55, 56
Security boundary: no

## What to build
`TopBar`, `AccountMenu`, `useMediaQuery`, `index.css`.

## Acceptance criteria
- [ ] sous 900 px (`matchMedia`), bouton « Compte » avec adresse, Tableau, Administration (admin seulement), Se déconnecter
- [ ] au clavier : ouverture, flèches, Échap qui rend le focus
- [ ] au-dessus, pas de bouton « Compte »
- [ ] chaque bouton du tableau et du tiroir a un nom accessible
- [ ] parcours complet au clavier (Tab, Entrée, Échap)
- [ ] Tous les tests existants passent

## Seams under test
2.

## Notes
colonnes à 86 %, aimantation et tiroirs plein écran vérifiés au ticket 11.
