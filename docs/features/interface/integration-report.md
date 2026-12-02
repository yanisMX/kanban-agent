# Intégration de `interface`

Status: ready

**1. Branche et `make check`**
- `feature/interface` contient `main` (`git merge-base --is-ancestor main HEAD` réussit). 105 commits d'avance, aucun conflit.
- `make check` en avant-plan : code retour 0, y compris gitleaks, le build Vite et le budget "Paquet principal : 153412 octets gzip (limite 200 000)". Je n'ai pas relu le compte des tests Pytest et Vitest de ce passage. Celui de l'acceptation donnait 2246 tests Python et 200 tests Vitest.

**2. CI**
- Non lisible. Le dépôt a un remote GitHub (`origin`), mais la branche `feature/interface` n'y a pas été poussée.
- `git ls-remote` ne montre que `main` et `feature/kanban-etape-5-interface`. `gh run list` n'a donc rien rendu pour cette branche, et `gh` a ensuite signalé que sa limite de débit était atteinte.
- C'est une note, pas un blocage. La CI tournera au push de la branche ; à consulter avant de fusionner, par exemple avec `gh run list --branch feature/interface`.

**3. Documentation (seuls fichiers modifiés)**
- `docs/architecture.md` :
  - Statut daté du 2026-12-02.
  - Paragraphe « Interface web (étape 5b) » dans la vue d'ensemble.
  - Diagramme : dernière route `/{path:path}` servie par `web.static`.
  - Trois lignes ajoutées au tableau des modules : `app/web/static.py` (CSP exacte, nonce, chemins, préfixes réservés, en-têtes), `web/` (front) et `scripts/e2e_server.py` avec `web/e2e/capture.mjs`.
  - Mises à jour de `app/server.py`, de la ligne Déploiement (Dockerfile en deux étapes, `WEB_DIST`), de la liste des routes et de la section Tests.
  - Limites : les minors ouverts de la sécurité finale et de l'acceptation, et le critère 36 de l'étape 5b en production.
  - Entrée de Journal.
- `docs/CHANGELOG.md` : entrée « 2026-12-02 : Kanban étape 5b ».
- Les changements d'architecture des tickets 00 à 15 sont reportés dans le tableau des modules et le texte qui l'entoure. L'écart du ticket 11, la balise du nonce, est corrigé par le ticket 15 et décrit dans `static.py`.
- `ruff format --check` reste vert. Le dépôt ne contient que ces deux fichiers modifiés, aucune sortie d'outil.

**4. Smoke test, critère 35 (image Docker, non rejoué à l'acceptation)**
- Le démon Docker était arrêté ; j'ai lancé Docker Desktop.
- `docker build --platform linux/amd64 .` réussit, y compris l'étape Node sur le vrai build. La plateforme est forcée parce que pandoc et Typst sont épinglés en amd64.
- L'image finale contient `/app/web-dist` (`index.html` et `assets`) et ni `node` ni `npm`.
- Conteneur lancé avec `ADMIN_EMAIL`, `FIREBASE_PROJECT_ID`, `FIREBASE_API_KEY` de test, `DOMAIN` et `KANBAN_TOKEN_USER`. Il démarre (`Application startup complete`), donc le correctif de la balise du nonce du ticket 15 tient sur le vrai `web/dist`. Le healthcheck Docker passe à `healthy`.
- Réponses observées par `curl` sur le port publié :
  - `GET /` : 200, `text/html`, `no-cache`. La balise `csp-nonce` porte un nonce, différent à chaque réponse.
  - La CSP est celle attendue : `script-src 'self' https://apis.google.com`, `style-src 'self' 'nonce-…'`, `frame-src https://demo-proj.firebaseapp.com`, `frame-ancestors 'none'`, `object-src 'none'`. Elle ne contient ni `unsafe-inline` ni `unsafe-eval`. `nosniff` et `Referrer-Policy: same-origin` sont présents.
  - `GET /health` : 200 `{"ok":true}`.
  - `GET /app-config.json` : trois clés exactes (`apiKey`, `authDomain`, `projectId`).
  - `GET /api/me` sans cookie : 401.
  - `GET /cartes/1` : 200, `index.html`.
  - `GET /assets/nope.js` : 404 JSON.
  - `GET /assets/index-*.js` : 200, `text/javascript`.
- Le bout en bout dans un navigateur (seam 3, 30 cartes, mobile, CSP, mouvement réduit) a été vérifié à l'acceptation et n'a pas été rejoué ici.
- Nettoyage : conteneur et image `kanban-smoke:integ` supprimés, cache de build purgé (3,1 Go). Les images de base Node et Python étaient parties avec le prune. Il reste uniquement les conteneurs et images qui préexistaient (postgres, redis, minio, etc.), que je n'ai pas touchés. Docker Desktop reste lancé, car je l'ai démarré. Aucune commande ne tourne en arrière-plan.

**5. Commandes pour la session principale, après accord de l'utilisateur**
- Commiter d'abord les deux fichiers de doc, ce que fait `factory advance`.
- Avant le merge, poser la variable GitHub : `gh variable set FIREBASE_API_KEY --body "<apiKey de firebaseConfig>"`. Sans elle, le serveur refuse de démarrer en production.
- Pousser la branche pour obtenir la CI, la lire, puis fusionner :
  ```
  git push -u origin feature/interface
  gh run list --branch feature/interface
  git checkout main
  git merge --no-ff feature/interface
  git push origin main
  ```

**Questions ouvertes**
- Aucune qui bloque.
- Recommandation, déjà notée par l'acceptation : traiter le minor `DELETE /api/session` (un échec autre que 401 ramène à la connexion alors que le cookie reste valide) avant d'inviter des proches sur appareils partagés.
- Reste à faire en production : le critère 36 (connexion réelle, CSP dans un vrai navigateur, domaine autorisé dans Firebase).
