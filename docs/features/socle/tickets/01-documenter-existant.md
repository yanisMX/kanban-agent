# 01: Documenter l'existant

Status: ready
Blocked by: 00
Spec stories: —
Security boundary: no
Kind: docs

## What to build
`docs/architecture.md` décrit le système tel qu'il est avant la première fonctionnalité : ses 10 sections sont remplies à partir du code.

## Acceptance criteria
- [ ] Chaque module existant apparaît dans « Modules » avec sa responsabilité
- [ ] Les invariants déjà respectés par le code sont listés, avec le contrôle qui les vérifie ou « non vérifié »
- [ ] « Limites » liste les dettes et les zones sans tests

## Seams under test
Aucun : ticket de documentation, sans code ni test.

## Notes
Ticket `Kind: docs` : `factory next` le confie à `factory-architect` ; son garde-fou n'accepte que des documents modifiés.
