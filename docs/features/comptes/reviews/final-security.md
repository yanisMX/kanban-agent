# Final security review

Status: clean

J'ai relu le diff complet `main...HEAD` du code et du déploiement (28 fichiers). J'ai suivi chaque point d'entrée :
- `POST /api/session` : `FirebaseVerifier`, puis `Accounts.sign_in`.
- `SessionGuard` : `Origin`, puis le cookie `__Host-session`.
- Toutes les routes `/api/*`, dont `/api/admin/*`.
- `/mcp`, le stdio et la route Bearer du livrable : propriétaire = administrateur.
- L'orchestrateur : candidates, trois plafonds, source de facturation, `_billing_env`.
- La migration v4 et `ADMIN_EMAIL`.

Chaque protection C1 à C30 du modèle de menaces existe dans le code. Le SQL est paramétré partout. Aucun secret n'apparaît dans un journal, une erreur ou une réponse. Le propriétaire vient toujours de la session ou de l'administrateur résolu au démarrage.

Tests ciblés lancés au premier plan, sans `make check` : 547 réussis (`test_api_*`, `test_firebase_verifier`, `test_kanban_isolation`, `test_billing_options`, `test_orchestrator_billing/queue/pause`, `test_hardening`, `test_accounts_migration`, `test_deliverable`, `test_agent_env`, `test_token_separation`). Plus tard, j'ai lancé un ensemble plus large dans la copie, sans mutation : 1 231 réussis et 4 échecs. Ces 4 échecs viennent de `test_kanban_contracts.py::test_sqlite_database_files_are_ignored_by_git`, parce que la copie n'est pas un dépôt Git. Ils ne viennent pas du code.

Mutations rejouées dans la copie : 32 au total. 26 donnent du rouge, par exemple :
- `Origin` sautée sur `POST /api/session` : 18 rouges.
- `email_verified` ignoré : 2 rouges.
- `issuer` retiré : 1 rouge.
- Âge maximal de la session ignoré : 1 rouge.
- Sessions gardées à la désactivation : 2 rouges.
- `HttpOnly` retiré : 1 rouge.
- Plafond personnel retiré : 6 rouges.
- Plafond de la clé API retiré : 5 rouges.
- Carte d'un propriétaire désactivé lancée : 4 rouges.
- Contrôle de la clé absente retiré : 4 rouges.
- Proche facturé sur l'abonnement : 19 rouges.
- Les deux secrets passés ensemble : 3 rouges.
- `MissingCredential` retiré : 1 rouge.
- Filtre `owner_id` de `find_cards` retiré : 10 rouges.
- Champs d'identité acceptés : 8 rouges.
- Cookie reçu adopté : 1 rouge.
- Carte supprimée lisible : 8 rouges.
- Suppression pendant une exécution : 3 rouges.
- `start_run` sur une carte supprimée : 2 rouges.
- `caller` sans contrôle du rôle : 13 rouges.
- `uid` qui ne fait plus foi : 2 rouges.
- Désactivation de soi permise : 1 rouge.
- `remove` qui suit un lien : 1 rouge.
- Budget en cours non compté (par compte, clé API, global) : 4, 4 et 8 rouges sur l'ensemble élargi.

La mutation « budget en cours non compté par compte » restait verte sur le premier ensemble de fichiers. Elle donne 4 rouges sur l'ensemble élargi : pas de trou.

Les 4 mutations restées vertes :
- n° 28 et n° 4 : deux contrôles de défense en profondeur sans test (voir les constats).
- n° 22 (secret de session lu dans `Authorization`) et n° 30 (invitation consommée réutilisable) : mutations équivalentes, sans chemin réel. Un jeton Bearer n'est pas une session valide, donc la réponse reste 401. Une invitation consommée a toujours un compte à la même adresse, et le compte est trouvé avant l'invitation.

Points non vérifiés :
- Le pare-feu de sortie (SSRF et exfiltration par `WebFetch`) : risque accepté, ticket tooling séparé à faire avant d'inviter un proche (décision approuvée).
- C18, l'absence de `.credentials.json` dans le volume : vérification manuelle du critère 36.
- La conformité réelle de Firebase en production (fournisseurs, `email_verified`).

## Sécurité
- [minor] [missing-mitigation] /Users/yanismohamed/dev/kanban-agent/app/kanban/accounts.py:247-250 (`_require_admin`) : la vérification du rôle dans le cœur (C14 : « AdminOnly dans le cœur ») n'a plus aucun test. Mutation n° 28 : je remplace la condition par `if account is None:`. Les 1 231 tests restent verts (les 4 seuls échecs sont ceux du témoin, liés à Git). Depuis le ticket 13, `web.api.caller` refuse un `member` avant le cœur, et ce contrôle est testé (13 rouges). Le contrôle tient donc sur la seule entrée exposée. Correctif : un test du cœur, `Board.accounts.list_accounts/update_account/invite/update_settings` appelé avec l'`id` d'un `member` → `AdminOnly`.
- [minor] [missing-mitigation] /Users/yanismohamed/dev/kanban-agent/app/kanban/accounts.py:147-148 (`session_account`) : le refus d'une session d'un compte désactivé n'a aucun test. Mutation n° 4 : je retire ces deux lignes, et tous les tests restent verts. La désactivation supprime déjà les sessions dans la même transaction (testé, 2 rouges), et `sign_in` refuse un compte désactivé. Il n'y a donc pas de chemin réel aujourd'hui. Correctif : un test qui insère une session, passe le compte en `disabled` par le magasin sans supprimer la session, puis vérifie le 401.
- [minor] [hardening] /Users/yanismohamed/dev/kanban-agent/app/kanban/mcp_server.py:66-72 : `build_server` garde `owner: int | None = None` (déjà prévu, reviews 13-1 et 13-security-1). Aucun appel de production n'utilise ce défaut.
- [minor] [hardening] /Users/yanismohamed/dev/kanban-agent/app/orchestrator/reconciler.py:214-218 : une exécution orpheline après un redémarrage prend l'administrateur comme propriétaire. Le commentaire est alors perdu sur la carte d'un proche, sans fuite (déjà prévu, reviews 13-1 et 13-security-1).
- [minor] [hardening] Les mineurs déjà listés dans /Users/yanismohamed/dev/kanban-agent/docs/features/comptes/durcissement-reporte.md restent ouverts : `session_id` exposé au propriétaire, identifiant de plus de 19 chiffres → 500, `remove` sans `dir_fd`, et les autres. Je n'ai trouvé aucun nouveau chemin qui en fait un bloquant.

## Open questions
1. Faut-il ajouter les deux tests de défense en profondeur (rôle dans le cœur, session d'un compte désactivé) avant l'acceptation ? Recommandation : non. Ajoutez-les à `durcissement-reporte.md`. Les deux contrôles sont doublés par un contrôle testé, sur chaque entrée réelle. Si vous lisez la règle « mitigation sans test » de façon stricte pour C14, le premier point deviendrait bloquant. Je le juge mineur, parce que C14 tient sur la seule entrée exposée (`/api/admin/*`) et que le MCP n'a aucun outil d'administration.
2. Faut-il inviter un proche avant le pare-feu de sortie ? Recommandation : non, comme décidé. Le risque SSRF et exfiltration par `WebFetch` reste ouvert jusqu'à ce ticket tooling.
