# 11: Bout en bout léger

Status: in-progress
Blocked by: 01, 10, 13, 14
Spec stories: 17, 52, 53, 57
Security boundary: yes
Kind: tooling

## What to build
`scripts/e2e_server.py` (`build_app(work, dist)`, `main(argv)` : faux vérificateur et runner inerte définis dans le script, 30 cartes semées par le cœur dans toutes les colonnes, `needs_info` et Échec compris, HTTPS auto-signé sur `127.0.0.1:8443`) et `web/e2e/capture.mjs`.

## Acceptance criteria
- [ ] `build_app` : `POST /api/session` avec le jeton de test pose le cookie, `GET /api/cards` rend 30 cartes
- [ ] `main(["--host", "0.0.0.0"])` refuse (I21)
- [ ] le Dockerfile ne copie ni `scripts/` ni `tests/`
- [ ] `capture.mjs` (bureau et iPhone 13) sort en échec sur une erreur JavaScript, une violation de CSP (`securitypolicyviolation`, I6), un débordement à 390 px, un CLS ≥ 0,1 avec 30 cartes, une animation sous `reducedMotion: "reduce"` après un déplacement
- [ ] Tous les tests existants passent

## Seams under test
3, `tests/test_e2e_server.py`.
