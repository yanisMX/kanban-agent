# Security review 10, cycle 1

Status: blocking

J'ai relu le diff complet `ff8b210~1..HEAD`. Il touche `app/orchestrator/reconciler.py`, `app/orchestrator/profiles.py`, `app/server.py`, les tests et l'outillage xdist. J'ai suivi chaque entrée du ticket : candidates de `Board.schedule`, plafonds en base, `ANTHROPIC_API_KEY` vers `api_key_available`. Le code applique C17, C19, C20, C22 et C30 dans l'ordre fixé par l'architecture. Les commentaires d'attente contiennent seulement des montants, aucun secret. L'identité vient de `card.owner_id` (F-007).

Je n'ai pas lancé `make check`. J'ai lancé les tests ciblés dans une copie hors du dépôt, faite par `git archive` : 101 tests, tous passés. Ensuite j'ai rejoué 8 mutations dans cette copie. 7 sont tuées :
- M8 : la dépense par compte ignore les cartes supprimées. 1 test rouge.
- M9 : le plafond de la clé API s'applique aussi à l'admin. 2 tests rouges.
- M10 : le contrôle « compte désactivé » est retiré. 4 tests rouges.
- M11 : le contrôle « clé absente » est retiré. 4 tests rouges.
- M12 : le plafond personnel est retiré. 6 tests rouges.
- M13 : le plafond absolu est retiré. 4 tests rouges.
- M14 : plusieurs lancements par passage. 3 tests rouges.

M7 survit : 317 tests verts sur tous les fichiers qui parlent de la dépense de la clé API ou de la suppression. J'ai supprimé la copie, et le dépôt est propre.

## Sécurité
- [blocking] [missing-mitigation] [tests] `app/kanban/sqlite_store.py:523-530` (`api_key_spent_since`) : la protection C22 et la story 47 du ticket n'ont pas de test pour le plafond de la clé API. Ici, C22 veut dire qu'une suppression de carte ne remet pas le plafond à zéro. Mutation M7 : j'ajoute `AND c.deleted_at IS NULL` à la requête, et les 317 tests restent verts. Le code actuel est correct, mais rien ne garde ce comportement. Actif à risque : la dépense de la clé API. Entrée : `DELETE /api/cards/{id}` par un proche. Si ce code régresse, un proche peut supprimer ses cartes pour remettre à zéro le plafond de la clé API, qui est commun à tous les proches. Test à ajouter par `reconcile_once` : une carte d'un proche a une exécution de clé API qui monte jusqu'au plafond. On supprime la carte. Une deuxième carte d'un proche reste alors bloquée, avec le commentaire « Plafond du jour de la clé API atteint ».
- [minor] [hardening] `app/orchestrator/reconciler.py:102` : l'ensemble `_cap_notified` ne se vide jamais. Il grossit d'une entrée par carte bloquée, par cause et par jour. Le volume reste faible (projet mono-utilisateur, proches invités), donc ce n'est pas un vrai risque. On peut retirer les clés des jours passés.
- [minor] [hardening] `app/server.py:83` : `api_key_available` est lu une seule fois, au démarrage. Après l'ajout ou le retrait de `ANTHROPIC_API_KEY`, il faut redémarrer. C'est cohérent avec la lecture unique de la configuration. Le README (ticket 12) peut le dire.

## Open questions
1. Le point sur M7 doit-il bloquer, alors que le code est juste ? Recommandation : oui. Le barème rend bloquante toute protection du modèle de menaces sans test. F-016 est `[hard]`. La story 47 fait partie du ticket 10. La correction est un seul test, en phase `tests-fix`.
