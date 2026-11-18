# Spec : durcissement de l'étape 1

Status: approved

## Problème
Les revues de l'étape 1 (`docs/features/kanban-etape-1-mcp/reviews/`) et l'acceptation ont laissé des renforcements mineurs. Ils ne coûtent rien aujourd'hui, mais l'étape 2 (HTTP) et l'étape 3 (orchestrateurs qui écrivent les exécutions) ajoutent des appelants moins sûrs que le serveur MCP local. On les corrige avant.

## User stories
1. En tant que propriétaire du serveur, je veux que les messages d'erreur ne renvoient jamais une valeur reçue sans la tronquer, pour qu'un client ne puisse pas se faire renvoyer un texte arbitrairement long.
2. En tant que propriétaire du serveur, je veux qu'un budget soit un vrai nombre, pour qu'un booléen ou une chaîne ne devienne pas un budget par conversion implicite.
3. En tant qu'orchestrateur (étape 3), je veux que la clôture d'une exécution refuse un coût, une durée ou un identifiant de session mal typés ou démesurés, pour que la télémétrie enregistrée reste fiable.
4. En tant qu'utilisateur, je veux que le serveur démarre même si une exécution en cours porte une date sans fuseau horaire, pour que le nettoyage ne le fasse pas planter.

## Critères d'acceptation
1. Toute valeur reçue recopiée dans un message `InvalidInput` (nom de champ inconnu, valeur de filtre, chemin d'erreur de validation) est tronquée à 50 caractères, suivie de « … » si elle a été coupée.
2. Un message `InvalidInput` liste au plus 10 erreurs, puis indique combien d'autres ont été omises.
3. `max_budget_usd` refuse `True`, `False` et `"2"` avec `InvalidInput`, à la création comme à la modification ; un entier (`2`) reste accepté.
4. `finish_run` refuse avec `InvalidInput` : un coût booléen, une durée non entière ou booléenne, un `session_id` de plus de 200 caractères. Rien n'est écrit.
5. Au démarrage, une exécution `running` dont `started_at` n'a pas de fuseau est traitée comme UTC : elle passe en `failed` et sa carte reçoit le badge `interrupted`, sans erreur.
6. Le comportement de l'étape 1 est inchangé par ailleurs : tous les tests existants passent.

## Hors périmètre
- Le `CHECK` de la base sur le budget (borne haute) : il demande une migration du schéma, reporté à l'étape 2.
- Les droits du fichier de base (umask) : risque accepté du modèle de menaces.
- Un id de carte au-delà de 2^63 : reporté avec l'entrée HTTP de l'étape 2.
