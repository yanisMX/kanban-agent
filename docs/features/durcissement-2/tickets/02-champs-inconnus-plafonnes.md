# 02: La liste des champs inconnus est plafonnée, le budget MCP reste accepté

Status: in-progress
Blocked by: None
Spec stories: 3, 5
Security boundary: yes

## What to build
Une modification de carte avec des milliers de champs inconnus produit un message court : au plus 10 noms cités, puis « … N autres omis ». Un test de caractérisation prouve en plus que l'outil MCP de création de carte accepte un budget entier ou décimal.

## Acceptance criteria
- [ ] 11 noms inconnus : 10 cités, dans l'ordre reçu, puis « … 1 autres omis » (forme de la spec, même au singulier)
- [ ] 10 noms inconnus : tous cités, sans suffixe
- [ ] 1 000 noms inconnus : message court, par `Board` et par l'outil MCP de modification
- [ ] La suite du message (liste des champs modifiables) est inchangée
- [ ] L'outil MCP de création accepte un budget de `2` et de `0.5` (test vert d'avance, marqué comme caractérisation)

## Seams under test
Seam 1 : `open_board(":memory:")`. Seam 3 : `create_server(env)` avec `call_tool` en mémoire (F-014 : entrée exposée du refus).

## Notes
Critères 3 et 6 de la spec. Question tranchée 4.
