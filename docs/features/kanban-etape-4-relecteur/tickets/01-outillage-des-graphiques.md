# 01: Outillage des graphiques

Status: in-progress
Blocked by: None
Spec stories: 37
Security boundary: no
Kind: tooling

## What to build
`matplotlib` est épinglé (`pyproject.toml`, `requirements.txt`, `uv.lock`). `charts.py` et `chart_draw.py` sont créés **à l'étape code**, avec docstring et fonctions `raise NotImplementedError`, dans le même commit que leurs contrats import-linter : `charts` est pur, `chart_draw` n'importe rien de l'application, et les deux sont sources du contrat du SDK. Les tests rouges lisent `pyproject.toml` et `requirements.txt` comme du texte, sans importer les modules.

## Acceptance criteria
- [ ] `matplotlib` est épinglé à la même version dans `pyproject.toml` et `requirements.txt`, et `uv.lock` correspond
- [ ] Les contrats import-linter de `charts` et `chart_draw` existent, et chacun refuse une importation interdite (F-016)
- [ ] Le test du contrat SDK de durcissement-4 passe avec les deux nouveaux modules
- [ ] Tous les tests existants passent

## Seams under test
Lecture de `pyproject.toml` et `requirements.txt` ; `lint-imports` sur une copie du code.

## Notes
Critère 22 (contrats). Contrainte d'ordre de l'architecture : un squelette créé plus tôt casserait le test du contrat SDK.
