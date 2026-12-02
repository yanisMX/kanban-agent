# 15: Balise du nonce du vrai build

Status: in-progress
Blocked by: 11
Spec stories: 57, 60
Security boundary: yes

## What to build
`app/web/static.py` exige la balise exacte `<meta name="csp-nonce" content="__CSP_NONCE__">` (`_NONCE_TAG`). Le build Vite écrit `<meta name="csp-nonce" content="__CSP_NONCE__" />` (barre finale, `web/index.html` du ticket 00). `create_app` refuse donc de démarrer sur le vrai `web/dist` (`ConfigError`) : la production ne démarrerait pas, et le déploiement échouerait au contrôle `/health`. Aucun test ne démarre l'application sur un vrai build. Trouvé à l'étape code du ticket 11.

- `static.py` accepte la balise du nonce avec ou sans barre finale, et garde ses refus : emplacement absent, présent deux fois, ou hors de cette balise.
- Un test démarre `create_app` sur le `index.html` produit par `vite build` (ou sur `web/index.html`, source du build), pour que tout écart futur entre le build et le serveur casse `make check`.

## Acceptance criteria
- [ ] `create_app` démarre avec un `index.html` dont la balise finit par `" />`, et la page servie porte le nonce de la requête (seam 1).
- [ ] Un test lit `web/index.html` (la source du build) et vérifie que `static.py` l'accepte (seam 7, F-018).
- [ ] Les refus restent : emplacement absent, emplacement deux fois, emplacement hors de la balise.
- [ ] Mutation : revenir à la seule forme sans barre met au moins un test au rouge.
- [ ] Tous les tests existants passent

## Seams under test
1, 7.
