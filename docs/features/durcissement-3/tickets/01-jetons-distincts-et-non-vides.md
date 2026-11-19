# 01: Les jetons du tableau sont distincts du jeton de l'API, et le gardien refuse un jeton vide

Status: in-progress
Blocked by: None
Spec stories: 1, 7
Security boundary: yes

## What to build
Au démarrage en HTTP, la validation des jetons d'acteur refuse tout `KANBAN_TOKEN_*` dont la valeur est égale à `AGENT_TOKEN`, quand celui-ci est présent et non vide. Le refus rejoint la configuration refusée existante, avec un message qui nomme les variables et jamais une valeur. Le gardien refuse lui-même d'être construit avec un jeton vide pour un acteur, même sans passer par la validation du démarrage.

## Acceptance criteria
- [ ] Chacun des quatre `KANBAN_TOKEN_*` égal à `AGENT_TOKEN` fait échouer la création de l'application racine par `TokenConfigError` ; le message contient le nom de la variable et `AGENT_TOKEN`, et ne contient aucune valeur de jeton
- [ ] Le même refus est observé par la validation des jetons appelée directement
- [ ] `AGENT_TOKEN` absent ou vide dans l'environnement lu : aucun refus pour ce motif ; jetons distincts de `AGENT_TOKEN` : démarrage normal
- [ ] Construire le gardien avec un jeton vide pour un acteur lève `TokenConfigError` ; le message nomme l'acteur et ne contient aucune des autres valeurs
- [ ] Tous les tests existants passent sans modification

## Seams under test
Seam 1 : `create_app(env)` avec le client de test (entrée exposée, F-014). Seam 2 : `load_tokens(env)` et `BearerGuard(app, tokens)`.

## Notes
Critères 1 et 8 de la spec. Le contrôle ne vit que dans la validation HTTP : le mode stdio n'est pas concerné.
