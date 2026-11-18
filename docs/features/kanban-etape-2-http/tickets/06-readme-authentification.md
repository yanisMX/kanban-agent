# 06: Le README explique l'authentification, le déploiement, la sauvegarde et le branchement de Claude Code

Status: ready
Blocked by: 05
Kind: docs
Spec stories: 20, 27, 29, 30, 34
Security boundary: no

## What to build
Le README décrit le modèle d'authentification et ses choix, la génération et la rotation des jetons, la sauvegarde cohérente de la base, et le branchement de Claude Code sur le tableau de production, avec une variante sans secret fournie en fichier d'exemple.

## Acceptance criteria
- [ ] Le modèle d'authentification est expliqué : un jeton par acteur, acteur déduit du jeton, aucune exception pour localhost, protection du Host, refus de démarrer
- [ ] La génération (`openssl rand -hex 32`) et la rotation (`.env` puis redémarrage) des jetons sont documentées
- [ ] La sauvegarde par `sqlite3 … ".backup …"` dans le conteneur, puis sa copie hors du conteneur, est documentée, en précisant Mac ou serveur
- [ ] La commande `claude mcp add --transport http --scope user kanban …` avec le jeton `user` est documentée
- [ ] Un `.mcp.json.example` lit le jeton dans `${KANBAN_TOKEN_USER}` ; aucun jeton réel nulle part
- [ ] Le risque accepté (jetons visibles par l'agent de `/run`) et son ticket prévu avant l'étape 3 sont mentionnés

## Seams under test
Aucun : documentation, vérifiée par la revue et l'acceptation.

## Notes
Critère 17 de la spec. Question ouverte 4. `.mcp.json.example` et non `.mcp.json`, que Claude Code chargerait d'office dans ce dépôt.
