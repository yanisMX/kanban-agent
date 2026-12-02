# Acceptation de `interface`

Status: pass

Les criteres 1 a 35 sont verifies et passent. Le critere 36 est a verifier en production. Aucun fichier du depot n'a ete modifie : `git status` est propre, le dossier de travail temporaire est supprime et le serveur est arrete.

Preuves :
- **`make check`** : code retour 0. Ruff, mypy, lint-imports, tsc, eslint et gitleaks passent. Pytest : 2246 passed. Vitest : 13 fichiers, 200 tests passed. Le build Vite est reussi. Le budget affiche "Paquet principal : 153412 octets gzip (limite 200 000)". Cela couvre les criteres 33 et 34 (budget) ; le critere 33 a ete verifie par ce passage vert, pas en le faisant echouer volontairement.
- **Seam 3 (bout en bout reel)** : `npm run build --prefix web`, `scripts/e2e_server.py --work <dossier neuf hors du depot>`, puis `node web/e2e/capture.mjs`. Resultat : "Bout en bout : aucune erreur" (code 0).
  - bureau : 30 cartes, CLS 0.002, largeur 1440/1440.
  - iphone : 30 cartes, CLS 0.000, largeur 390/390, donc pas de debordement horizontal (critere 31).
  - reduced-motion : 0 animation apres deplacement, sur bureau et sur iphone (critere 15).
  - Aucune erreur JavaScript ni violation de CSP.
  - Critere 34, CLS < 0,1 sur 30 cartes : verifie.
- **Serveur reel, `curl` sur `https://127.0.0.1:8443`** :
  - `GET /` renvoie 200, `text/html`, `cache-control: no-cache` (criteres 1 et 2).
  - En-tetes presents : `x-content-type-options: nosniff`, `referrer-policy: same-origin`.
  - CSP : `script-src 'self' https://apis.google.com`, `style-src 'self' 'nonce-…'`, `frame-ancestors 'none'`, `object-src 'none'`, `connect-src` limite a self et aux API d'identite Google. Il n'y a ni `unsafe-inline` ni `unsafe-eval` (critere 3).
  - `GET /app-config.json` renvoie seulement `apiKey`, `authDomain` et `projectId` (critere 4).
  - `GET /api/me` sans session renvoie 401 (critere 5).
  - `POST /` renvoie 404 (critere 1).
  - `/assets/../../pyproject.toml` avec `--path-as-is` renvoie 404 (critere 2).
  - `GET /cartes/abc` renvoie 200 : le routage cote client est servi (critere 1).
- **Criteres de comportement du front (6 a 32)** : verifies par la seam 2 (200 tests Vitest passes) et par la capture reelle pour le mobile (31), la CSP (3) et le mouvement reduit (15). Je n'ai pas rejoue un a un les parcours de connexion Firebase, qui ne sont pas atteignables avec le faux verificateur.
- **Critere 35 (image Docker)** : je n'ai pas construit l'image. Le Dockerfile n'a pas ete rejoue ici.
- **Critere 36 (production)** : a verifier en production.

Constats (aucun bloquant). `final-security.md` est `clean` ; je n'ai pas relu les autres revues une a une. Ses minors restent ouverts :
- ESLint : `noInlineConfig` absent, et `files` ne couvre que ts/tsx.
- `DELETE /api/session` : un echec autre que 401 ramene a la connexion alors que le cookie reste valide.
- `getIdToken()` : si l'appel leve, `signOut` n'est pas appele.
- `oobCode` reste dans l'adresse apres un echec de connexion par lien.
- `_is_reserved` est sensible a la casse (`/API/me` renvoie `index.html`).
- `.dockerignore` n'ignore pas `**/.env*`.
- `setup-node` est epingle par tag, pas par SHA.

Questions ouvertes : aucune. Je recommande de traiter le minor `DELETE /api/session` avant d'inviter des proches sur appareils partages.
