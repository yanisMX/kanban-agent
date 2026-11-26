# 07: Prompts et résultat du juge

Status: in-progress
Blocked by: 00
Spec stories: 2, 6, 8, 9, 10, 13, 14, 15, 16, 43
Security boundary: yes

## What to build
Prompts `review.md` et `report/review_grid.md` (grille de présentation, interdiction de juger le contenu), `report/charts.md` (syntaxe des graphiques) et règle de réécriture complète dans `report/role.md`. `system_prompt("review")` ne dépend que du rôle et du type. `review_message` met la carte, le fil et le rapport dans une enveloppe échappée. Le validateur de `ReviewResult` refuse un résultat incohérent. `review_comment` compose le commentaire `reviewer`.

## Acceptance criteria
- [ ] Deux cartes de même rôle et type au contenu différent donnent le même prompt système
- [ ] `needs_fixes` sans critique, `satisfied` avec critiques, plus de 5 critiques ou une critique hors bornes sont refusés
- [ ] Le commentaire liste les critiques numérotées, ou dit « relecture satisfaisante »
- [ ] Les balises de la carte et du rapport sont échappées dans le message
- [ ] Retirer une règle du validateur rend un test rouge (F-016)
- [ ] Tous les tests existants passent

## Seams under test
Fonctions pures de `prompts` et `results`.

## Notes
Critères 3, 5, 6 et 23. L'utilisateur relit les nouveaux prompts avant la fusion. Le dictionnaire `FILES` de `tests/test_prompts.py` gagne les trois nouveaux fichiers à l'étape tests (sinon `load_prompts` lève `PromptsMissing` dans tous les tests existants).
