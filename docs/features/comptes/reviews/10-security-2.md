# Security review 10, cycle 2

Status: clean

J'ai relu le diff `eb7aa6e..HEAD`. Le seul changement de code est un test ajouté : `test_deleting_a_member_card_does_not_reset_the_api_key_cap`, dans `tests/test_orchestrator_queue.py:231-247`. Les autres fichiers changés sont `state.json` et la review 10-3. Le test passe par `reconcile_once` (F-004). Il ferme le point bloquant de 10-security-1 : la protection C22 a maintenant un test pour le plafond de la clé API.

Selon la consigne, je n'ai pas lancé `make check`. J'ai lancé les tests ciblés dans une copie faite par `git archive`, hors du dépôt : `test_orchestrator_queue.py` et `test_orchestrator_guards.py`, 66 tests passés. Ensuite j'ai rejoué la mutation M7 dans cette copie : `AND c.deleted_at IS NULL` dans `api_key_spent_since` (`app/kanban/sqlite_store.py:523-530`). Résultat : le nouveau test devient rouge, et les 19 autres tests restent verts. M7 est donc tuée.

J'ai supprimé la copie, et le dépôt est propre. Une erreur de ma part : une commande a copié `sqlite_store.py` par erreur dans le dossier `/tmp/x`, qui existait déjà. J'ai supprimé ce fichier. Le reste du dossier `/tmp/x` n'a pas changé.

## Sécurité
- Aucun point nouveau. Le point bloquant de 10-security-1 (M7, C22) est corrigé et prouvé par une mutation.
- [minor] [hardening] `app/orchestrator/reconciler.py:102` : l'ensemble `_cap_notified` ne se vide jamais. Ce point reste ouvert depuis 10-security-1. Il n'a pas de vrai risque avec ce volume.
- [minor] [hardening] `app/server.py:83` : `api_key_available` est lu seulement au démarrage. Ce point reste ouvert depuis 10-security-1. Le README du ticket 12 peut le dire.

## Open questions
None
