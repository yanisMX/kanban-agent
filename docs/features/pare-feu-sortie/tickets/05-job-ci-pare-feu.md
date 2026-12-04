# 05: Job CI du pare-feu

Status: in-progress
Kind: tooling
Blocked by: 02, 04
Spec stories: 18
Security boundary: yes

## What to build
Un job `pare-feu` de la CI construit les images et lance la vraie pile `docker compose` (avec un `.env` de test sans secret). Un pilote, sur l'hôte de la CI, lance les sondes `stack` dans le conteneur `agent`, lit les logs du proxy, compte une ligne par refus, puis arrête le proxy, vérifie que rien ne sort, et le relance. Le premier écart rend la CI rouge avec un message clair.

## Acceptance criteria
- [ ] Le job vérifie les critères 1 à 10 de la spec, chacun avec une destination unique, sur la vraie pile (critère 18)
- [ ] Un écart (règle retirée du proxy, `agent` rattaché au réseau de sortie, ligne de log manquante) rend le job rouge : prouvé par une mutation rejouée (F-016)
- [ ] Le job n'utilise aucun secret du dépôt

## Seams under test
Seam 1 : la pile réelle par `scripts/egress_stack_check.py`.

## Notes
Architecture, « Seams sous test » (seam 1) et risques acceptés (`nip.io`). Placé après le proxy : plus tôt, il serait rouge.
