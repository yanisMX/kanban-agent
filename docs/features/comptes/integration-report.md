# Rapport d'intégration : comptes

Status: ready

**Wrote:** /Users/yanismohamed/dev/kanban-agent/docs/architecture.md, /Users/yanismohamed/dev/kanban-agent/docs/CHANGELOG.md, /Users/yanismohamed/dev/kanban-agent/docs/features/comptes/durcissement-reporte.md

## Summary
- Branche à jour avec `main`. Un seul `make check`, au premier plan : 1977 tests passent, toutes les portes sont vertes.
- Documentation du projet mise à jour.
  - `docs/architecture.md` : `add_comment_for` retiré du tableau des modules. `deliverable_app` et `serve_deliverable` exigent `owner`. La puce « écarts provisoires » est remplacée par « mineurs reportés » : seul `build_server` garde `owner: int | None = None`. Une ligne a été ajoutée au journal.
  - `docs/CHANGELOG.md` : entrée du 2026-11-30 pour l'étape 5a.
  - `durcissement-reporte.md` : 5 critères ajoutés.
- Smoke test : serveur lancé avec uvicorn sur un `/data` vide, puis arrêté.
  - `GET /health` rend 200.
  - `GET /api/me` sans cookie rend 401.
  - `POST /mcp` sans jeton rend 401.
  - `list_cards` avec le jeton rend 200 et une liste vide.
  - `create_card` a été refusé par la validation : ma charge d'essai était fausse (`role` doit valoir `report`). Je n'ai pas relancé la création d'une carte.

## Notes
- CI : je ne peux pas la juger. Sur le dépôt distant, `origin/feature/comptes` est 105 commits derrière la branche locale. Le seul run connu est celui du commit « docs(comptes): plan » (vert, 2026-11-27). Il n'y a pas de run sur le HEAD actuel. Il faut pousser, puis lire le run. Ce n'est pas un blocage.
- Les modifications de documentation sont dans l'arbre, non commitées. `factory advance` les commitera.
- Critère 36 (production) : sauvegarder `/data/kanban.db` avant le déploiement, car l'ancien code refuse une base v4. Vérifier ensuite `/health`, `/api/me` sans cookie (401) et le premier test réel. Le pare-feu de sortie du conteneur doit exister avant d'inviter un proche.
- Dans `docs/architecture.md`, la ligne « vers 306 » n'existait plus à ce numéro. Le passage était à la ligne 196, et je l'ai corrigé.

## Commandes proposées
À lancer par la session principale, après accord de l'utilisateur ; je n'ai rien exécuté.
```
git push origin feature/comptes
gh run watch --branch feature/comptes
# CI verte, puis, au moment voulu :
git switch main
git merge --no-ff feature/comptes
git push origin main
```
Le push de `main` lance le déploiement. Sauvegarder `/data/kanban.db` avant.

## Open questions
1. Pousser la branche avant le merge pour lire la CI ? Recommandation : oui, avec `gh run watch`, puis merger seulement si elle est verte.
2. Rendre `build_server(..., owner: int)` obligatoire maintenant ? Recommandation : non. C'est un mineur reporté, déjà noté dans `durcissement-reporte.md`.
