# 00: Outillage du pare-feu

Status: in-progress
Kind: tooling
Blocked by: None
Spec stories: 18, 21
Security boundary: no

## What to build
Les tests du contrat Compose lisent du YAML : `pyyaml` et `types-pyyaml` entrent dans le groupe de dépendances `dev`, verrouillés dans `uv.lock`. Le ticket vérifie aussi trois faits de l'environnement et les note dans son rapport : la version de Docker du runner de la CI (28.0 au moins, pour `gateway_mode_ipv4: isolated`), l'empreinte actuelle de `python:3.12-slim`, et si `docker compose logs --tail N` compte par conteneur.

## Acceptance criteria
- [ ] `pyyaml` et `types-pyyaml` sont des dépendances de développement verrouillées ; `make check` reste vert
- [ ] Le rapport donne la version de Docker du runner, l'empreinte de `python:3.12-slim` et le sens de `--tail`, chacun avec la commande ou la source qui le prouve

## Seams under test
`make check`.

## Notes
Architecture, « Découpage en tickets proposé », détail du ticket 00. F-012 : la porte de contrôle d'abord.
