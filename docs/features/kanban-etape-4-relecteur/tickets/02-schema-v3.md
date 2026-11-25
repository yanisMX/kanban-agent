# 02: Schéma v3 et migrations

Status: in-progress
Blocked by: 00
Spec stories: 21, 22
Security boundary: yes

## What to build
Colonne `retouch_count` (0 par défaut) et phase `review` admise par la contrainte de la table des cartes ; migrations v2 → v3 et v1 → v3 en une seule transaction, avec contrôle d'intégrité, comme à l'étape 3.

## Acceptance criteria
- [ ] Une base v2 et une base v1 migrent en v3 sans perte : cartes, commentaires et exécutions relus à l'identique, `retouch_count` à 0
- [ ] Une migration interrompue laisse la base dans sa version d'origine
- [ ] Une base de version plus récente (4) est refusée au démarrage
- [ ] Les tests de migration existants attendent `user_version == 3` (changement de spec, story 21), sans autre assertion modifiée

## Seams under test
Seam du magasin SQLite : ouverture d'une base préparée à la main dans chaque version.

## Notes
Critère 24.
