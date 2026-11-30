# 02: Coquille, client de l'API et session

Status: in-progress
Blocked by: 00
Spec stories: 6, 7, 8
Security boundary: yes

## What to build
`App`, `api/types.ts`, `api/client.ts`, `routing.ts`, `TopBar` (adresse, « Se déconnecter »), `SignInPage` (statique), `BoardPage` (vide), `NotFoundPage`, `main.tsx`, faux `fetch` et fixtures, `tests/test_web_contract.py`.

## Acceptance criteria
- [ ] spec 6 (le tableau n'apparaît jamais pendant `GET /api/me`, ni après un 401)
- [ ] spec 11 (déconnexion, 401 → « Session expirée », puis aucune requête pendant 30 s, I18)
- [ ] chaque requête a une adresse relative `/api/…`, `credentials: "same-origin"`, aucun `Authorization` (I3)
- [ ] chemin inconnu → « Page introuvable »
- [ ] `meta.json` égal à `meta()` (vert d'avance justifié)
- [ ] Tous les tests existants passent

## Seams under test
2.
