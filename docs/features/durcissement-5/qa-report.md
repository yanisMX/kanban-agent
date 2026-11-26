# Acceptation : durcissement 5

Status: pass

## Preuves générales
- `make check` : 1359 passed en 214 s, exit 0 (critère 11).
- Un lancement ciblé de `tests/test_review_material.py`, `tests/test_charts.py` et `tests/test_conversion.py` a été mis en arrière-plan après 180 s. Je n'ai pas lu son résultat. Ces fichiers sont couverts par `make check`, qui est vert.

## Critères
1. Pass. `tests/test_judge_bounds.py:102` est paramétré sur chaque séparateur de `splitlines`. `tests/test_orchestrator_review.py:463` couvre le chemin complet. `_flat` dans `app/orchestrator/results.py:84` remplace chaque séparateur par une espace.
2. Pass. Les bornes et le compteur de blocs restants sont couverts par `tests/test_charts.py` (par exemple la ligne 320). Ils passent dans `make check`. La revue finale de sécurité confirme qu'aucune note n'est construite après `MAX_CHARTS`.
3. Pass. Le tri et la coupe à `max_pages` côté Python sont dans `app/orchestrator/conversion.py:249-261`, testés dans `tests/test_review_material.py`.
4. Pass. `tests/test_review_material.py:379` vérifie qu'un fichier `page-x.png` ou `autre.png` est ignoré sans exception.
5. Pass. `tests/test_review_material.py:439` passe un rapport hostile par `review_material` avec le vrai rendu Typst. Il vérifie l'absence d'image plantée et de connexion locale.
6. Pass. `tests/test_server.py:127` démarre `create_app` sur une base avec une exécution `running`. Il vérifie la carte « En revue », « Relecture interrompue » et l'absence de badge.
7. Pass. `app/orchestrator/charts.py:184` fait un `fullmatch` du nonce et lève `ValueError("nonce invalide")`. Les tests sont `tests/test_charts.py:550`, `556` et `568`.
8. Pass. `requirements.txt` contient `fonttools<4.69`, comme `pyproject.toml:26`. Le test de comparaison des deux fichiers passe dans `make check`.
9. Pass. J'ai lancé deux fois en parallèle `-k over_its_time_is_killed`, en plus d'une troisième suite en parallèle. Les deux lancements ont donné 3 passed en 9 s.
10. Pass. `app/orchestrator/charts.py:235` produit « … 1 autre bloc de graphique omis ». Le test singulier est à `tests/test_charts.py:580`.
11. Pass (voir `make check`).

## Non-régression
Aucun test existant en échec. La revue de sécurité finale (`docs/features/durcissement-5/reviews/final-security.md`) est `clean`, avec seulement des mineures de durcissement déjà notées.

## Open questions
Aucune.
