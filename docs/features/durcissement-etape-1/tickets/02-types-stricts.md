# 02: Budgets et clôture d'exécution typés strictement

Status: in-progress
Blocked by: None
Spec stories: 2, 3
Security boundary: yes

## What to build
Le budget d'une carte n'accepte plus de conversion implicite (booléen, chaîne). La clôture d'une exécution refuse un coût booléen, une durée non entière ou booléenne et un identifiant de session trop long.

## Acceptance criteria
- [ ] `create_card` et `update_card` refusent `max_budget_usd` à `True`, `False` ou `"2"` avec `InvalidInput`, sans rien écrire
- [ ] `max_budget_usd` à `2` (entier) et `0.5` restent acceptés
- [ ] `finish_run` refuse un `cost_usd` booléen avec `InvalidInput`, sans rien écrire
- [ ] `finish_run` refuse un `duration_ms` booléen ou non entier (`1.5`) avec `InvalidInput`, sans rien écrire
- [ ] `finish_run` refuse un `session_id` de plus de 200 caractères avec `InvalidInput` ; 200 caractères sont acceptés
- [ ] `finish_run` refuse un `cost_usd` `nan` ou `inf`, et un test le garde

## Seams under test
Seam 1 : `open_board(":memory:")`, méthodes publiques de `Board`.

## Notes
Relevé en 02-2, 03-1, 03-security-1, 06-1, 06-security-1 et final-security (M10).
