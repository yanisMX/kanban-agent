# 04: Une erreur imprévue d'un outil MCP renvoie un message générique, et son détail part dans les logs

Status: in-progress
Blocked by: None
Spec stories: 5, 6
Security boundary: yes

## What to build
Les six outils MCP partagent un seul point de traduction des erreurs. Une erreur métier garde son message actuel. Toute autre exception est journalisée au niveau erreur, avec son type et sa pile d'appels, puis renvoyée au client comme erreur d'outil au message générique « Erreur interne du serveur. », sans chaîner l'exception d'origine. Cela vaut pour l'adaptateur stdio comme pour l'adaptateur HTTP.

## Acceptance criteria
- [ ] Une exception imprévue dans au moins deux outils différents donne au client exactement `Error executing tool <nom>: Erreur interne du serveur.`
- [ ] Le texte reçu ne contient ni le message ni le type de l'exception d'origine, par stdio et par HTTP
- [ ] Un enregistrement de niveau erreur du journal `app.kanban.mcp_server` porte le type d'origine et une pile non vide
- [ ] Un refus métier (carte inconnue) garde exactement son texte actuel et n'émet aucun enregistrement de niveau erreur
- [ ] Tous les tests existants passent sans modification

## Seams under test
Seam 3 : `build_server` et `create_server(env)` avec `call_tool` en mémoire ; `create_kanban_app(env)` avec le client de test et `tools/call` en JSON-RPC (entrée exposée HTTP).

## Notes
Critères 5, 6 et 7 de la spec. Le SDK 2.3 masque déjà le texte de l'exception : la partie « ni texte ni type » est verte d'avance (`factory_green_ok`) ; les tests rouges sont le message exact et la ligne de journal. Questions tranchées 1 et 3.
