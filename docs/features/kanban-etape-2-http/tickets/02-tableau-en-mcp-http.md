# 02: Le tableau répond en MCP HTTP sous `/mcp`, avec l'acteur déduit du jeton

Status: in-progress
Blocked by: 01
Spec stories: 5, 6, 7, 8, 9, 12, 13, 14, 21, 23, 24
Security boundary: yes

## What to build
Les six outils de l'étape 1 sont écrits une seule fois et obtiennent l'acteur par un fournisseur injecté : fixe en stdio (`KANBAN_ACTOR`), lu dans le contexte de la requête en HTTP. Une application du tableau en MCP HTTP sans état place le gardien devant MCP, n'accepte que les Hosts `DOMAIN` et `127.0.0.1:8000`, et au démarrage nettoie les exécutions interrompues au nom de `user` avant de lancer le gestionnaire de sessions MCP.

## Acceptance criteria
- [ ] En HTTP, `tools/list` donne les six outils avec les mêmes noms et descriptions qu'en stdio (seule la description d'`add_comment` dit « signé de l'identité de l'appelant »)
- [ ] `add_comment` avec le jeton `worker` donne `author == "worker"` ; deux jetons successifs donnent deux auteurs
- [ ] Un déplacement interdit renvoie une erreur d'outil au même message qu'en stdio
- [ ] Les Hosts `DOMAIN` et `127.0.0.1:8000` sont acceptés ; tout autre Host est refusé ; sans `DOMAIN`, seul `127.0.0.1:8000` est accepté
- [ ] Une exécution `running` laissée dans la base est `failed` et sa carte en Échec `interrupted` après le démarrage
- [ ] Une configuration de jetons invalide empêche la construction, avant toute ouverture de la base
- [ ] Sans acteur dans le contexte, un outil HTTP échoue en erreur d'outil, jamais avec un acteur par défaut
- [ ] Les tests stdio de l'étape 1 passent sans modification de leur comportement attendu

## Seams under test
Seam 2 de l'architecture : l'application du tableau dans un `TestClient` avec son lifespan, requêtes JSON-RPC brutes avec un Host autorisé. Le stdio reste couvert par les tests existants de la construction du serveur.

## Notes
Critères 5, 6, 7, 12, 14 de la spec. Question ouverte 1 (`DOMAIN`). Piège : le Host par défaut de `TestClient` (`testserver`) est refusé en 421.
