# Security review 11, cycle 1

Status: clean

J'ai relu le diff `ed07c73~1..HEAD` dans `app/orchestrator/reconciler.py`, `app/web/api.py`, `app/server.py`, `app/kanban/accounts.py` et `app/kanban/model.py`. J'ai suivi les deux entrées de ce ticket. La première est `GET /api/schedule` (frontière F11). Le compte vient de `account_of(scope)`, donc de la session seule (F-007). La requête SQL `spent_by_owner` est paramétrée. La source vient du rôle relu en base. La seconde entrée est `resets_at`, la sortie de l'agent (frontières F13 et F15). La source de la pause est celle de l'exécution, fixée au lancement, et jamais relue de la requête. La pause reste plafonnée à 24 h. Les protections C17, C19 et C20 sont en place et testées. Les 19 tests du ticket passent. Je n'ai pas lancé `make check`. J'ai fait 4 mutations de sécurité dans une copie hors du dépôt, supprimée ensuite. Chacune met des tests au rouge : pause toujours sur l'abonnement (6 rouges) ; pas de plafond de 24 h (1 rouge) ; compte pris de `?account_id` (1 rouge) ; source `api_key` en dur dans la route (2 rouges).

## Sécurité
- [minor] [hardening] app/web/api.py, `read_schedule` : la pause `api_key` est commune à tous les proches. Un proche voit donc qu'un autre proche a atteint la limite de la clé API. Il ne voit ni la carte ni le compte de cet autre proche, donc la fuite est faible. C'est le comportement voulu (critère 24). Rien à corriger.
- [minor] [hardening] app/web/api.py, `read_schedule` : la branche `account is None` (défense en profondeur) n'a pas de test. Le gardien de session la bloque déjà, et `test_the_schedule_needs_a_session_cookie` le prouve.

## Open questions
Aucune.
