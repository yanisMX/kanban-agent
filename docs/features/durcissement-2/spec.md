# Spec : durcissement 2 (avant l'étape 3)

Status: approved

## Problème
Les revues du durcissement de l'étape 1 (`docs/features/durcissement-etape-1/reviews/`, notamment `02-5.md`, `03-2.md` et `final-security.md`) ont laissé des renforcements mineurs. Aucun n'est atteignable par MCP aujourd'hui. Mais à l'étape 3, des orchestrateurs ouvriront et clôtureront eux-mêmes les exécutions : `start_run` et `finish_run` deviendront des entrées réelles. On les corrige avant.

## User stories
1. En tant qu'orchestrateur (étape 3), je veux qu'un coût ou une durée démesurés soient refusés proprement, pour qu'une valeur aberrante ne fasse pas planter l'écriture en base.
2. En tant que propriétaire du serveur, je veux que toute valeur reçue recopiée dans un message d'erreur soit tronquée, y compris dans `start_run` et `finish_run`.
3. En tant que propriétaire du serveur, je veux qu'une modification avec des milliers de champs inconnus produise un message court.
4. En tant qu'utilisateur, je veux que le serveur démarre même si une date de la base est illisible, et que toutes les dates soient lues de la même façon.
5. En tant que mainteneur, je veux qu'un test prouve que l'outil MCP `create_card` accepte toujours un budget entier ou décimal.

## Critères d'acceptation
1. `finish_run` refuse avec `InvalidInput`, avant toute écriture, un `cost_usd` supérieur à 1 000 et un `duration_ms` supérieur à 7 jours (604 800 000 ms). Les valeurs `10**400` et `2**63` sont refusées de la même façon, sans `OverflowError`. Les bornes elles-mêmes restent acceptées.
2. Dans `start_run` (`kind`) et `finish_run` (`status`, `cost_usd`, `duration_ms`), la valeur recopiée dans le message est tronquée à 50 caractères suivis de « … », comme ailleurs.
3. `update_card` liste au plus 10 noms de champs inconnus, puis « … N autres omis ».
4. Au démarrage, une exécution `running` dont `started_at` n'est pas une date ISO est traitée comme interrompue (passage en `failed`, badge `interrupted`), sans erreur.
5. Les dates des cartes et des commentaires (`created_at`, `updated_at`) sont lues comme celles des exécutions : une date sans fuseau est lue comme UTC.
6. Un test passant par `create_server` montre que l'outil `create_card` accepte `max_budget_usd` à `2` et à `0.5`.
7. Le comportement existant est inchangé par ailleurs : tous les tests existants passent.

## Hors périmètre
- Le `CHECK` de la base sur le budget : reporté à l'étape 2, avec la migration du schéma.
- Le format des refus Pydantic du SDK MCP (budget mal typé) : il tronque déjà la valeur, seul le format diffère.
- Une date illisible dans une carte ou un commentaire : la base n'est écrite que par le serveur ; seul le nettoyage du démarrage doit tenir bon.
