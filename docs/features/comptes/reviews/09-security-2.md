# Security review 09, cycle 2

Status: clean

J'ai relu le diff `f4c6a5e..HEAD`. Il ne change aucun fichier de code. Il ajoute `test_the_repr_of_credentials_hides_both_secrets` dans `tests/test_billing_options.py`, plus la section « Ticket 09 » dans `docs/features/comptes/architecture.md`. Le bloquant C26 de la review 09-security-1 est corrigé. Le test lit la vraie classe `BillingCredentials` (F-018) et vérifie `repr()` et `str()` pour les deux secrets. J'ai rejoué une mutation F-016 dans une copie hors du dépôt : avec `field()` sans `repr=False` sur `subscription_token`, j'obtiens 1 test rouge. La raison du `factory_green_ok` est valide. J'ai lancé les tests ciblés au premier plan (`test_billing_options.py`, `test_orchestrator_billing.py`, `test_sdk_runner.py`) : 49 passent. Aucune tâche ne tourne encore. Les protections C17, C26 et C30 sont en place et testées.

## Sécurité
- [minor] [hardening] `app/orchestrator/sdk_runner.py:53-61` : ce point vient de la review 09-security-1 et reste ouvert. `_billing_env` ne vide pas `ANTHROPIC_BASE_URL`, `CLAUDE_CODE_USE_BEDROCK` ni `CLAUDE_CODE_USE_VERTEX`. Je ne vois aucun chemin d'attaque réaliste dans ce déploiement.
- [minor] [hardening] `app/orchestrator/sdk_runner.py:160` : ce point reste ouvert. Le message d'erreur du SDK est journalisé (300 caractères au plus). Aucun message connu ne contient l'environnement.
- [minor] [billing] Jusqu'au ticket 10, une carte d'un proche finit en Échec `error` quand aucune clé API n'existe. Elle n'attend pas. L'abonnement n'est jamais utilisé, donc la story 38 est respectée.

## Open questions
None
