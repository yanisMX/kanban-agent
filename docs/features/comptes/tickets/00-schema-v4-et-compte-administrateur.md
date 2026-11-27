# 00: Schéma v4 et compte administrateur

Status: in-progress
Blocked by: None
Spec stories: 26, 33, 62, 63, 64
Security boundary: yes

## What to build
Le schéma passe en v4 : tables `users`, `invitations`, `sessions` et `settings`, et `cards` reconstruite avec `owner_id` (obligatoire) et `deleted_at`. Une base v1, v2 ou v3 migre en v4 en une transaction. La migration crée le compte administrateur depuis `ADMIN_EMAIL` (rôle `admin`, `uid` vide, plafond 3 $), lui rattache toutes les cartes et pose le plafond de la clé API à 5 $. Le module pur `accounts` naît avec la seule lecture du compte administrateur. Une carte créée est rattachée provisoirement à l'administrateur. `create_app` refuse de démarrer sans `ADMIN_EMAIL` ou sans `FIREBASE_PROJECT_ID`, avec un message sans secret, et démarre sans `ANTHROPIC_API_KEY`.

## Acceptance criteria
- [ ] Une base v3 avec des cartes migre en v4 : toutes les cartes appartiennent au compte administrateur, qui a l'adresse de `ADMIN_EMAIL` et pas d'`uid` (critère 16)
- [ ] Une base v1 ou v2 migre aussi en v4 en une transaction ; une base v5 ou plus refuse de démarrer
- [ ] Sans `ADMIN_EMAIL` (tests, stdio), `open_board` crée l'administrateur avec l'adresse de remplacement `admin@kanban.invalid` ; tant qu'il n'est pas lié, `ADMIN_EMAIL` remplace cette adresse au démarrage
- [ ] `create_app` refuse de démarrer si `ADMIN_EMAIL` ou `FIREBASE_PROJECT_ID` manque, sans citer de valeur ; il démarre sans `ANTHROPIC_API_KEY` (critère 34)
- [ ] Tous les tests existants passent

## Seams under test
`open_board` sur un fichier (migration) ; `create_app` (refus de démarrer).

## Notes
Architecture, « Données » et questions ouvertes 2. Tests existants à re-viser : version de schéma attendue, aides d'environnement de `create_app` (architecture, « Tests existants dont l'attente change », ligne 00).
