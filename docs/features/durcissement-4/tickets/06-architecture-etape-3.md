# 06: l'architecture de l'étape 3 décrit les protections réelles

Status: ready
Blocked by: 03
Spec stories: 12
Security boundary: no
Kind: docs

## What to build
`docs/features/kanban-etape-3-agents/architecture.md` décrit M16 par ce que le code garantit (« routes en 404, seam 7 ») et range parmi les risques acceptés le SSRF par résolution DNS, le pare-feu de sortie absent et les autres limites notées dans l'architecture de durcissement-4.

## Acceptance criteria
- [ ] M16 ne promet plus de contrat qui interdit de recréer `app.main`
- [ ] Les risques acceptés listent le SSRF par résolution DNS et renvoient au contrôle d'URL du ticket 03

## Seams under test
Aucun (document).

## Notes
Critère 12 de la spec.
