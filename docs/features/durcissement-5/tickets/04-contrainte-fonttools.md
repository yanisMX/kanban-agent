# 04: contrainte `fonttools<4.69` dans `requirements.txt`

Status: in-progress
Blocked by: None
Spec stories: 8
Security boundary: no
Kind: tooling

## What to build
`requirements.txt` porte la contrainte `fonttools<4.69` de `[tool.uv].constraint-dependencies` de `pyproject.toml`, avec un commentaire court qui renvoie à `pyproject.toml`. Un test lit les contraintes dans `pyproject.toml` et échoue si l'une d'elles manque dans `requirements.txt`. `pyproject.toml` et `uv.lock` ne changent pas.

## Acceptance criteria
- [ ] `requirements.txt` contient `fonttools<4.69`
- [ ] Un test lit `[tool.uv].constraint-dependencies` dans le vrai `pyproject.toml` et exige chaque contrainte dans `requirements.txt`
- [ ] Retirer la ligne de `requirements.txt`, ou changer la contrainte de `pyproject.toml` en `fonttools<4.70`, rend le test rouge (F-016, F-018)
- [ ] Tous les tests existants passent

## Seams under test
Seam 10 de l'étape 4 : fichiers du dépôt (`tomllib`, lecture de texte), comme `tests/test_deploy.py` (`_read`, `_code_lines`).

## Notes
Critère 8 de la spec ; architecture, ticket 04. `Kind: tooling` : le ticket touche `requirements.txt` (F-012).
