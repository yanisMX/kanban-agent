# 02: commentaire du juge sur une seule ligne, redémarrage prouvé par `create_app`

Status: in-progress
Blocked by: None
Spec stories: 1, 6
Security boundary: yes

## What to build
Dans le commentaire signé `reviewer`, chaque séparateur de ligne reconnu par `str.splitlines` devient une espace : `\n`, `\r`, `\v`, `\f`, `\x1c`, `\x1d`, `\x1e`, `\x85`, U+2028, U+2029. Un caractère donne une espace (`\r\n` en donne deux, comme aujourd'hui). Un test démarre le serveur composé sur une base où une relecture est restée `running`, et vérifie le nettoyage par l'entrée exposée.

## Acceptance criteria
- [ ] Pour chacun des dix séparateurs, une critique qui le contient, suivi de `2. [Page 9] faux`, donne un commentaire de deux lignes, sans ligne qui commence par `2. `
- [ ] Aucun caractère que `str.splitlines` traite comme séparateur ne crée de ligne dans le commentaire (test sur tous les points de code)
- [ ] Par l'orchestrateur : un juge qui rend `needs_fixes` avec U+2028 et `\x85` dans ses critiques laisse dans le fil un commentaire `reviewer` d'une ligne d'en-tête et d'une ligne par critique
- [ ] `create_app` démarré sur une base avec une exécution `review` restée `running` montre la carte « En revue », le commentaire « Relecture interrompue » signé `reviewer`, et aucun badge
- [ ] Retirer un séparateur de la table rend un test rouge (F-016)
- [ ] Tous les tests existants passent

## Seams under test
Seam 6 de l'étape 4 : `review_comment` (fonction pure). Entrée exposée (F-014) : seam 8, `Orchestrator.reconcile_once()` avec `FakeRunner(review=…)` de `tests/orchestrator_fakes.py`. Seam 9 : `create_app(env, runner=FakeRunner(), clock=…)` avec `TestClient`, lecture de la carte par `POST /mcp`.

## Notes
Critères 1 et 6 de la spec ; architecture, ticket 02.
- La liste des dix séparateurs est écrite dans le test : c'est la liste de la spec. Placer chaque séparateur au milieu du champ : `str_strip_whitespace` retire déjà ceux du début et de la fin.
- Ne pas utiliser `" ".join(text.splitlines())` : il fusionne `\r\n` et casse `test_line_breaks_in_a_critique_field_become_spaces`.
- Le test de `create_app` est vert d'avance (`factory_green_ok`) : le nettoyage existe. Préparer la base comme `tests/test_kanban_runs.py` (story 29), puis fermer le tableau avant `create_app`. Mutation à citer : retirer le nettoyage au démarrage le rend rouge.
