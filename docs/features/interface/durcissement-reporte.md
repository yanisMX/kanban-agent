# Durcissement reporté de `interface`

Points mineurs des reviews de `interface` (tickets 00 à 13), regroupés et dédoublonnés. Aucun n'est bloquant : chacun a été jugé `minor`. Les points déjà corrigés par un ticket suivant sont retirés (CSS du ticket 10, `consumed_at` et `{cards}` du ticket 13, icône ☰, anneau et marges du ticket 14). À traiter dans un ticket de durcissement après la fonctionnalité, chaque correction précédée d'un test rouge (F-001).

## Outillage et lint (00)
- [ ] ESLint : règles I1/I2 appliquées aussi aux fichiers `.js` ; `linterOptions: { noInlineConfig: true }` ; accès calculés et indirects (`window["localStorage"]`, `document["cookie"]`, `globalThis.document`) et `document.writeln` refusés ; `import type` de `firebase/auth` autorisé (00-1, 00-security-1).
- [ ] `test_a_static_import_is_counted` prouve la récursivité des imports statiques (00-1).
- [ ] `actions/setup-node` épinglé par SHA, comme le reste de la CI (00-security-1).
- [ ] `npm audit` : 4 vulnérabilités `high` à examiner.
- [ ] pytest : `tmp_path_retention_policy = "none"` dans `pyproject.toml` (disque de la machine).

## Service des fichiers (01)
- [ ] `static.py` : préfixes réservés insensibles à la casse et à la double barre (`/API/me`, `//api/me`), `/cards` sans barre finale ; `_PROJECT_ID` refuse un tiret au début ou à la fin ; `assert` remplacés par un garde explicite (01-1, 01-2, 01-security-1).
- [ ] `_read_regular_file` : ouverture par `dir_fd` + `O_NOFOLLOW` sans intervalle avec `realpath` ; un test prouve `O_NOFOLLOW` seul (01-security-1).

## Client, session et connexion (02, 03)
- [ ] Une réponse 2xx non JSON rejette en `ApiError`, pas en `SyntaxError` (02-1).
- [ ] Échec réseau ou 503 sur `GET /api/me` au démarrage : message « serveur injoignable », pas la page de connexion muette (02-1).
- [ ] `/connexion` avec une session ouverte revient à `/` (02-1).
- [ ] `URL.revokeObjectURL` différé après `link.click()` (Safari) (02-1).
- [ ] `DELETE /api/session` en échec (réseau, 500) : l'application reste connectée et l'annonce (02-1, 02-security-1).
- [ ] Identifiant de carte borné (`Number.isSafeInteger`) dans `routing.ts` et `client.ts` (02-security-1, 06-security-1).
- [ ] Test I18 (« aucune requête pendant 30 s après un 401 ») qui prouve vraiment l'absence de requête (02-security-1).
- [ ] Code mort `void http;` dans `api-client.test.ts` (02-1).
- [ ] Firebase : `signInWithPopup` sans étape asynchrone avant (Safari bloque la fenêtre) ; `try/finally` autour de `getIdToken` pour toujours appeler `signOut` ; `oobCode` retiré de l'adresse après un refus et quand une session est déjà ouverte ; test de `replaceState` (I4) ; test du `signOut` attendu (03-1, 03-security-1).
- [ ] `SignInPage` : `api`, `identity` et `onSignedIn` obligatoires (03-1).
- [ ] Spec 10 : préciser que la base `firebase-heartbeat-database` (sans jeton) est admise (03-1).

## Tableau, rafraîchissement, tiroir (04, 05, 06)
- [ ] `usePolling` : onglet caché au montage, appel `stop()` au début de `start()`, onglet caché puis visible pendant une lecture ; un test pour chacun (04-1, 04-security-1).
- [ ] `schedule` remis à `null` à la déconnexion et après un 401 (04-1).
- [ ] Échec de `GET /api/cards` hors 401 : message visible (04-1).
- [ ] Test de l'heure locale de fin de pause qui distingue local et UTC (04-1).
- [ ] Message d'annonce vidé à la lecture suivante sans changement : un test (05-1).
- [ ] `MotionConfig reducedMotion="user"` et `layout` de `CardTile` vérifiés par la capture (05-1).
- [ ] Tiroir : `aria-describedby` vers `SheetDescription` ; erreurs autres que 404 affichées ; arrêt de la relecture après « Carte introuvable » ; statuts et types d'exécution en français ; coût total affiché même sans exécution (06-1, 06-security-1).
- [ ] Test I1 du tiroir étendu à `subject`, `goal`, `audience` (06-security-1).

## Création, actions, administration (07, 08, 09)
- [ ] Résumé du 422 qui nomme le champ ; bouton « Réessayer » si `GET /api/meta` échoue ; focus vers le résumé ou le premier champ en erreur après un refus (07-1, 08-1).
- [ ] Mise en évidence : classe d'animation et marqueur `data-highlight-animated` tirés du même booléen (07-2).
- [ ] « Répondre et relancer » : pas de commentaire en double après un déplacement refusé (08-1).
- [ ] Modification : pas d'option vide pour « Profondeur » (`params.depth: null` refusé par le cœur) ; `aria-invalid` et `aria-describedby` par champ (08-1).
- [ ] Tests des refus 409 sur `DELETE` et `PATCH`, et du nom de fichier à caractère de contrôle au niveau du tiroir (08-1).
- [ ] `AGENT_ONLY` redondant dans `domain/actions.ts` ; « Modifier » et « Supprimer » inactifs pendant une action ; message si `GET /api/meta` échoue dans le tiroir (08-1).
- [ ] Titre du test « désactiver son propre compte » corrigé, ou test qui agit vraiment sur son propre compte (09-1).

## Mobile, styles, contrat (10, 13)
- [ ] Test du passage bureau ↔ mobile sur une page montée (`change` de `matchMedia`) (10-1).
- [ ] Chiffre du paquet dans `architecture.md` : « niveau de compression différent », ou le seul chiffre de `web_budget.py` (10-2, 10-3).
- [ ] `test_shape_rejects_a_bare_array_fixture` retiré (il teste un helper) ; faux serveurs construits depuis les fixtures du contrat (13-1).

## Thème (14)
- [ ] Champ `tone` (ou `kind`) sur les actions de `CardActions` : le style ne dépend plus du libellé (« Annuler ») (14-2, 14-3).
- [ ] Classe `btn-primary` pour les actions primaires de la maquette (« Nouvelle carte », « Valider », « Lancer l'agent », « Relancer »), qui ne sont pas `type="submit"` (14-2).
- [ ] Pas de nouveau test sur des noms de classes au-delà du critère du ticket 14 (14-2, 14-3).

## Bout en bout (11)
- [ ] Scénario `{"cards": 29}` du faux `playwright-core` : sortie 1 et ligne « cartes affichées » (11-2).
- [ ] Section « Ticket 11 » d'`architecture.md` : tests qui exécutent le script contre un faux, `KANBAN_CAPTURE_CHROME`, navigateur par défaut macOS arm64, `FileExistsError` sur une base existante (11-2).

## Balise du nonce (15)
- [ ] Un test « emplacement deux fois » qui vise seul le contrôle du nombre de balises, un autre le seul nombre d'emplacements (15-1).
- [ ] Note « Écart constaté, hors ticket » du ticket 11 dans `architecture.md` : ajouter « corrigé au ticket 15 » (15-1).
- [ ] `\s*` du motif : limiter à des espaces (` ?`), par sobriété (15-1, sans risque).
- [ ] Cas de refus d'une balise du nonce sans `>` final (15-security-1).
- [ ] `architecture.md` ligne 94 (« Interfaces ») : balise « avec ou sans ` /` final » (15-security-1).

## Sécurité finale (priorité : avant le critère 36 en production)
- [x] **[auth]** `App.tsx` : `DELETE /api/session` en échec hors 401 → afficher l'erreur et rester connecté (déjà listé en 02 ; recommandé avant le critère 36).
- [x] **[auth]** `firebase.ts` : `signOut` dans un `finally` autour de `getIdToken` (déjà listé en 03).
- [x] **[auth]** `SignInPage.tsx` : adresse remplacée par `/connexion` après chaque tentative par lien (déjà listé en 03).
- [ ] `.dockerignore` : `**/.env*` (final-security).

## Pare-feu de sortie (final-security de `pare-feu-sortie`, après acceptation)
- [ ] **[tooling]** E6 : prouver l'isolation de la passerelle de `interne` par une sonde (la passerelle, `.1` du sous-réseau, ne répond sur aucun port) dans le mode `deploy`, ou par un contrôle `docker version` ≥ 28 dans `scripts/server-deploy.sh`. Aujourd'hui seul le contrat Compose le prouve (`tests/test_deploy.py`). Petit ticket `tooling` recommandé (final-security).
- [ ] **[cost]** `app/egress/proxy.py` : les connexions refusées au-delà de 64 en attente ne sont pas comptées ; chacune garde une tâche et lit jusqu'à 64 Kio pendant 0,5 s. À corriger avec le point suivant : fermer aussitôt, sans lecture au-delà du plafond (07-1, 07-2, 07-security-1, final-security).
- [ ] **[cost]** `app/egress/proxy.py` : au délai de 5 s, `asyncio.wait_for` cesse d'attendre mais `getaddrinfo` continue dans son fil de l'exécuteur par défaut ; une rafale de noms lents peut le remplir et retarder les résolutions légitimes (disponibilité seulement). Utiliser un exécuteur de résolution dédié, de taille fixe (07-security-1, final-security).
- [ ] **[hardening]** `scripts/server-deploy.sh` : les sondes du déploiement tournent dans le conteneur `agent`, qui exécute du contenu non fiable ; leur verdict est auto-déclaré. Les lancer dans un conteneur jetable sur le réseau `interne` (04-security-1, final-security).
- [ ] **[hardening]** `.github/workflows/ci.yml` : actions (`actions/checkout@v4`, comme le job `check`) épinglées par empreinte de commit, pas par étiquette (05-security-1, final-security).
