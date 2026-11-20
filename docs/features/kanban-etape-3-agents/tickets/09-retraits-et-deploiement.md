# 09: Retrait de l'ancienne API et des jetons sans usage

Status: in-progress
Blocked by: 08
Spec stories: 43, 52, 53
Security boundary: yes
Kind: tooling

## What to build
L'ancienne API, sa page web, `AGENT_TOKEN` et `MODEL` disparaissent ; le gardien ne charge plus que le jeton `user` ; `.env.example` et le workflow de déploiement changent dans le même commit (ajout de `DAILY_BUDGET_USD`, retrait des variables sans usage), et la copie du point d'entrée de `cloud-init` est vérifiée. Les contrats d'import de l'orchestrateur sont ajoutés, ceux qui citent l'ancienne API retirés (section « Retraits et déploiement » et « Invariants vérifiés par l'outillage » de l'architecture). Les tests de l'ancienne API sont retirés ou adaptés.

## Acceptance criteria
- [ ] `/run`, `/run/stream` et `/jobs/…` répondent 404 ; le serveur démarre sans `AGENT_TOKEN`
- [ ] `/mcp` et la route du livrable refusent en 401 les anciens jetons `triage`, `worker` et `reviewer` ; le serveur démarre avec le seul jeton `user` et refuse de démarrer sans lui
- [ ] Les noms de `.env.example` et ceux envoyés par le déploiement concordent, avec `DAILY_BUDGET_USD` et sans les variables retirées
- [ ] `lint-imports` vérifie : noyau de l'orchestrateur pur, seul l'adaptateur importe le SDK, le tableau n'importe pas l'orchestrateur, la racine reste au sommet

## Seams under test
Seams 7 et 9 de l'architecture : application composée, `lint-imports` et tests de contrats, tests des fichiers de déploiement.

## Notes
Critères 28, 29, 30 de la spec. Après la fusion et avant ce déploiement : sauvegarde de la base ; après : suppression par l'utilisateur des secrets `AGENT_TOKEN`, `KANBAN_TOKEN_TRIAGE/_WORKER/_REVIEWER` et de la variable `MODEL` (questions tranchées 8, 9). Menace M16. F-012.
