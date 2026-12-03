# 02: Topologie Compose et image

Status: in-progress
Blocked by: 01
Spec stories: 5, 6, 11, 13, 21, 22, 23, 24, 26
Security boundary: yes

## What to build
`docker-compose.yml` gagne le réseau `interne` (`internal: true`, passerelle isolée) et le service `proxy` : image `python:3.12-slim` épinglée par empreinte, fichier du proxy monté en lecture seule, utilisateur non root, système de fichiers en lecture seule, toutes capacités retirées, `no-new-privileges`, aucun port publié, `restart: unless-stopped`, mémoire bornée, contrôle de santé. `agent` n'est que sur `interne`, dépend de `proxy` et reçoit `EGRESS_PROXY_URL`. `caddy` est sur les deux réseaux. Le `Dockerfile` pose `EGRESS_PROXY_REQUIRED=1`. Le nom de projet et les volumes ne changent pas.

## Acceptance criteria
- [ ] Le service `proxy` a l'image épinglée par empreinte, `restart: unless-stopped`, aucun `ports:`, un utilisateur non root, `read_only`, `cap_drop: ALL` (critère 16)
- [ ] `agent` n'est rattaché qu'à `interne` ; `caddy` et `proxy` aux deux réseaux ; `interne` est `internal: true` avec la passerelle isolée (critère 17)
- [ ] `EGRESS_PROXY_URL` de `agent` pointe vers le nom et le port du service `proxy` (F-018)
- [ ] `name: agent-hetzner` et les noms des volumes sont inchangés (critère 17)
- [ ] Le `Dockerfile` pose `EGRESS_PROXY_REQUIRED=1`
- [ ] `deploy/cloud-init.yml` n'a besoin d'aucun changement (critère 21)

## Seams under test
Seam 4 : `tests/test_deploy.py`, lecture YAML des vrais fichiers.

## Notes
Architecture, « Données et configuration » et menaces E4 à E6, E10, E12, E15. Relire l'empreinte au moment du ticket (ticket 00).
