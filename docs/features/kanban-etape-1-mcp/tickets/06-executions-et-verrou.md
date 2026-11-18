# 06: Exécutions d'une carte et verrou d'exécution

Status: in-progress
Blocked by: 03
Spec stories: 30, 31, 32
Security boundary: yes
Kind: feature

## What to build
Le cœur expose l'ouverture et la clôture d'une exécution sur une carte, pour les futurs orchestrateurs (sans les exposer en MCP). Tant qu'une exécution est en cours, la carte refuse tout déplacement et toute modification. Deux ouvertures simultanées n'en créent qu'une. Un nettoyage passe en échec toute exécution restée en cours et donne à sa carte le badge Échec `interrupted`. Le coût et la durée sont toujours enregistrés à la clôture.

## Acceptance criteria
- [ ] Tant qu'une exécution est en cours, le déplacement et la modification sont refusés avec un message indiquant que la carte est verrouillée (critère 17, menace M6)
- [ ] Une seconde ouverture sur une carte déjà en exécution est refusée
- [ ] Deux ouvertures simultanées depuis deux connexions sur le même fichier de base n'en créent qu'une, l'autre est refusée (critère 17, menace M6)
- [ ] La clôture enregistre le statut, le coût et la durée de l'exécution, et lève le verrou ; chaque raison d'échec d'exécution se reflète sur la carte comme le décrit la spec
- [ ] Le nettoyage passe toute exécution en cours à l'échec, et sa carte porte le badge Échec avec la raison `interrupted` (critère 18, menace M13)

## Seams under test
Le tableau sur une base en mémoire (seam 1) ; deux tableaux sur le même fichier temporaire, dans deux fils lancés ensemble, pour l'ouverture concurrente (seam 2).

## Notes
Bloqué par 03 (donc après 04) parce que le verrou s'ajoute à la modification et au déplacement. Atomicité « vérifier puis écrire » : architecture et spec (transaction d'écriture ouverte d'emblée, index unique partiel).
