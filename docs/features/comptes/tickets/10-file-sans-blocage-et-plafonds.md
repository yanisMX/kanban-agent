# 10: File sans blocage et plafonds

Status: in-progress
Blocked by: 09
Spec stories: 39, 40, 41, 43, 44, 47
Security boundary: yes

## What to build
L'orchestrateur prend la première candidate qui peut partir. Une carte attend « En cours », sans Échec et avec un seul commentaire, si : son plafond personnel serait dépassé, la clé API manque pour un `member`, le plafond de la clé API serait dépassé, ou le plafond absolu `DAILY_BUDGET_USD` (8 $ par défaut) serait dépassé. Elle repart dès que la cause disparaît. Les plafonds sont relus à chaque passage. Une carte bloquée ne bloque pas les suivantes.

## Acceptance criteria
- [ ] Sans clé API, la carte d'un proche ne démarre pas, reste « En cours » sans Échec, avec un seul commentaire ; l'abonnement n'est jamais utilisé (critère 20)
- [ ] Avec l'horloge injectée : plafond personnel dépassé, un seul commentaire, reprise après minuit UTC ; même chose pour le plafond de la clé API, tous proches confondus (critère 21)
- [ ] Une carte bloquée d'`id` plus petit n'empêche pas une carte éligible d'un autre compte de démarrer au même passage (critère 22)
- [ ] Un plafond changé par `/api/admin` s'applique au passage suivant, sans redémarrage (critère 25)
- [ ] Le défaut de `DAILY_BUDGET_USD` vaut 8
- [ ] Les tests de plafonds lisent `Candidate.owner_spent_usd` et `Schedule.api_key_spent_usd` : forcer l'une ou l'autre à 0 dans `sqlite_store.py` rend un test rouge (reviews 09-1, 09-2)
- [ ] Tous les tests existants passent

## Seams under test
`Orchestrator.reconcile_once()` avec `tests/orchestrator_fakes.py` et l'horloge injectée ; `create_app` pour le critère 25.

## Notes
Plafond absolu atteint : l'orchestrateur essaie les cartes suivantes, un commentaire par carte bloquée (architecture, question 10). Tests existants à re-viser : ligne 10 du tableau.
