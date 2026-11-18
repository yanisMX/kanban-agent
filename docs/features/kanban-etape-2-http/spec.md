# Spec : Kanban agentique — étape 2 : MCP en HTTP et authentification

Status: approved

> Le tableau de l'étape 1 ne vit que sur le Mac, en stdio, avec une identité fixée par l'environnement. Cette étape le met en ligne sur le serveur Hetzner : même cœur, mêmes six outils, mais joignables en HTTPS sous `/mcp`. L'identité de chaque requête vient désormais de son jeton. Source des choix : `decisions.md` (Q1 à Q10).

## Problem Statement

Aujourd'hui, le tableau n'existe que dans un processus lancé par Claude Code sur le Mac. Il en découle trois limites :

- **Personne d'autre ne peut le joindre.** Les agents de l'étape 3 tourneront sur le serveur, pas sur le Mac. Il leur faut un tableau partagé, à une adresse réseau.
- **L'identité est déclarée, pas prouvée.** En stdio, c'est `KANBAN_ACTOR` qui dit qui agit. Sur un réseau, une identité déclarée n'est qu'une identité usurpable : il faut que le serveur la *déduise* d'un secret.
- **Les données ne survivent pas à un déploiement.** Dans le conteneur, la base irait dans un dossier qu'aucun volume ne couvre : un `docker compose up -d --build` l'effacerait sans erreur.

## Solution

Un seul processus, sur le serveur, sert à la fois l'API existante et le tableau en MCP HTTP sous `/mcp`, derrière Caddy (HTTPS).

- Chaque client envoie `Authorization: Bearer <jeton>`. Il y a quatre jetons, un par acteur (`user`, `triage`, `worker`, `reviewer`), rangés dans `.env`.
- Un gardien unique, placé devant `/mcp`, refuse en 401 toute requête sans jeton valide, d'où qu'elle vienne, localhost compris. Pour une requête acceptée, il transmet l'acteur aux outils.
- Le serveur refuse de démarrer si la configuration des jetons est dangereuse : jeton manquant, trop court ou en double.
- La base SQLite vit dans un volume Docker dédié, qui survit aux reconstructions.
- Le mode stdio de l'étape 1 reste disponible en local, sans changement visible.
- Claude Code, sur le Mac, se branche sur le tableau de production avec le jeton `user`.

## User Stories

### Accès et identité

1. En tant qu'utilisateur, je veux joindre mon tableau à l'adresse `https://2-29-182-174.sslip.io/mcp`, afin de l'utiliser depuis n'importe quel client MCP, pas seulement depuis un processus local.
2. En tant qu'utilisateur, je veux qu'une requête sans jeton reçoive un refus 401, afin qu'un inconnu ne puisse ni lire ni modifier mon tableau.
3. En tant qu'utilisateur, je veux qu'une requête avec un jeton inconnu reçoive le même refus 401, afin qu'un jeton deviné ou périmé ne serve à rien.
4. En tant qu'utilisateur, je veux qu'une requête refusée n'atteigne jamais le code du protocole MCP, afin de réduire au minimum la surface exposée aux anonymes.
5. En tant qu'utilisateur, je veux que l'acteur d'une requête soit déduit de son jeton et de rien d'autre, afin qu'aucun client ne puisse se faire passer pour un autre en déclarant une identité.
6. En tant qu'utilisateur, je veux qu'un commentaire ajouté avec le jeton `worker` soit signé `worker`, afin que le fil d'une carte dise vraiment qui a écrit quoi.
7. En tant qu'utilisateur, je veux que deux requêtes successives avec deux jetons différents soient attribuées à deux acteurs différents, afin que le serveur ne fige jamais une seule identité pour tout le monde.
8. En tant qu'utilisateur, je veux que les règles du tableau (machine à états, verrou d'exécution, validation) soient exactement les mêmes en HTTP qu'en stdio, afin de n'avoir qu'un seul comportement à connaître.
9. En tant qu'utilisateur, je veux que chaque requête HTTP soit authentifiée seule, sans session conservée côté serveur, afin qu'une identité ne puisse pas déborder d'une requête sur une autre.
10. En tant que futur agent de l'étape 3, je veux joindre le tableau à `http://127.0.0.1:8000/mcp` avec mon propre jeton, afin de passer par le même gardien que n'importe quel client extérieur.
11. En tant qu'utilisateur, je veux qu'une requête venue de `127.0.0.1` sans jeton valide soit refusée comme les autres, afin qu'un processus du conteneur ou une requête piégée (SSRF) n'obtienne aucun privilège.

### Protection contre le DNS rebinding

12. En tant qu'utilisateur, je veux que le serveur accepte l'en-tête `Host` public `2-29-182-174.sslip.io`, afin que les requêtes transmises par Caddy fonctionnent.
13. En tant que futur agent de l'étape 3, je veux que le serveur accepte l'en-tête `Host` `127.0.0.1:8000`, afin de joindre le tableau en local.
14. En tant qu'utilisateur, je veux que tout autre `Host` soit refusé, afin qu'un site malveillant ne puisse pas viser mon serveur par DNS rebinding.

### Configuration et démarrage

15. En tant qu'utilisateur, je veux configurer les quatre jetons dans `.env`, une variable par acteur, afin de garder tous les secrets au même endroit, hors de Git.
16. En tant qu'utilisateur, je veux que le serveur refuse de démarrer si l'un des quatre jetons manque, afin de ne jamais tourner avec un acteur sans protection.
17. En tant qu'utilisateur, je veux que le serveur refuse de démarrer si un jeton fait moins de 32 caractères, afin qu'aucun jeton ne soit trop facile à deviner.
18. En tant qu'utilisateur, je veux que le serveur refuse de démarrer si deux acteurs ont le même jeton, afin que chaque jeton désigne un seul acteur.
19. En tant qu'utilisateur, je veux que le message de refus de démarrage nomme la variable en cause sans jamais afficher la valeur d'un jeton, afin de corriger vite sans fuite de secret dans les journaux.
20. En tant qu'utilisateur, je veux changer un jeton en modifiant `.env` puis en redémarrant, afin de révoquer un jeton qui aurait fuité.
21. En tant qu'utilisateur, je veux qu'au démarrage en HTTP les exécutions interrompues soient nettoyées au nom de `user`, afin que le tableau reparte d'un état cohérent après un redémarrage.
22. En tant qu'utilisateur, je veux que l'API existante (`/`, `/health`, `/run`, `/run/stream`, `/jobs/…`) continue de fonctionner à l'identique, afin que l'ajout du tableau ne casse rien.

### Mode stdio

23. En tant qu'utilisateur, je veux garder le serveur stdio de l'étape 1 (`python -m app.kanban`, `KANBAN_ACTOR`), afin de travailler en local avec Claude Code sans réseau ni jeton.
24. En tant que développeur, je veux que les six outils soient écrits une seule fois pour les deux modes, afin de ne pas maintenir deux copies qui finiraient par diverger.

### Persistance et déploiement

25. En tant qu'utilisateur, je veux que mes cartes survivent à un `docker compose up -d --build`, afin de ne rien perdre à chaque déploiement.
26. En tant qu'utilisateur, je veux que la base vive dans un volume à part, hors du dossier où travaillent les agents, afin qu'un agent détourné ne puisse pas toucher la base en contournant le tableau.
27. En tant qu'utilisateur, je veux une commande de sauvegarde documentée qui donne une copie cohérente de la base, afin de pouvoir la restaurer en cas de problème.
28. En tant qu'utilisateur, je veux qu'un seul conteneur porte l'API et le tableau, afin de n'avoir qu'un service à déployer et un seul processus qui écrit dans SQLite.

### Branchement de Claude Code

29. En tant qu'utilisateur, je veux une commande documentée pour brancher Claude Code, sur le Mac, sur le tableau de production avec le jeton `user`, afin de piloter mon tableau au quotidien.
30. En tant qu'utilisateur, je veux une variante documentée sans secret dans un fichier (un `.mcp.json` qui lit le jeton dans une variable d'environnement), afin de pouvoir partager la configuration sans partager le jeton.

### Qualité et présentation

31. En tant que développeur, je veux des tests rapides du gardien seul, sans MCP, afin de vérifier la règle d'authentification en quelques millisecondes.
32. En tant que développeur, je veux un test de bout en bout qui démarre le vrai serveur et s'y connecte avec le client MCP officiel, afin de prouver que les pièces s'assemblent comme en production.
33. En tant que développeur, je veux que `make check` et la CI couvrent ces tests, afin qu'une régression de l'authentification bloque la fusion.
34. En tant que recruteur, je veux un README qui explique le modèle d'authentification, le déploiement et ses choix, afin de comprendre le projet et la réflexion de sécurité derrière.

## Acceptance Criteria

1. Une requête vers `/mcp` sans en-tête `Authorization` reçoit une réponse 401. (stories 2, 4)
2. Une requête vers `/mcp` avec un jeton Bearer qui ne correspond à aucun des quatre jetons configurés reçoit une réponse 401. (stories 3, 4)
3. Une requête vers `/mcp` sans jeton valide reçoit 401 même quand elle vient de `127.0.0.1`. (story 11)
4. Avec le jeton `worker`, le client MCP officiel se connecte en HTTP à un serveur réellement démarré, appelle `add_comment`, et le commentaire renvoyé porte `author == "worker"`. (stories 1, 5, 6, 10, 32)
5. Deux requêtes successives, l'une avec le jeton `user`, l'autre avec le jeton `worker`, produisent deux commentaires signés respectivement `user` et `worker`. (stories 5, 7, 9)
6. Les six outils sont listés en HTTP avec les mêmes noms et les mêmes descriptions qu'en stdio, et un déplacement interdit par la machine à états y est refusé avec le même message. (stories 8, 24)
7. Une requête authentifiée avec l'en-tête `Host: 2-29-182-174.sslip.io` est acceptée ; une autre avec `Host: 127.0.0.1:8000` aussi ; une requête authentifiée avec un autre `Host` est refusée. (stories 12, 13, 14)
8. Le serveur refuse de démarrer si l'une des variables `KANBAN_TOKEN_USER`, `KANBAN_TOKEN_TRIAGE`, `KANBAN_TOKEN_WORKER` ou `KANBAN_TOKEN_REVIEWER` manque ou est vide. Le message nomme la variable. (stories 15, 16, 19)
9. Le serveur refuse de démarrer si un jeton fait moins de 32 caractères. Le message nomme la variable et ne contient la valeur d'aucun jeton. (stories 17, 19)
10. Le serveur refuse de démarrer si deux variables de jeton ont la même valeur. Le message nomme les variables et ne contient la valeur d'aucun jeton. (stories 18, 19)
11. Après le changement d'un jeton dans la configuration et un redémarrage, l'ancien jeton reçoit 401 et le nouveau est accepté. (story 20)
12. Une exécution laissée « en cours » dans la base est marquée interrompue au démarrage du serveur HTTP, et sa carte passe en Échec avec la raison `interrupted`. (story 21)
13. Les routes existantes de l'API (`/`, `/health`, `/run`, `/run/stream`, `/jobs/…`) gardent leur comportement, et les tests existants passent. (story 22)
14. Le serveur stdio démarre toujours avec `KANBAN_ACTOR` et `KANBAN_DB`, et les tests de l'étape 1 passent sans modification de leur comportement attendu. (stories 23, 24)
15. En production, une carte créée avant un `docker compose up -d --build` est toujours lisible après. (stories 25, 28)
16. Dans l'image, la base est configurée dans un volume dédié, distinct du dossier de travail des agents, et appartient à l'utilisateur non-root du conteneur. (stories 26, 28)
17. Le README documente : la commande de sauvegarde cohérente de la base, la commande `claude mcp add` pour brancher Claude Code avec le jeton `user`, la variante `.mcp.json` sans secret, la génération et la rotation des jetons, et le modèle d'authentification (un jeton par acteur, pas d'exception pour localhost, protection du `Host`). (stories 20, 27, 29, 30, 34)
18. Aucun jeton réel n'apparaît dans le dépôt, et gitleaks passe. (stories 15, 30)
19. `make check` passe en local et la CI est verte, avec les tests du gardien, du refus de démarrage et le test de bout en bout. (stories 31, 32, 33)
20. En production, à travers Caddy et en HTTPS, Claude Code branché avec le jeton `user` liste les cartes du tableau. (stories 1, 12, 29)

## Implementation Decisions

**Racine de composition (Q1).** Un nouveau module racine assemble l'API existante et l'application MCP HTTP du tableau (montée sous `/mcp`) dans une seule application ASGI, servie par un seul processus uvicorn. Seule cette racine connaît les deux mondes : les contrats d'import existants (l'API n'importe pas le tableau, et l'inverse) restent vrais. Un seul processus écrit dans SQLite, ce que suppose `recover_interrupted_runs`. Le lifespan de l'application MCP doit être lancé par l'application parente.

**Jetons (Q2).** Quatre variables d'environnement : `KANBAN_TOKEN_USER`, `KANBAN_TOKEN_TRIAGE`, `KANBAN_TOKEN_WORKER`, `KANBAN_TOKEN_REVIEWER`. Elles sont lues et validées une fois au démarrage : présentes, non vides, au moins 32 caractères, toutes distinctes. Toute violation empêche le démarrage, avec un message qui nomme les variables sans jamais afficher de valeur. La comparaison d'un jeton reçu se fait en temps constant (`hmac.compare_digest`) contre chacun des quatre. Pas de stockage en base, pas d'émission ni de révocation en ligne : la rotation passe par `.env` et un redémarrage. OAuth 2.1 est écarté.

**Gardien (Q4, Q6).** Un middleware ASGI écrit à la main, placé devant `/mcp` :
- il lit `Authorization: Bearer …` ;
- si le jeton est absent, mal formé ou inconnu, il répond 401 lui-même, sans appeler la couche MCP ;
- sinon, il dépose l'acteur reconnu dans le `scope` de la requête.
Il ne fait aucune exception selon l'adresse d'origine. Il ne dépend pas de MCP, ce qui permet de le tester seul et de le réutiliser pour l'API REST de l'étape 5. Le `TokenVerifier` du SDK est écarté (pensé pour OAuth 2.1, API instable).

**Acteur jusqu'aux outils (Q4, Q5).** Les six outils ne capturent plus un acteur fixe : ils l'obtiennent d'un fournisseur d'acteur injecté à la construction du serveur.
- En stdio, le fournisseur renvoie toujours l'acteur lu dans `KANBAN_ACTOR`.
- En HTTP, il relit l'acteur déposé par le gardien, via le contexte de requête MCP de l'outil, jamais via une `contextvar` (la tâche de session du SDK peut ne pas en hériter).
Le transport HTTP tourne en mode sans état (`stateless_http=True`). Les descriptions, les annotations et la conversion des erreurs métier en `ToolError` restent celles de l'étape 1. Aucune règle métier n'est ajoutée à l'adaptateur.

**Démarrage HTTP (Q5).** Au démarrage, le tableau est ouvert sur `KANBAN_DB`, puis `recover_interrupted_runs` est appelé avec l'acteur `"user"` : c'est une action du système pour le compte du propriétaire, et aucune requête n'est encore arrivée.

**Hosts autorisés (Q10).** Le serveur MCP HTTP accepte les en-têtes `Host` `2-29-182-174.sslip.io` et `127.0.0.1:8000`, et refuse tous les autres. L'architecte choisit la configuration du SDK qui l'obtient (protection DNS rebinding intégrée ou équivalent).

**Déploiement (Q7).**
- Un volume Docker nommé `kanban-data`, monté sur `/data`, avec `KANBAN_DB=/data/kanban.db` dans la configuration du service.
- L'image crée `/data`, propriété de l'utilisateur non-root `app`.
- La commande de démarrage de l'image lance la nouvelle racine de composition.
- La configuration de Caddy ne change pas : elle transmet déjà tous les chemins.
- Sauvegarde : `sqlite3 /data/kanban.db ".backup <copie>"`, cohérente même en WAL, documentée et non automatisée.

**Branchement de Claude Code (Q8).** Documenté dans le README : `claude mcp add --transport http --scope user kanban https://2-29-182-174.sslip.io/mcp --header "Authorization: Bearer <jeton user>"`. Le jeton est rangé dans la configuration utilisateur de Claude Code, hors de tout dépôt. Variante : un bloc `.mcp.json` à copier, dans le README, avec `"Authorization": "Bearer ${KANBAN_TOKEN_USER}"` (pas de fichier dans le dépôt : décision de l'élève, 2026-11-18).

**Agents de l'étape 3 (Q6).** Principe figé, rien à coder maintenant : ils passeront par `http://127.0.0.1:8000/mcp`, chacun avec son propre jeton.

## Testing Decisions

- **Un bon test vérifie un comportement observable de l'extérieur** : un code HTTP, un auteur de commentaire, un refus de démarrer avec son message. Il ne vérifie jamais comment le gardien est câblé à l'intérieur.
- **Coutures convenues (Q9)** :
  1. **Le gardien seul**, en processus (`httpx.ASGITransport` ou `TestClient` de Starlette), devant une application factice qui renvoie l'acteur reçu. Il couvre : 401 sans jeton, 401 avec un jeton inconnu, 401 avec un schéma autre que Bearer, acteur correct pour chacun des quatre jetons.
  2. **L'application composée**, en processus avec son lifespan : refus de démarrer (jeton manquant, trop court, en double, sans valeur dans le message), Hosts acceptés et refusés, routes de l'API inchangées, nettoyage des exécutions interrompues au démarrage.
  3. **Un test de bout en bout** : un vrai uvicorn sur un port libre, une base temporaire et des jetons de test. Le client MCP officiel (`streamablehttp_client`) se connecte avec le jeton `worker`, en passant par un `Host` autorisé, appelle `add_comment`, et le test vérifie `author == "worker"`. C'est le seul test lent : il prouve que le lifespan MCP, le transport réel et le chemin de l'acteur s'assemblent.
- **Le stdio** reste couvert par les tests de l'étape 1, qui ne doivent changer que si le changement de signature de construction du serveur l'exige.
- **Précédents dans le dépôt** : le test de démarrage du socle (un import cassé n'avait été vu que par le smoke test), les tests de l'adaptateur MCP de l'étape 1, les tests de contrats d'import.
- **En production**, le smoke test de l'intégrateur passe par le vrai `Host` public, à travers Caddy.

## Out of Scope

- L'API REST du Kanban : elle viendra à l'étape 5, avec l'interface web.
- OAuth 2.1 et toute émission ou révocation de jetons en ligne.
- Des droits différents par acteur (au-delà de ceux que le cœur applique déjà) : chaque jeton donne l'identité, le cœur décide.
- Les agents de l'étape 3 et leur configuration `mcp_servers`.
- La sauvegarde automatique de la base.
- Toute exception d'authentification pour localhost ou une adresse d'origine.

## Further Notes

À vérifier par l'architecte sur le SDK MCP installé, et à consigner dans `architecture.md` :

- le chemin exact du `scope` ASGI jusqu'au contexte de requête de l'outil ;
- le comportement de `stateless_http=True` ;
- la façon de lancer le lifespan de l'application MCP depuis l'application parente montée ;
- la configuration des Hosts autorisés (protection DNS rebinding) et son comportement derrière Caddy ;
- que `board.recover_interrupted_runs` accepte bien l'acteur `"user"`.

Menaces à reprendre dans le modèle de menaces : usurpation d'identité (jeton deviné, deviné par mesure du temps, ou acteur déclaré), fuite d'un jeton (journaux, dépôt, message d'erreur), « député confus » via localhost ou SSRF, DNS rebinding, perte de la base au déploiement, accès d'un agent détourné au fichier de la base.
