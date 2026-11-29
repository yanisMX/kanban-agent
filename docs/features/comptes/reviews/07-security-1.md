# Security review 07, cycle 1

Status: clean

J'ai relu le ticket 07 (suppression d'une carte). Le code vérifié est entre le commit rouge 108e5f3 et HEAD. Aucun défaut bloquant.

J'ai suivi le seul point d'entrée nouveau, `DELETE /api/cards/{card_id:int}`, en entier :
- **Origine et session :** `SessionGuard` contrôle `Origin` sur DELETE et exige la session. Le cas `delete-card` est testé dans tests/test_api_session.py.
- **Identifiant de la carte :** il est filtré par le convertisseur `int`, donc seuls des chiffres passent.
- **Propriétaire :** il vient de la session (`owner(request)`) et passe par `_owned`. Une carte d'un autre compte donne 404 avec le même corps qu'une carte inconnue.
- **Verrou :** `CardLocked` est contrôlé dans une transaction `BEGIN IMMEDIATE`.
- **Dossier :** il est effacé après le commit, avec le chemin `root/<int>`.

La faille C22 (supprimer une carte pour remettre un plafond à zéro) est bien fermée. La suppression est logique : la ligne reste en base. `spent_since` et `spent_by_owner` ne filtrent pas `deleted_at`.

Pour C21 (suppression pendant une exécution), `start_run` refuse une carte supprimée. `next_card_to_run` l'exclut. Le dossier n'est créé qu'après `start_run`, donc un dossier effacé ne peut pas revenir.

Les méthodes de l'agent appelées sans propriétaire (`finish_run`, `recover_interrupted_runs`) n'agissent que sur une exécution `running`. Or une carte supprimée n'en a jamais.

Les 36 tests ciblés passent au premier plan : `pytest tests/test_api_delete.py tests/test_orchestrator_delete.py`, 36 passed. Aucune tâche ne tourne encore.

## Sécurité
- [minor] [hardening] app/orchestrator/card_files.py:109-113, `LocalCardFiles.remove` : il y a un petit intervalle entre `is_symlink()` et `shutil.rmtree`. Pendant cet intervalle, le dossier pourrait être remplacé par un lien. Pas de chemin d'attaque réaliste :
  - la racine des dossiers n'est écrite que par le serveur ;
  - la garde de chemins limite chaque agent à sa carte ;
  - aucune exécution ne tourne sur une carte supprimée ;
  - Python 3.12 refuse `rmtree` sur un lien (`OSError`, journalisé, réponse 204).

  Correctif possible : ouvrir le dossier avec `O_NOFOLLOW | O_DIRECTORY`, puis appeler `shutil.rmtree(dir_fd=...)`.
- [minor] [missing-mitigation] tests/test_api_delete.py:282 : la règle « ne suit aucun lien » de C21 n'est testée que pour un lien qui remplace le dossier lui-même. Aucun test ne vérifie qu'un lien placé dans le dossier et qui pointe hors de la racine est retiré sans effacer sa cible. Le code est correct, car `rmtree` ne suit pas les liens internes. Mais une régression vers un parcours écrit à la main ne serait pas détectée. Correctif : ajouter ce cas au test, avec la cible qui reste intacte.

## Open questions
None
