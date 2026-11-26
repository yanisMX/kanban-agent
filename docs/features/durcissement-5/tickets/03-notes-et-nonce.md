# 03: notes de graphiques bornées à la construction, ligne d'omission accordée, `nonce` vérifié

Status: in-progress
Blocked by: None
Spec stories: 2, 7, 10
Security boundary: yes

## What to build
`expand_charts` vérifie son `nonce` à l'entrée : 32 caractères hexadécimaux minuscules, sinon `ValueError` avec un message fixe. Il construit au plus `MAX_CHARTS` notes ; au-delà, il compte les blocs `chart` restants et ajoute une seule ligne d'omission, accordée en nombre : « … 1 autre bloc de graphique omis » ou « … N autres blocs de graphique omis ». `review_material` ne coupe plus les notes : il les prend telles quelles. Le Markdown réécrit ne change pas.

## Acceptance criteria
- [ ] `expand_charts` lève une erreur pour un `nonce` vide, trop court, trop long, non hexadécimal, en majuscules, contenant `/` ou `..`, ou suivi d'un saut de ligne, avec `target="image"` comme `target="table"`, même sans bloc `chart`
- [ ] Un `nonce` produit par `secrets.token_hex(16)` est accepté
- [ ] Pour un rapport de près de 2 Mo fait de blocs vides, `expand_charts` rend `MAX_CHARTS` notes plus une ligne qui donne le nombre exact des blocs restants
- [ ] Avec `MAX_CHARTS + 1` blocs, la ligne dit « … 1 autre bloc de graphique omis » ; avec `MAX_CHARTS + 5`, « … 5 autres blocs de graphique omis » ; avec `MAX_CHARTS` blocs, aucune ligne d'omission
- [ ] Les notes vues par le juge par `review_material` sont identiques à celles d'avant, au pluriel près
- [ ] Retirer le contrôle du `nonce`, remplacer `fullmatch` par `match`, retirer l'arrêt des notes ou l'accord du singulier rend un test rouge (F-016)
- [ ] Tous les tests existants passent

## Seams under test
Seam 4 de l'étape 4 : `expand_charts` (fonction pure, `tests/test_charts.py`). Seam 5 : `LocalCardFiles.review_material(…, "md")`, comme `tests/test_judge_bounds.py`, pour la note d'omission du juge. Aucune entrée exposée ne porte de `nonce` (le serveur le tire lui-même) : F-014 ne s'applique pas au critère 7.

## Notes
Critères 2, 7 et 10 de la spec ; architecture, ticket 03 et décisions 1 et 2.
- Attente changée par la spec, pas affaiblie : `test_one_block_over_the_cap_is_counted_in_the_omission_line` (`tests/test_judge_bounds.py`) attend désormais « … 1 autre bloc de graphique omis », toujours par égalité exacte.
- Les tests de refus du `nonce` utilisent `try/except` puis `raise AssertionError` (F-015).
- `ChartExpansion` garde ses trois champs : pas de nouveau champ, pas de squelette.
