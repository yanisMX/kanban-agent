# 08: Paramètres facultatifs

Status: in-progress
Blocked by: 06
Spec stories: 55, 56
Security boundary: no

## What to build
`subject`, `goal` et `audience` deviennent facultatifs ; `depth` vaut `summary` par défaut. Le message envoyé à l'agent n'écrit aucune ligne pour un champ absent. Les prompts du tri et du Rapport disent de déduire le sujet du titre et de la description, et de demander des précisions s'il manque l'essentiel. La description de l'outil `create_card` le dit.

## Acceptance criteria
- [ ] `POST /api/cards` et `create_card` par MCP acceptent une carte sans `subject`, `goal`, `audience` ni `depth` ; `depth` vaut `summary` ; les cartes existantes restent valides (critère 30)
- [ ] Le message de l'agent ne contient aucune ligne vide pour un champ absent (critère 30)
- [ ] `task_type` et `output_format` restent obligatoires
- [ ] Tous les tests existants passent

## Seams under test
`create_app` (route et `/mcp`) ; `Prompts.user_message`.

## Notes
Les prompts modifiés sont à relire par l'élève (comme à l'étape 3 : la carte dit quoi produire, jamais comment se comporter).
