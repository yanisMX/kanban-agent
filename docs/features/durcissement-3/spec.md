# Spec : durcissement 3 (avant l'étape 3)

Status: approved

## Problème
L'étape 2 a mis le tableau en ligne en MCP HTTP. Les revues de `kanban-etape-2-http` ont laissé des renforcements mineurs, qui deviennent importants à l'étape 3 : des agents tourneront alors automatiquement dans le même conteneur que le serveur, avec des jetons d'acteur. Il faut qu'un agent `/run` ne trouve pas les jetons dans son environnement, que le serveur refuse une configuration qui confond les jetons, qu'aucune erreur imprévue ne laisse fuiter l'intérieur du serveur, et qu'aucune requête ne garde une connexion ouverte pour rien.

## Solution
Le serveur refuse de démarrer si un jeton d'acteur est identique au jeton de l'API. L'agent `/run` reçoit les variables de jetons vidées. `/mcp` répond 405 à toute méthode autre que `POST` (liste blanche), après le gardien. Une erreur non métier dans un outil MCP renvoie un message générique au client, et son détail part dans les logs. Le gardien refuse lui-même un jeton vide. Des tests figent deux protections déjà en place : le 403 sur un `Origin` non autorisé et l'utilisateur non-root de l'image.

## User stories
1. En tant que propriétaire du serveur, je veux que le serveur refuse de démarrer quand un `KANBAN_TOKEN_*` est identique à `AGENT_TOKEN`, pour qu'un jeton de l'API ne donne jamais accès au tableau (et inversement).
2. En tant que propriétaire du serveur, je veux que l'agent lancé par `/run` ne voie aucun jeton (`KANBAN_TOKEN_*`, `AGENT_TOKEN`) dans son environnement, pour qu'une sortie d'outil ou une injection de prompt ne les recopie pas.
3. En tant que propriétaire du serveur, je veux que toute méthode autre que `POST` sur `/mcp` (dont `GET` et `DELETE`) réponde tout de suite 405, pour qu'aucune requête ne garde une connexion ouverte indéfiniment.
4. En tant que propriétaire du serveur, je veux qu'une requête sans jeton valide reçoive toujours 401, quelle que soit sa méthode, pour garder une seule règle : rien n'est révélé avant l'authentification.
5. En tant que propriétaire du serveur, je veux qu'une erreur imprévue dans un outil MCP renvoie au client un message générique, pour que ni chemins, ni SQL, ni valeurs internes ne fuient.
6. En tant que propriétaire du serveur, je veux que le détail d'une erreur imprévue (type et pile d'appels) soit écrit dans les logs, pour pouvoir diagnostiquer avec `docker compose logs`.
7. En tant que mainteneur, je veux que le gardien refuse à sa construction un jeton vide, même sans passer par `load_tokens`, pour qu'une erreur de câblage n'ouvre pas le tableau.
8. En tant que mainteneur, je veux un test qui prouve qu'une requête avec un `Origin` non autorisé reçoit 403, pour que la protection contre le DNS rebinding ne disparaisse pas en silence.
9. En tant que mainteneur, je veux un test qui prouve que l'image tourne sous l'utilisateur non-root `app`, pour qu'une modification du `Dockerfile` ne repasse pas en root sans qu'on le voie.

## Critères d'acceptation
1. Avec un `KANBAN_TOKEN_*` dont la valeur est égale à `AGENT_TOKEN`, la création de l'application racine échoue avec `TokenConfigError`. Le message nomme la variable en cause et `AGENT_TOKEN`, sans jamais contenir de valeur de jeton. Sans `AGENT_TOKEN` dans l'environnement (mode stdio), ce contrôle ne s'applique pas. (US 1)
2. Les options données à l'agent `/run` fixent `KANBAN_TOKEN_USER`, `KANBAN_TOKEN_TRIAGE`, `KANBAN_TOKEN_WORKER`, `KANBAN_TOKEN_REVIEWER` et `AGENT_TOKEN` à la chaîne vide, quel que soit le contenu de l'environnement du serveur. Les autres variables, dont la clé d'API Anthropic, restent transmises. (US 2)
3. Avec un jeton valide, toute méthode autre que `POST` sur `/mcp` (au moins `GET`, `DELETE`, `PUT`, `PATCH`) répond 405 avec l'en-tête `Allow: POST`, sans attendre. `POST /mcp` fonctionne comme avant. (US 3)
4. Sans jeton valide, `GET`, `DELETE` et `POST /mcp` répondent 401. (US 4)
5. Quand un outil MCP lève une exception autre qu'une erreur métier, le client reçoit une erreur d'outil dont le message est exactement `Error executing tool <nom>: Erreur interne du serveur.` (le préfixe est ajouté par le SDK MCP, il ne révèle rien). Le message ne contient ni le texte ni le type de l'exception d'origine. Cela vaut pour l'adaptateur stdio et pour l'adaptateur HTTP. (US 5)
6. Dans le même cas, le type de l'exception et sa pile d'appels sont écrits dans les logs du serveur, au niveau erreur. (US 6)
7. Les erreurs métier gardent leur message actuel : tous les tests existants des refus métier passent sans changement. (US 5)
8. Construire le gardien avec un jeton vide pour au moins un acteur lève une erreur, sans jamais afficher de valeur de jeton. (US 7)
9. Un `POST /mcp` avec un jeton valide et un `Origin` qui n'est pas dans la liste autorisée répond 403. (US 8)
10. Un test échoue si la dernière directive `USER` du `Dockerfile` n'est pas `app`, ou si elle manque. (US 9)
11. Le comportement existant est inchangé par ailleurs : tous les tests existants passent.

## Décisions d'implémentation
- **Jetons de l'API et du tableau** : le contrôle « jeton d'acteur ≠ `AGENT_TOKEN` » rejoint la validation existante des jetons (même exception `TokenConfigError`, même règle : les messages nomment les variables, jamais les valeurs). Il ne s'applique que si `AGENT_TOKEN` est présent et non vide dans l'environnement lu.
- **Environnement de l'agent** : le SDK copie tout `os.environ` dans le processus de l'agent, puis applique `options.env`. On ne peut donc qu'écraser une variable, pas la retirer. On écrase les cinq variables de jetons avec la chaîne vide dans `agent_options`. `os.environ` n'est pas modifié.
- **Méthodes de `/mcp`** : le refus en 405 se place derrière le gardien et devant l'application MCP. L'ordre devient : gardien (401), puis méthode (405), puis contrôle `Host`/`Origin` du SDK (421/403), puis MCP.
- **Erreurs imprévues** : chaque outil traduit déjà `KanbanError` en `ToolError(message)`. Toute autre exception devient `ToolError("Erreur interne du serveur.")` et part dans les logs avec sa pile d'appels (`logger.exception`). La traduction est commune aux deux adaptateurs, puisque les outils sont définis une seule fois. L'exception d'origine n'est pas chaînée dans le message renvoyé.
- **Gardien** : le constructeur de `BearerGuard` refuse une table de jetons qui contient une valeur vide. C'est une défense en profondeur : `load_tokens` refuse déjà ce cas au démarrage.

## Décisions de test
- Un bon test observe le comportement depuis l'extérieur : codes HTTP, en-têtes, messages reçus par le client MCP, options données à l'agent, logs capturés. Il ne regarde pas les détails internes.
- Coutures retenues, toutes existantes :
  - l'application racine `create_app(env)` avec le client de test Starlette, pour les critères 1, 3, 4 et 9 ;
  - le serveur MCP construit par `build_server` / `create_server`, avec un tableau qui lève une exception imprévue, pour les critères 5, 6 et 7 ;
  - `agent_options()` de l'API, pour le critère 2 ;
  - `BearerGuard` et `load_tokens`, pour le critère 8 ;
  - une lecture statique du `Dockerfile`, pour le critère 10 (aucun Docker requis en CI).
- Précédents : `tests/test_server.py` (racine, 401, configuration refusée), `tests/test_kanban_guard.py` (jetons), `tests/test_kanban_http.py` (MCP HTTP), `tests/test_deploy.py` (lecture des fichiers de déploiement).
- Règles F-014 et F-015 de l'usine : un refus se teste aussi par l'entrée exposée, et aucun `pytest.raises` dans un test rouge.

## Hors périmètre
- **L'isolation réelle de l'agent `/run`.** L'agent tourne dans le même conteneur et sous le même utilisateur que le serveur. Il peut encore lire `/proc/1/environ` (l'environnement d'origine du serveur, qu'on ne peut pas effacer après le démarrage) et `/data/kanban.db`. Ce critère réduit l'exposition, il n'isole pas. L'isolation (autre utilisateur, autre processus ou autre conteneur) sera décidée dans l'architecture de l'étape 3.
- Un identifiant d'erreur renvoyé au client : inutile pour un serveur à un seul utilisateur.
- Le durcissement de la CI (`permissions:`, actions épinglées par SHA, Node 20 déprécié) : il est traité dans une autre branche.
- Le `CHECK` de la base sur le budget et la migration du schéma.

## Notes
- Vérifié en local le 2026-11-19 : aujourd'hui, un `GET /mcp` avec un jeton valide ouvre un flux SSE qui ne se ferme jamais (mode sans état).
- Après fusion, il faudra déployer et vérifier en production le 405 sur `GET /mcp` et le démarrage avec le `.env` réel du serveur (les jetons y sont déjà distincts de `AGENT_TOKEN` s'ils ont été générés séparément).
