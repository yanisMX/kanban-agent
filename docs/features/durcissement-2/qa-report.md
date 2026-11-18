Status: pass

Les 7 critères d'acceptation passent. Je les ai exercés par scripts sur l'API du cœur (`open_board`, `Board`) et par les tests, sans modifier aucun fichier.

Critères :
1. pass. `finish_run` refuse avec `InvalidInput`, sans `OverflowError` :
   - Valeurs refusées : `cost_usd` = 1000.01, `10**400` et `2**63`, et `duration_ms` = 604800001, `10**400` et `2**63`.
   - Exemples de messages : « Coût invalide : '1000.01'. Un nombre de 0 à 1000 est attendu. », « Durée invalide : '604800001'. Un entier de 0 à 604800000 ms (7 jours) est attendu. »
   - Les bornes `cost_usd=1000` et `duration_ms=604800000` sont acceptées : l'appel renvoie une exécution `success`.
   - Je n'ai pas relu la base pour confirmer qu'aucune écriture n'a eu lieu : le refus intervient avant la transaction dans le code lu.
2. pass. La valeur recopiée est coupée à 50 caractères puis « … » pour `kind` (`start_run`) et pour `status`, `cost_usd` et `duration_ms` (`finish_run`), avec une chaîne de 200 caractères.
3. pass. `update_card` avec 5000 champs inconnus donne « f0 … f9, … 4990 autres omis ». Avec 13 champs, il donne « … 3 autres omis ».
4. pass. Une exécution `running` dont `started_at` vaut « pas une date » est traitée par `recover_interrupted_runs` : la carte porte le badge `failed`/`interrupted`. Les tests `test_server_starts_on_unreadable_started_at` (valeurs texte, vide et blob) passent pour `create_server`. Mon script n'a pas appelé `create_server` lui-même.
5. pass. Des `created_at` et `updated_at` de carte sans fuseau (`2026-01-01T10:00:00`) sont lus comme `2026-01-01 10:00:00+00:00`.
6. pass. `test_mcp_create_card_accepts_an_int_or_float_budget` passe par `create_server` et `call_tool("create_card")` avec 2 et 0.5, puis relit la carte en base (`tests/test_kanban_unknown_fields.py:98`).
7. pass. `make check` sort avec le code 0 : 283 tests passent, y compris les nouveaux.

Non-régression : `make check` est vert, et les suites des fonctionnalités précédentes (cartes, déplacements, exécutions, MCP, types stricts, démarrage) sont vertes dans les 283 tests.

Constats mineurs, repris de `reviews/final-security.md`, aucun bloquant :
- `_run` lit encore `ended_at` de façon stricte, hors périmètre de la spec.
- Une date illisible devenue `None` n'est pas journalisée.
- `_clip` n'attrape que `ValueError`.
- Aucun test ne couvre `finish_run` sur une exécution dont `started_at` est illisible.

Question ouverte (reprise de `reviews/final-security.md`) : quand `start_run` et `finish_run` seront exposés à l'étape 3, leurs refus devront-ils aussi être testés par cet adaptateur (F-014) ? Réponse recommandée : oui, en critère d'acceptation du ticket de l'étape 3 qui crée l'adaptateur.
