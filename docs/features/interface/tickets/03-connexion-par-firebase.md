# 03: Connexion par Firebase

Status: in-progress
Blocked by: 02
Spec stories: 1, 2, 3, 4, 5, 59
Security boundary: yes

## What to build
`identity/types.ts`, `identity/firebase.ts`, `auth/pendingEmail.ts`, `SignInPage`.

## Acceptance criteria
- [ ] spec 7 à 10
- [ ] `continueUrl` = origine + `/connexion` même avec `?continueUrl=` dans l'adresse (I5)
- [ ] après connexion par lien, adresse `/` sans `oobCode` (I4) et clé de `sessionStorage` effacée
- [ ] `localStorage`, `sessionStorage` et `document.cookie` vides après connexion (I2)
- [ ] fenêtre fermée → aucun message
- [ ] lien invalide → message
- [ ] 401 de `POST /api/session` → « Connexion refusée »
- [ ] seam 2b : `initializeAuth` avec `inMemoryPersistence`, jamais `getAuth`, `signOut` appelé avant le jeton, configuration lue à `/app-config.json`, codes Firebase traduits en `IdentityFailure`
- [ ] Tous les tests existants passent

## Seams under test
2, 2b.
