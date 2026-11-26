# 01: rendu des pages borné en Python, rapport hostile sur le rendu, tests de durée stables

Status: in-progress
Blocked by: None
Spec stories: 3, 4, 5, 9
Security boundary: yes

## What to build
`render_pages` garde au plus `max_pages` pages, triées par numéro, quoi que Typst ait écrit dans le dossier temporaire. Seuls les noms `page-<chiffres ASCII>.png` comptent ; tout autre fichier est ignoré sans exception. L'omission des pages de plus de 3 Mo vient après la coupe. Un rapport hostile passe aussi par le rendu des pages dans les tests. Les deux tests de dépassement de durée tirent le PID du processus lancé, et non d'un fichier écrit par le script, pour ne plus dépendre de la charge de la machine.

## Acceptance criteria
- [ ] Quand le dossier temporaire contient 12 pages, `render_pages(..., max_pages=10)` et `review_material(1, "pdf")` rendent les 10 premières, dans l'ordre numérique (pas alphabétique)
- [ ] `page-x.png`, `autre.png` et `page-٣.png` (chiffre non ASCII) sont ignorés, sans exception
- [ ] Une page de plus de 3 Mo parmi les 10 premières est omise sans faire entrer la page 11
- [ ] Un rapport hostile (PNG déposés sous `chart.png` et sous un faux `.graphiques-<nonce>/1.png`, image `data:`, image sur une URL locale, Typst brut) passé par `LocalCardFiles.review_material` donne des pages ; la source Typst rendue ne contient que l'image du graphique du serveur, ni `#read` ni `data:` ; aucune connexion locale n'est reçue
- [ ] `test_a_rendering_over_its_time_is_killed` et `test_a_conversion_over_its_time_is_killed` passent quand deux suites tournent en même temps, et prouvent toujours que le processus lancé est tué
- [ ] Retirer la coupe à `max_pages`, accepter `\d` au lieu de `[0-9]`, ou retirer `process.kill()` dans `_run` rend un test rouge (F-016)
- [ ] Tous les tests existants passent

## Seams under test
Seam 5 de l'étape 4 : `render_pages` et `LocalCardFiles.review_material` avec les vrais pandoc et Typst, et un faux `typst` (`fake_typst` de `tests/test_review_material.py`) pour choisir les fichiers écrits ; `convert_report` pour le test de durée de la conversion. Entrée exposée (F-014) : `review_material`, que l'orchestrateur appelle. Spy sur `asyncio.create_subprocess_exec` pour les PID.

## Notes
Critères 3, 4, 5 et 9 de la spec ; architecture, ticket 01 et « Tests de durée ».
- Critère 4 en rouge : aujourd'hui `int("x")` lève `ValueError`. Le test l'attrape et lève `AssertionError` (F-015).
- Tests verts d'avance (F-010) : le rapport hostile (chaîne partagée avec `convert_report`), `autre.png` (déjà écarté par le motif), et les deux tests de durée réécrits s'ils sont comptés comme nouveaux. Garder leurs noms.
- Les helpers de `tests/test_conversion.py` (`hostile_markdown`, `hostile_images`, `listener`, `no_connection`, `wrap_tool`) peuvent être recopiés ; ne pas modifier les tests existants pour les déplacer.
- Story 9 : citer dans le rapport au moins 5 lancements de deux suites en parallèle.
