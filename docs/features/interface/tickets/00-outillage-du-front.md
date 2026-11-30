# 00: Outillage du front

Status: in-progress
Blocked by: None
Spec stories: 61
Security boundary: yes
Kind: tooling

## What to build
Créer `web/` (fichiers d'outillage de la liste fermée, `src/main.tsx` et `src/App.tsx` minimaux, `tests/setup.ts`), dépendances exactes du tableau ci-dessus, `Makefile` (cibles `web-deps`, `lint`, `test`, `build`, `check: lint test build`), `scripts/web_budget.py` (+ `scripts` dans `[tool.mypy] files`), CI (`actions/setup-node` avec `node-version-file: web/.nvmrc`), Dockerfile en plusieurs étapes, `.dockerignore`, `.gitignore`, `.gitleaks.toml`, `FIREBASE_API_KEY=` dans `.env.example` et dans `deploy.yml` (`vars.FIREBASE_API_KEY`, `ENV_NAMES`).

## Acceptance criteria
- [ ] `make -n check` lance dans l'ordre les portes Python, `typecheck`, `lint` du front, gitleaks, pytest, Vitest, build, budget, sans erreur ignorée
- [ ] ESLint échoue sur chaque API interdite (paramétré, le message cite la règle), et accepte `sessionStorage` dans `src/auth/pendingEmail.ts` seulement
- [ ] budget : faux `dist` au-dessus de 200 000 octets → code 1 avec la taille, en dessous → 0, import dynamique non compté, manifeste absent → 2
- [ ] `package.json` : versions exactes, verrou présent, `.nvmrc` égal au tag Node du Dockerfile
- [ ] dernière étape du Dockerfile sans `node`, `npm` ni `node_modules`, `ENV WEB_DIST=/app/web-dist`, `npm ci`
- [ ] gitleaks détecte un faux secret dans un dossier `web/src/` temporaire et ignore `web/node_modules/`
- [ ] `.env.example` et `deploy.yml` portent `FIREBASE_API_KEY`
- [ ] Tous les tests existants passent

## Seams under test
7 (`tests/test_web_tooling.py`, `tests/test_web_budget.py`).

## Notes
le test ESLint vérifie la règle citée dans la sortie, pas seulement le code de retour (sinon un `web/` absent le rend vert, F-016). Essayer `npm ci --ignore-scripts` ; si le build échoue, noter l'écart.
