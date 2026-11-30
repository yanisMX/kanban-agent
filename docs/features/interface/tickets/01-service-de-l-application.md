# 01: Service de l'application

Status: in-progress
Blocked by: 00
Spec stories: 1, 57, 60
Security boundary: yes

## What to build
`app/web/static.py` et `app/server.py`, selon « Interfaces ».

## Acceptance criteria
- [ ] spec 1 à 5
- [ ] chemins hostiles (I10) et préfixes réservés (I11) paramétrés
- [ ] CSP exacte lue directive par directive (I6, I8, I16)
- [ ] nonce neuf par réponse, égal à la balise (I7)
- [ ] refus de démarrer sans `FIREBASE_API_KEY` ou avec une valeur ou un `FIREBASE_AUTH_DOMAIN` contenant `;`, espace, apostrophe ou saut de ligne, message sans la valeur (I9)
- [ ] `WEB_DIST` sans `index.html` ou sans emplacement → refus
- [ ] sans `WEB_DIST`, `GET /` → 404 comme avant
- [ ] `/app-config.json` à trois clés exactes (I12)
- [ ] `Referrer-Policy` (I4)
- [ ] routes existantes identiques et sans en-tête nouveau
- [ ] Tous les tests existants passent

## Seams under test
1 (entrée exposée de tous les refus).

## Notes
mise à jour des aides d'environnement des tests (voir plus haut).
