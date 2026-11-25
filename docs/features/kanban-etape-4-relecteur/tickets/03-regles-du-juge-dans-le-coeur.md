# 03: Cœur : les règles du juge

Status: in-progress
Blocked by: 02
Spec stories: 19, 20, 21, 22, 24, 25, 28, 29, 32, 34, 35
Security boundary: yes

## What to build
Le cœur applique les issues du juge sur une exécution `review` : `satisfied` mène « En revue », `needs_fixes` repasse en phase de réalisation tant que le plafond de 2 retouches n'est pas atteint, puis mène « En revue » avec les critiques. L'acteur est `reviewer`. Un échec du juge mène « En revue » sans badge. Au démarrage, une relecture interrompue est close en échec, et sa carte passe « En revue » sans badge avec un commentaire. `retouch_count` est remis à 0 à chaque entrée « En cours ». « Terminé » est réservé à `user`, par toutes les entrées.

## Acceptance criteria
- [ ] `satisfied` → « En revue » ; `needs_fixes` sous le plafond → phase de réalisation et `retouch_count` + 1 ; `needs_fixes` au plafond → « En revue », sans Échec
- [ ] Un échec du juge et une relecture interrompue mènent « En revue » sans badge, avec un commentaire
- [ ] `move_card` vers « Terminé » par un acteur autre que `user` est refusé, par appel direct et par stdio (`KANBAN_ACTOR`) (F-014) ; par HTTP, seul le jeton `user` existe (tout autre jeton reçoit 401) et son passage en « Terminé » reste accepté (critère 18)
- [ ] Un rejet remet `retouch_count` à 0 ; le 3ᵉ rejet pose `too_many_rejections`
- [ ] Pour chaque règle, retirer le contrôle rend un test rouge (F-016)
- [ ] Tous les tests existants passent

## Seams under test
Le cœur `Board` sur une base de test ; l'adaptateur MCP et `create_app` pour le refus de « Terminé ».

## Notes
Critères 10, 15 et 18, et la partie cœur des critères 7, 9, 12 et 14. Tests existants dont l'attente change : voir l'architecture (dont `test_kanban_runs.py::test_recover_fails_every_running_run_and_marks_cards_interrupted`). Le stdio `create_server` appelle aussi `recover_interrupted_runs(actor)` au démarrage : l'auteur du commentaire « Relecture interrompue » est fixé à `reviewer` par le cœur, quel que soit `actor`.
