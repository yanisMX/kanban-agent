# 04: Contrôles du déploiement

Status: in-progress
Blocked by: 02
Spec stories: 19, 20
Security boundary: yes

## What to build
Un script de sondes, bibliothèque standard seule, lancé dans le conteneur `agent` par `docker compose exec`, rend un JSON par sonde. En mode `deploy` : la sortie par le proxy vers les clés Google réussit, les métadonnées (`169.254.169.254`) sont injoignables en direct et refusées par le proxy, et un nom externe ne se résout pas. `server-deploy.sh` lance ces sondes après `/health` ; une sonde en échec fait échouer le déploiement avec un message clair, sans retour arrière automatique.

## Acceptance criteria
- [ ] `server-deploy.sh` lance les sondes `deploy` après `/health` et échoue, avec un message qui nomme la sonde, si l'une d'elles échoue (critère 19)
- [ ] La sonde des métadonnées échoue si le conteneur joint `169.254.169.254` en direct ou si le proxy accepte ce `CONNECT` (critère 20)
- [ ] Le script de sondes sort avec un code non nul dès qu'une sonde échoue, et 0 seulement si toutes passent
- [ ] `scripts/deploy-hook.sh` et `deploy/cloud-init.yml` restent identiques entre eux

## Seams under test
Seam 4 : `tests/test_deploy.py` (contrat de `server-deploy.sh`) ; le script de sondes testé en local contre de faux serveurs.

## Notes
Architecture, « Interfaces » (`scripts/egress_probe.py`) et « Contrôles ». Le point `.kanban-deployed` n'avance qu'après toutes les sondes.
