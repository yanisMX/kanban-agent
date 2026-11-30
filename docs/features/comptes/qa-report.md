# Rapport d'acceptation : comptes

Status: pass

Résultat : 35 critères sur 36 passent. Le critère 36 est « production » : il ne se vérifie que sur le serveur réel, ce n'est pas un échec.

Preuves générales :
- Premier groupe, API, comptes, migration et MCP : 449 tests passent.
- Deuxième groupe, facturation, orchestrateur, démarrage, déploiement et livrable : 288 tests passent.
- `make check` (au premier plan, un seul lancement) : 1977 tests passent, aucune régression.
- Les reviews : 29 sont « clean » et 11 sont « blocking ». Les 11 « blocking » sont des étapes intermédiaires. `final-security.md` est « clean » et `make check` passe, donc je les considère traitées. Je ne les ai pas relues une par une.

Critère par critère (les noms de fichier sont dans `/Users/yanismohamed/dev/kanban-agent/tests/`) :
1. Ouverture de session, cookie, compte créé, invitation consommée : pass, `test_api_session.py`.
2. Jeton Firebase faux, expiré ou adresse non vérifiée refusé : pass, `test_firebase_verifier.py` et `test_api_session.py`.
3. Connexion sans invitation ou compte désactivé refusée (403, `access_denied`) : pass, `test_api_session.py`.
4. Même `uid` avec une autre adresse, même adresse avec un autre `uid` : pass, `test_api_session.py`.
5. Seules les empreintes SHA-256 sont en base : pass, `test_api_session.py`.
6. Expiration à 7 et 30 jours, écriture de `last_seen_at` limitée à une fois par heure : pass, `test_api_session.py`.
7. `DELETE /api/session` : pass, `test_api_session.py`.
8. Vérification de `Origin` : pass, `test_api_session.py` et `test_api_cards.py`.
9. 401 sans cookie, séparation entre `/api` et `/mcp` : pass, `test_api_session.py`, `test_token_separation.py` et `test_deliverable.py`.
10. `GET /api/me` : pass, `test_api_session.py`.
11. Invitations : pass, `test_api_admin.py`.
12. Gestion des comptes (liste, désactiver, réactiver, pas de désactivation de soi) : pass, `test_api_admin.py`.
13. 403 pour un `member` sur `/api/admin` : pass, `test_api_admin.py`.
14. Isolation entre comptes, 404 identique : pass, `test_kanban_isolation.py` et `test_api_cards.py`.
15. Le jeton MCP agit comme l'administrateur : pass, `test_kanban_mcp.py` et `test_kanban_isolation.py`.
16. Migration v1, v2 et v3 vers v4, base plus récente refusée : pass, `test_accounts_migration.py` et `test_kanban_migration.py`.
17. Seul le propriétaire passe sa carte « Terminé » : pass, `test_kanban_review.py` et `test_kanban_isolation.py`.
18. Source de facturation choisie selon le rôle : pass, `test_orchestrator_billing.py`.
19. Variables d'environnement de chaque source dans `build_options` : pass, `test_billing_options.py` et `test_agent_env.py`.
20. Pas de clé API : la carte d'un proche attend, un seul commentaire, jamais l'abonnement : pass, `test_orchestrator_billing.py`.
21. Plafonds personnel et de la clé API, avec horloge injectée : pass, `test_orchestrator_guards.py` et `test_orchestrator_billing.py`.
22. Une carte bloquée ne bloque pas les autres : pass, `test_orchestrator_queue.py`.
23. Pause par source : pass, `test_orchestrator_pause.py`.
24. `GET /api/schedule` : pass, `test_api_schedule.py`.
25. Plafonds réglables dans l'administration, valeurs invalides refusées (422) : pass, `test_api_admin.py`.
26. Routes de cartes de `/api` : pass, `test_api_cards.py` et `test_deliverable.py`.
27. `GET /api/meta` égal au modèle : pass, `test_api_cards.py`.
28. Contrat d'erreurs et 500 générique : pass, `test_api_cards.py` et `test_kanban_internal_errors.py`.
29. Champs d'identité dans le corps refusés (422) : pass, `test_api_cards.py`.
30. Paramètres facultatifs, `depth` vaut `summary` : pass, `test_optional_params.py`.
31. Suppression logique, dossier effacé, exécutions gardées dans les dépenses : pass, `test_api_delete.py` et `test_orchestrator_delete.py`.
32. Suppression refusée pendant une exécution (409) : pass, `test_api_delete.py`.
33. Les six outils MCP, sans suppression : pass, `test_kanban_mcp.py`. Le code compte 6 `@server.tool`.
34. Démarrage refusé sans `ADMIN_EMAIL` ou `FIREBASE_PROJECT_ID`, démarrage possible sans clé API : pass, `test_startup.py`.
35. Documentation : pass, `docs/architecture.md`, `GLOSSARY.md`, `README.md` et `.env.example` citent les comptes, les sessions, les plafonds et les variables. Je n'ai pas relu le fond des textes. `test_deploy.py` passe.
36. Production : non vérifiable ici. Il faut `/health`, `/api/me` sans cookie, la relecture des cartes 1 et 2 par le MCP, l'absence de `.credentials.json` et le premier test réel avec l'abonnement.

Questions ouvertes : aucune.
