# 01: Schéma v2, migration et phase d'une carte « En cours »

Status: in-progress
Blocked by: 00
Spec stories: 5, 6, 7, 13, 56
Security boundary: yes

## What to build
La base passe au schéma v2 à l'ouverture, sans perte, en une seule transaction (section « Données » et `sqlite_store` de l'architecture) : une base neuve est créée en v2, une base v1 est reconstruite (cartes « En cours » en phase `triage`), une base plus récente que le code est refusée. Une horloge injectée fournit toutes les dates du tableau. Le déplacement pose la phase : `triage` à l'entrée « En cours » depuis « À faire », « Besoin de précisions » ou par acquittement, `work` depuis « En revue », aucune ailleurs. La phase est visible dans les cartes renvoyées par MCP et refusée par `update_card`. Restes mineurs repris : `_clip` attrape toute exception, `ended_at` lu avec tolérance, `finish_run` sur un `started_at` illisible.

## Acceptance criteria
- [ ] Une base créée au schéma de l'étape 2, avec des cartes dans chaque statut, des commentaires et des exécutions (dont une date illisible), s'ouvre en v2 avec le même contenu ; ses cartes « En cours » ont la phase `triage`
- [ ] Une base de version future refuse de s'ouvrir avec `SchemaVersionError`, sans être modifiée
- [ ] Chaque déplacement vers « En cours » pose la phase attendue ; tout autre déplacement l'efface
- [ ] `update_card` refuse `stage`, par `Board` et par l'outil MCP (F-014)
- [ ] Les dates des cartes, commentaires et exécutions viennent de l'horloge injectée
- [ ] La contrainte « phase non nulle si et seulement si « En cours » » est vérifiée par la base

## Seams under test
Seams 1, 2 et 8 de l'architecture : `Board` sur `open_board(..., clock=...)`, base v1 écrite en SQL brut puis ouverte, `create_server(env)` avec `call_tool`.

## Notes
Critères 3 et 31 de la spec. Question tranchée 2 : `in_review → in_progress` donne `work` quel que soit l'acteur. Menace M15 : sauvegarde de la base avant le déploiement (question tranchée 9).
