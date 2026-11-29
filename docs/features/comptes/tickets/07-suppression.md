# 07: Suppression d'une carte

Status: in-progress
Blocked by: 06
Spec stories: 47, 57, 58, 59, 60
Security boundary: yes

## What to build
`DELETE /api/cards/{id}` pose `deleted_at`. La carte disparaît du web, du MCP et de la file ; `start_run` refuse une carte supprimée. Le dossier de la carte est effacé du disque. La suppression est refusée pendant une exécution. Les exécutions restent en base et comptent dans les dépenses du jour.

## Acceptance criteria
- [ ] Après suppression : absente de `GET /api/cards` et de `list_cards`, `get_card` la refuse comme inexistante, l'orchestrateur ne la lance plus, son dossier n'existe plus, ses exécutions restent et comptent dans la dépense du jour (critère 31)
- [ ] Pendant une exécution : 409, ni la carte ni le dossier ne changent (critère 32)
- [ ] Supprimer la carte d'un autre compte : 404 (critère 14, suppression)
- [ ] Le dossier ne peut pas s'effacer : 204 et une trace `ERROR` (architecture, question 9)
- [ ] Tous les tests existants passent

## Seams under test
`create_app(..., verifier=FakeVerifier)` ; `Orchestrator.reconcile_once()` pour la file.

## Notes
Aucune suppression dans le MCP (critère 33, déjà vérifié au 05).
