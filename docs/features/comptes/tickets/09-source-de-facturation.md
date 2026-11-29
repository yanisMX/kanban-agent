# 09: Source de facturation

Status: in-progress
Blocked by: 04, 07
Spec stories: 25, 36, 37, 38
Security boundary: yes

## What to build
`Board.schedule` rend les cartes candidates dans l'ordre des `id`, chacune avec le rôle, le statut, la dépense du jour et le plafond de son propriétaire, plus la dépense et le plafond de la clé API. Une règle unique du cœur donne la source : `subscription` pour un `admin`, `api_key` pour un `member`. `AgentRequest` porte la source. `SdkRunner` pose la valeur de la source choisie, vide l'autre, et vide aussi `ANTHROPIC_AUTH_TOKEN`. Un propriétaire désactivé ne part pas, sans commentaire.

## Acceptance criteria
- [ ] Avec un faux runner : une carte de l'administrateur part avec `subscription`, une carte d'un proche avec `api_key` (critère 18)
- [ ] `build_options` « abonnement » : `CLAUDE_CODE_OAUTH_TOKEN` = jeton, `ANTHROPIC_API_KEY` vide ; « clé API » : l'inverse ; `ANTHROPIC_AUTH_TOKEN` toujours vide ; jamais les deux valeurs (critère 19)
- [ ] La carte d'un compte désactivé ne démarre pas (partie du critère 22)
- [ ] Échanger les sources rend un test rouge (F-016)
- [ ] Tous les tests existants passent

## Seams under test
`Orchestrator.reconcile_once()` avec `tests/orchestrator_fakes.py` ; `build_options(request, credentials=)`.

## Notes
Sans `CLAUDE_CODE_OAUTH_TOKEN`, une carte de l'administrateur échoue en Échec `error` (architecture, question 8). Tests existants à re-viser : `AgentRequest` sans source, `build_options(request)` (ligne 09 du tableau).
