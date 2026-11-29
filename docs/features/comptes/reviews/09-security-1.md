# Security review 09, cycle 1

Status: blocking

J'ai relu le diff complet `1cf31d7~1..HEAD`. J'ai suivi chaque entrée du ticket : rôle et statut du propriétaire lus en base, puis `billing_source`, `AgentRequest.billing_source`, `_billing_env` et l'environnement du CLI. J'ai aussi suivi `load_credentials` depuis `.env` jusqu'à `SdkRunner`. Les tests ciblés passent : `test_billing_options.py`, `test_orchestrator_billing.py`, `test_sdk_runner.py`, `test_sdk_cli_settings.py`, `test_path_guard.py`, `test_server.py`, soit 187 tests, exit 0, au premier plan.

La protection C17 est en place et elle est testée :
- une seule règle donne la source ;
- l'autre secret est vidé, et `ANTHROPIC_AUTH_TOKEN` aussi ;
- `MissingCredential` est levée avant tout appel au SDK, et elle ne fait jamais basculer vers l'autre source ;
- une valeur inconnue donne `api_key`, jamais `subscription`.

La protection C30 (compte désactivé) est aussi en place et testée. Le rôle et le statut sont relus en base à chaque passage. Aucun `await` ne sépare `schedule` et `start_run` : il n'y a donc pas de course dans le processus.

Un seul point bloque. Le threat model attend un test `repr` (C26, seam 3) et ce test n'existe pas.

## Sécurité
- [blocking] [missing-mitigation] [tests] `app/orchestrator/profiles.py:88-92` : C26 de `docs/features/comptes/architecture.md` exige un test du `repr` de `BillingCredentials` (seam 3, ticket 09), et aucun test ne le vérifie. `grep -rn repr tests/` ne trouve aucun test sur `BillingCredentials`. Les actifs exposés sont `CLAUDE_CODE_OAUTH_TOKEN` et `ANTHROPIC_API_KEY`, par un journal ou une trace. Le contrôle existe : `repr(BillingCredentials(...))` donne `BillingCredentials()`, je l'ai vérifié. Mais si on retire `field(repr=False)`, toute la suite reste verte (F-016). Correctif : ajouter dans `tests/test_billing_options.py` un test qui vérifie que ni le jeton ni la clé ne figurent dans `repr()` ni dans `str()` d'un `BillingCredentials` rempli.
- [minor] [hardening] `app/orchestrator/sdk_runner.py:53-61` : `_billing_env` vide `ANTHROPIC_AUTH_TOKEN`, mais pas les autres variables qui changent le fournisseur ou le point d'accès du CLI (`ANTHROPIC_BASE_URL`, `CLAUDE_CODE_USE_BEDROCK`, `CLAUDE_CODE_USE_VERTEX`). Je ne vois pas de chemin d'attaque réaliste : le déploiement n'accepte que les noms de `.env.example`. Les vider ensemble fermerait tout repli de facturation par l'environnement du processus.
- [minor] [hardening] `app/orchestrator/sdk_runner.py:160` : `logger.warning("Plantage du SDK : %s", str(error)[:300])` journalise le message d'une exception du SDK. Ce point existait déjà, mais ce processus porte maintenant les deux secrets Anthropic. Je n'ai trouvé aucun message du SDK qui contienne l'environnement. C'est donc à surveiller, pas à corriger dans ce ticket.
- [minor] [billing] Jusqu'au ticket 10, une carte d'un proche finit en Échec `error` quand aucune clé API n'est configurée (`MissingCredential`), au lieu d'attendre. L'abonnement n'est jamais utilisé, donc la story 38 est respectée. Ce point recoupe la review 09-1.

## Open questions
1. Ce test `repr` manquant doit-il bloquer le ticket 09, ou passer au ticket 13 ? Recommandation : le garder bloquant pour le ticket 09. Le threat model place ce test dans le seam 3 du ticket 09, et le correctif tient en un petit test (phase `tests-fix`).
