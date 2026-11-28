# 02: Vérificateur Firebase

Status: in-progress
Blocked by: 01
Spec stories: 2, 13, 20
Security boundary: yes

## What to build
Le port `IdentityVerifier` et son adaptateur Firebase. L'adaptateur vérifie un jeton d'identité : RS256 seul (en-tête `alg` contrôlé avant tout), `kid` connu, `aud` = `FIREBASE_PROJECT_ID`, `iss` du projet, `exp` futur, `iat` et `auth_time` passés, `sub` non vide ; il rend l'`uid`, l'adresse et l'état « adresse vérifiée ». Les clés publiques de Google se téléchargent avec délai et taille bornés, sans redirection, et restent en cache selon `Cache-Control`. Clés inaccessibles et cache périmé : erreur « indisponible », sans réutiliser le cache.

## Acceptance criteria
- [ ] Un jeton signé par une clé RSA du test et valide rend l'utilisateur vérifié
- [ ] Un cas refusé par vérification : signature fausse, `kid` inconnu, `aud`, `iss`, `exp`, `iat` futur, `auth_time` futur, `sub` vide, `alg` autre que RS256 (dont `none` et HS256) (critère 2, côté adaptateur)
- [ ] Clés inaccessibles : erreur « indisponible » (503 plus tard, par la route)
- [ ] Retirer une vérification rend un test rouge (F-016)
- [ ] Tous les tests existants passent

## Seams under test
`FirebaseVerifier(project_id, fetch_keys=, clock=).verify(token)`, avec des clés RSA générées dans le test et un faux téléchargement.

## Notes
Bibliothèque : PyJWT (architecture, « Bibliothèque JWT »). Pas de `PyJWKClient`. Aucun appel réseau réel dans les tests.
