# 01: ménage de l'ancienne API et outillage des tests

Status: in-progress
Blocked by: None
Spec stories: 10, 11
Security boundary: no
Kind: tooling

## What to build
`fastapi` quitte `requirements.txt` et les dépendances de `pyproject.toml` (il reste dans les listes de modules interdits des contrats d'import et de leurs tests) ; `uv.lock` est régénéré. Le commentaire du `read_timeout` du `Caddyfile` décrit ce qui existe (`/mcp`, téléchargement du livrable), sans changer la valeur. Les fixtures qui posent `AGENT_TOKEN` dans l'environnement des tests sont retirées ; les tests qui prouvent le refus d'un ancien jeton restent. `pypdf` entre dans les dépendances de dev, pour lire le texte des PDF au ticket 02. Un test vérifie que chaque module de `app/orchestrator/`, sauf `sdk_runner`, est source du contrat « Seul l adaptateur SDK importe le SDK ».

## Acceptance criteria
- [ ] `fastapi` n'apparaît ni dans `requirements.txt` ni dans `[project].dependencies` ; il reste dans les `forbidden_modules` des trois contrats qui le citent et dans les listes paramétrées de `tests/test_kanban_contracts.py`
- [ ] Le commentaire du `read_timeout` du `Caddyfile` ne parle plus de l'ancienne API ; la valeur est inchangée
- [ ] Aucun test ne pose `AGENT_TOKEN` dans l'environnement du processus
- [ ] Un test liste les modules de `app/orchestrator/` et échoue si l'un d'eux, hors `sdk_runner`, n'est pas source du contrat du SDK ; ajouter un module factice hors du contrat le rend rouge (F-016)
- [ ] `pypdf` est dans le groupe `dev` et `uv.lock` correspond aux dépendances
- [ ] Le serveur démarre ; tous les tests existants passent

## Seams under test
Lecture de `pyproject.toml`, `requirements.txt`, `Caddyfile` et des fichiers de tests (tests de contrats et de déploiement existants) ; `create_app(env)` pour le démarrage.

## Notes
Critères 10 et 11 de la spec ; décisions 1 et 2 de l'architecture. Si `lint-imports` refuse un module interdit non installé, signaler `needs-input` au lieu de retirer un cas de test.
