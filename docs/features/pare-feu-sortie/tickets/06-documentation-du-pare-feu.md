# 06: Documentation du pare-feu

Status: ready
Kind: docs
Blocked by: 05
Spec stories: 16, 25
Security boundary: no

## What to build
`docs/architecture.md` décrit le proxy de sortie, les deux réseaux et les contrôles ; les risques acceptés remplacent « pare-feu de sortie absent » par ceux de cette fonctionnalité. Le README explique le pare-feu, la lecture des refus par `logs.yml`, et lève la règle « aucun proche avant le pare-feu ». `CLAUDE.md` décrit le service `proxy` dans la section production.

## Acceptance criteria
- [ ] `docs/architecture.md`, le README et `CLAUDE.md` décrivent le pare-feu, sans ancienne mention d'un pare-feu absent (critère 22)
- [ ] La règle « aucun proche avant le pare-feu » est levée là où elle est écrite
- [ ] Le README dit comment lire les refus par `logs.yml` (critère 20)

## Seams under test
Relecture.

## Notes
Le critère 23 (production) reste à l'administrateur après le déploiement.
