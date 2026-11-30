# Security review 13, cycle 1

Status: clean

J'ai relu tout le diff `134fe31~1..HEAD`. Il touche 7 fichiers source, la borne PyJWT (`pyproject.toml`, `requirements.txt`, `uv.lock`, version résolue 2.15.1) et les tests. J'ai suivi chaque point d'entrée touché : `/api/admin/*`, `POST /api/session`, `POST /api/admin/invitations`, les routes `/api/cards*`, `/mcp`, le stdio, la route Bearer du livrable et l'environnement de l'agent (`_billing_env`).
- `owner` vient toujours de la session, ou de l'administrateur résolu au démarrage. Aucun appel de production ne s'appuie sur un défaut.
- `caller` vérifie le rôle avant `_read_object` sur chaque route admin.
- `isascii()` ferme le signe Kelvin sur les deux entrées.
- C12, C14, C17 et C25 sont en place et testés.

Tests ciblés lancés au premier plan, sans `make check` : 284 réussis (`test_hardening`, `test_api_admin`, `test_api_session`, `test_billing_options`, `test_kanban_isolation`, `test_deliverable`).

J'ai rejoué 5 mutations dans une copie hors du dépôt. Chacune donne du rouge :
- `CLAUDE_CODE_USE_BEDROCK` retiré : 4 rouges.
- `CLAUDE_CODE_USE_VERTEX` retiré : 4 rouges.
- Comparaison du propriétaire retirée de `_owned` : 30 rouges.
- Contrôle du rôle retiré de `caller` : 13 rouges.
- `isascii()` retiré : 8 rouges.

## Sécurité
- [minor] [hardening] /Users/yanismohamed/dev/kanban-agent/app/kanban/mcp_server.py:66-72 : `build_server` garde `owner: int | None = None`. `None` y désigne l'administrateur, ce qui s'écarte de C12. Les deux appels de production (`http_app.py:62`, `mcp_server.py:62`) passent `owner=`, donc aucun chemin réel n'utilise ce défaut. Correctif : `*, owner: int` obligatoire, à reporter dans `durcissement-reporte.md`.
- [minor] [hardening] /Users/yanismohamed/dev/kanban-agent/app/orchestrator/reconciler.py:216-217 : si le propriétaire est inconnu après un redémarrage, `_comment` utilise le compte de l'administrateur. Sur la carte d'un proche, le cœur répond `CardNotFound`. Aucune fuite et aucune écriture sur une autre carte : le commentaire est seulement perdu. Ce comportement existait avant ce ticket. Correctif possible : lire `owner_id` de la carte dans `Board.schedule` ou dans l'exécution.

## Open questions
1. Faut-il rendre `owner` obligatoire sur `build_server` maintenant ? Recommandation : non, plus tard dans `durcissement-reporte.md`. Aucun chemin de production ne l'exploite.
