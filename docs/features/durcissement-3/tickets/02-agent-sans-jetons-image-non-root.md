# 02: L'agent `/run` ne voit aucun jeton, et l'image reste non-root

Status: in-progress
Blocked by: None
Spec stories: 2, 9
Security boundary: yes

## What to build
Les options données à l'agent `/run` écrasent par la chaîne vide les cinq variables de jetons (`AGENT_TOKEN` et les quatre `KANBAN_TOKEN_*`), quel que soit l'environnement du serveur. Les autres variables, dont la clé d'API Anthropic, restent transmises par le SDK. L'API n'importe pas le Kanban (contrat d'import) : la liste des noms y est répétée. Un test statique fige l'utilisateur non-root de l'image : la dernière directive `USER` du `Dockerfile` doit être exactement `app`.

## Acceptance criteria
- [ ] Avec des `KANBAN_TOKEN_*` et un `AGENT_TOKEN` non vides dans l'environnement, les options de l'agent fixent exactement les cinq variables de jetons à `""`
- [ ] La clé d'API Anthropic n'est pas écrasée ; les autres options de l'agent (outils autorisés, sources de réglages, budget) ne changent pas
- [ ] Le test du `Dockerfile` passe sur le vrai fichier, et échoue sur un texte dont la dernière `USER` est `root`, `1000` ou `app:app`, ou qui n'a aucune `USER`
- [ ] Tous les tests existants passent sans modification

## Seams under test
Seam 4 : `agent_options(workdir)` de l'API, importée après avoir posé `AGENT_TOKEN` (l'agent n'est jamais lancé). Seam 5 : lecture statique du `Dockerfile`.

## Notes
Critères 2 et 10 de la spec. Le test du `Dockerfile` est vert d'avance (`factory_green_ok`). Risque résiduel accepté : `/proc/1/environ` et `/data/kanban.db` restent lisibles par l'agent (isolation à l'étape 3).
