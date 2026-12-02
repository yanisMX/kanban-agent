# Spec: interface web du Kanban (étape 5b)

Status: approved

Source : `docs/features/kanban-etape-5-interface/decisions.md` (Q0 à Q17), maquette retenue `prototype/interface/maquette-v5.html`, contrat de l'API livré par `comptes` (`docs/features/comptes/spec.md`, « Contrat de l'API »).

## Problem Statement

Le serveur sait maintenant gérer des comptes, des sessions et des cartes isolées par propriétaire. Mais personne ne peut s'en servir sans terminal : l'élève passe par Claude Code et le MCP, et un proche invité n'a aucun moyen d'ouvrir une session. La route `/` répond 404. Pour inviter des proches, et pour un usage quotidien depuis un téléphone, il faut une interface web.

## Solution

Une application web d'une page (React, TypeScript, Vite), servie par le même service que l'API, sur la même origine. L'utilisateur se connecte par Firebase (lien envoyé par e-mail ou Google). Le serveur ouvre alors sa propre session (cookie `__Host-session`). L'utilisateur voit ses cartes sur un tableau sombre à 4 colonnes, les crée et les suit dans un tiroir. Il répond au tri, valide ou rejette un livrable et télécharge le livrable. L'administrateur invite et gère les comptes et les plafonds dans une page « Administration ». Le tableau se relit toutes les 5 s quand l'onglet est visible. Les cartes s'animent quand elles changent de colonne et quand un agent travaille. Les animations se coupent sous `prefers-reduced-motion`. L'interface marche sur mobile. Le serveur reste l'autorité : l'interface guide, l'API tranche.

## User Stories

### Connexion

1. En tant que visiteur sans session, je veux voir une page de connexion, afin de savoir comment entrer.
2. En tant que personne invitée, je veux recevoir un lien de connexion par e-mail, afin d'entrer sans mot de passe.
3. En tant que personne invitée, je veux me connecter avec Google, afin d'entrer en un clic.
4. En tant que personne invitée, je veux revenir sur l'application par le lien de l'e-mail, même dans un autre onglet, afin de finir ma connexion.
5. En tant que personne non invitée, je veux un message clair « accès sur invitation », afin de comprendre pourquoi je n'entre pas.
6. En tant qu'utilisateur, je veux rester connecté entre deux visites, dans les limites de la session (7 jours d'inactivité, 30 jours au plus), afin de ne pas me reconnecter à chaque fois.
7. En tant qu'utilisateur, je veux me déconnecter, afin de fermer ma session sur un appareil partagé.
8. En tant qu'utilisateur dont la session a expiré, je veux revenir à la page de connexion avec un message, afin de ne pas voir un tableau figé.

### Tableau

9. En tant qu'utilisateur, je veux voir mes cartes en 4 colonnes (À faire, En cours, En revue, Terminé), afin de voir l'état de mon travail d'un coup d'œil.
10. En tant qu'utilisateur, je veux voir les cartes « Précisions demandées » dans « À faire », sous une sous-section à part, afin de repérer les questions du tri.
11. En tant qu'utilisateur, je veux voir sur chaque carte son titre, son type, son format et une pastille d'état (question du tri, prêt à valider, échec), afin de savoir quoi faire.
12. En tant qu'utilisateur, je veux voir le compteur de chaque colonne, afin de mesurer ma charge.
13. En tant qu'utilisateur, je veux que le tableau se mette à jour seul pendant que l'onglet est visible, afin de suivre les agents sans recharger.
14. En tant qu'utilisateur, je veux qu'aucune requête ne parte quand l'onglet est caché, afin de ne pas charger le serveur pour rien.
15. En tant qu'utilisateur, je veux voir une carte glisser vers sa nouvelle colonne quand son statut change, afin de comprendre ce qui a bougé.
16. En tant qu'utilisateur, je veux voir qu'un agent travaille sur une carte (bordure lumineuse, barre de progression indéterminée, phase « tri » ou « travail »), afin de savoir que la tâche avance.
17. En tant qu'utilisateur sensible au mouvement, je veux qu'aucune animation ne joue quand mon système demande moins de mouvement, afin d'utiliser l'outil sans gêne.
18. En tant qu'utilisateur, je veux voir ma dépense du jour et mon plafond dans la barre du haut, afin de savoir ce qu'il me reste.
19. En tant qu'utilisateur, je veux voir quand ma source de facturation est en pause et jusqu'à quand, afin de comprendre pourquoi mes cartes attendent.
20. En tant qu'utilisateur, je veux un état vide qui explique comment créer une première carte, afin de démarrer sans aide.

### Détail d'une carte

21. En tant qu'utilisateur, je veux ouvrir une carte dans un tiroir à droite, sans quitter le tableau, afin de garder le contexte.
22. En tant qu'utilisateur, je veux lire la description de la carte sous son titre, afin de me rappeler la demande.
23. En tant qu'utilisateur, je veux voir le fil des commentaires comme une conversation (moi à droite, les agents à gauche, avec leur rôle), afin de suivre l'échange.
24. En tant qu'utilisateur, je veux voir les exécutions et le coût total, repliés sous le fil, afin de contrôler la dépense sans encombrer.
25. En tant qu'utilisateur, je veux que le tiroir ouvert se relise au même rythme que le tableau, afin de voir arriver la réponse d'un agent.
26. En tant qu'utilisateur, je veux fermer le tiroir avec Échap ou un bouton, et que le focus revienne sur la carte, afin de naviguer au clavier.
27. En tant qu'utilisateur, je veux ne pas voir les champs facultatifs vides, afin d'avoir un détail lisible.

### Actions sur une carte

28. En tant qu'utilisateur, je veux répondre à une question du tri depuis le tiroir puis relancer la carte, afin de débloquer la tâche.
29. En tant qu'utilisateur, je veux valider un livrable en revue (« Terminé »), afin de clore la tâche.
30. En tant qu'utilisateur, je veux rejeter un livrable en revue avec un commentaire, afin de demander une correction.
31. En tant qu'utilisateur, je veux télécharger le livrable d'une carte, afin de le lire dans son format (md, pdf, docx).
32. En tant qu'utilisateur, je veux lancer une carte « À faire » (« En cours »), afin de démarrer l'agent.
33. En tant qu'utilisateur, je veux annuler une carte en cours (retour « À faire »), afin d'arrêter une tâche lancée par erreur.
34. En tant qu'utilisateur, je veux acquitter un échec, afin de relancer la carte ou la laisser.
35. En tant qu'utilisateur, je veux modifier une carte « À faire » (titre, description, paramètres, budget), afin de corriger ma demande avant le lancement.
36. En tant qu'utilisateur, je veux supprimer une carte après une confirmation, afin de faire le ménage sans erreur de clic.
37. En tant qu'utilisateur, je veux ne voir que les actions permises par l'état de la carte, afin de ne pas tenter un déplacement interdit.
38. En tant qu'utilisateur, je veux un message clair quand le serveur refuse une action (409, 422), afin de comprendre et corriger.

### Création d'une carte

39. En tant qu'utilisateur, je veux créer une carte dans le même tiroir, afin de ne pas changer de page.
40. En tant qu'utilisateur, je veux voir les champs obligatoires (titre, description, type, format) marqués et annoncés en tête, afin de savoir quoi remplir.
41. En tant qu'utilisateur, je veux choisir moi-même le type et le format (aucune valeur par défaut), afin que l'outil ne devine pas à ma place.
42. En tant qu'utilisateur, je veux préciser, si je le souhaite, le sujet, l'objectif, le public, la profondeur et un budget, afin d'affiner la demande.
43. En tant qu'utilisateur, je veux un message sous chaque champ en erreur et un résumé, lus par un lecteur d'écran, afin de corriger vite.
44. En tant qu'utilisateur, je veux voir ma nouvelle carte apparaître dans « À faire », mise en évidence un instant, afin de la retrouver.
45. En tant qu'utilisateur, je veux que les listes et les bornes du formulaire viennent du serveur (`GET /api/meta`), afin que l'interface ne diverge jamais du modèle.

### Administration

46. En tant qu'administrateur, je veux une page « Administration » que les membres ne voient pas, afin de gérer le cercle.
47. En tant qu'administrateur, je veux inviter une adresse e-mail, afin d'ouvrir l'accès à un proche.
48. En tant qu'administrateur, je veux voir et retirer les invitations non consommées, afin de corriger une erreur.
49. En tant qu'administrateur, je veux voir les comptes, leur rôle, leur statut, leur dépense du jour et leur plafond, afin de surveiller l'usage.
50. En tant qu'administrateur, je veux désactiver ou réactiver un compte, afin d'exclure quelqu'un sans redéployer.
51. En tant qu'administrateur, je veux changer le plafond quotidien d'un compte et celui de la clé API, afin de borner la dépense.

### Mobile et accessibilité

52. En tant qu'utilisateur sur téléphone, je veux voir les colonnes empilées de haut en bas, afin de lire tout le tableau d'un seul défilement vertical. (Modifié le 2026-12-02 à la demande de l'élève : remplace le défilement horizontal avec aimantation.)
53. En tant qu'utilisateur sur téléphone, je veux des tiroirs en plein écran, afin de lire et d'écrire confortablement.
54. En tant qu'utilisateur sur téléphone, je veux une barre du haut sur une ligne et un menu « Compte » (☰) avec mon adresse, Tableau, Administration et Déconnexion, afin d'accéder à tout.
55. En tant qu'utilisateur au clavier, je veux atteindre chaque action, avec un focus visible et piégé dans le tiroir ouvert, afin d'utiliser l'outil sans souris.
56. En tant qu'utilisateur de lecteur d'écran, je veux des libellés, des rôles et des annonces pour les changements d'état, afin de suivre le tableau.

### Sécurité et exploitation

57. En tant qu'élève, je veux une CSP stricte sur l'application (aucun script en ligne, sources limitées à la même origine et à Firebase), afin de limiter l'effet d'une faille XSS.
58. En tant qu'élève, je veux qu'aucun texte venu d'un agent ou d'un utilisateur ne soit interprété comme du HTML, afin qu'un commentaire hostile ne s'exécute pas.
59. En tant qu'élève, je veux que le jeton Firebase ne serve qu'à ouvrir la session et ne soit jamais stocké par l'application, afin que seul le cookie `HttpOnly` porte l'accès.
60. En tant qu'élève, je veux que l'application soit construite dans l'image Docker et déployée par le pipeline, afin de n'avoir qu'un service à opérer.
61. En tant qu'élève, je veux que `make check` et la CI vérifient aussi le front (types, lint, tests, build), afin qu'un front cassé ne parte pas en production.

## Acceptance Criteria

### Service de l'application

1. `GET /` et tout `GET` d'un chemin hors `/api`, `/mcp`, `/health`, `/cards/` et des fichiers construits renvoient `index.html` (200, `text/html`). Un autre verbe sur ces chemins répond comme aujourd'hui (404). (1, 60)
2. Les fichiers construits (`/assets/...`) sont servis avec leur type et un cache long ; `index.html` est servi en `no-cache`. Un chemin qui sort du dossier construit (`..`, lien) répond 404. (60)
3. Chaque réponse HTML porte une CSP sans `unsafe-inline` ni `unsafe-eval` pour les scripts, limitée à `'self'` et aux domaines nécessaires à Firebase Authentication, avec `frame-ancestors 'none'`, plus `X-Content-Type-Options: nosniff` et `Referrer-Policy: same-origin`. (57)
4. `GET /app-config.json` renvoie sans session la configuration publique de Firebase (`apiKey`, `authDomain`, `projectId`), lue dans l'environnement, et rien d'autre. Sans `FIREBASE_API_KEY`, le serveur refuse de démarrer. (2, 3)
5. Les routes existantes (`/api`, `/mcp`, `/health`, `/cards/{id}/deliverable`) répondent exactement comme avant la fonctionnalité. (60)

### Connexion

6. Sans session (`GET /api/me` en 401), l'application affiche la page de connexion. Elle n'affiche jamais le tableau, même un instant. (1, 8)
7. La connexion par lien e-mail envoie le lien par Firebase, puis, au retour sur l'application, termine la connexion et appelle `POST /api/session` avec le jeton d'identité. Si l'adresse n'est plus connue de l'onglet, l'application la redemande. (2, 4)
8. La connexion Google appelle `POST /api/session` avec le jeton d'identité, puis affiche le tableau. (3)
9. Un refus `403 access_denied` affiche « Accès sur invitation » et laisse l'utilisateur sur la page de connexion. Une erreur 503 affiche un message « service d'identité indisponible, réessayez ». (5)
10. Après `POST /api/session`, l'application déconnecte le SDK de Firebase. Aucun jeton Firebase ni identifiant de session ne reste dans `localStorage`, `sessionStorage`, IndexedDB ou un cookie lisible par JavaScript. (59)
11. « Se déconnecter » appelle `DELETE /api/session` et revient à la page de connexion. Toute réponse 401 d'une route `/api` pendant l'usage ramène à la page de connexion avec le message « session expirée ». (7, 8)

### Tableau

12. Le tableau affiche 4 colonnes. Les cartes `needs_info` sont dans « À faire », sous « Précisions demandées », affichée seulement si elle n'est pas vide. Le compteur de « À faire » compte les deux. (9, 10, 12)
13. Chaque carte affiche titre, type, format, et la pastille de son état : question du tri (`needs_info`), prêt à valider (`in_review`), échec (`failed`). (11)
14. Onglet visible : `GET /api/cards` part toutes les 5 s. Onglet caché : aucune requête. Au retour de l'onglet, une lecture part aussitôt. (13, 14)
15. Une carte dont le statut change entre deux lectures glisse vers sa nouvelle colonne. Une carte avec `stage` (tri ou travail) affiche l'indicateur « agent au travail » et sa phase. Sous `prefers-reduced-motion: reduce`, aucune animation ni transition ne joue : la carte change de place directement. (15, 16, 17)
16. La barre du haut affiche la dépense du jour et le plafond (`GET /api/schedule`), et la fin de la pause si `paused_until` est présent. (18, 19)
17. Sans carte, le tableau affiche un état vide avec le bouton « Nouvelle carte ». (20)

### Détail et actions

18. Un clic sur une carte ouvre le tiroir avec titre, description, paramètres remplis (les champs vides sont absents), fil en conversation (auteur `user` à droite, agents à gauche avec leur rôle), exécutions et coût total repliés. Le détail se relit toutes les 5 s quand l'onglet est visible. (21, 22, 23, 24, 25, 27)
19. Échap ou le bouton « Fermer » ferme le tiroir et rend le focus à la carte. Le focus reste dans le tiroir tant qu'il est ouvert. (26, 55)
20. Les boutons d'action affichés sont exactement les transitions permises par `GET /api/meta` pour le statut de la carte, moins les transitions réservées à l'agent (`in_progress → needs_info`, `in_progress → in_review`), plus « Annuler » quand une exécution tourne et « Supprimer » (décision du 2026-11-30, question 1 de l'architecture). Chaque action appelle la route du contrat (`move`, `comments`, `PATCH`, `DELETE`) et le tableau se relit ensuite. (28 à 37)
21. Répondre au tri envoie le commentaire puis le déplacement vers « En cours ». Rejeter en revue exige un commentaire non vide avant le déplacement. (28, 30)
22. « Télécharger » appelle `GET /api/cards/{id}/deliverable` et enregistre le fichier sous le nom donné par le serveur. Le bouton n'apparaît que pour une carte « En revue » ou « Terminé » ; une réponse 404 affiche « aucun livrable pour cette carte ». (31)
23. « Supprimer » demande une confirmation. Annuler n'envoie aucune requête ; confirmer appelle `DELETE /api/cards/{id}`, ferme le tiroir et retire la carte. (36)
24. Un refus du serveur (409, 422, 404) affiche son `detail` dans le tiroir, sans fermer le tiroir ni perdre le texte saisi. (38)

### Création

25. « Nouvelle carte » ouvre le tiroir de création. Titre, description, type et format sont marqués obligatoires. Type et format partent sur « Choisir… ». Les listes et bornes viennent de `GET /api/meta`. (39, 40, 41, 45)
26. Soumettre un formulaire incomplet n'envoie aucune requête et affiche un message sous chaque champ manquant (`aria-invalid`, `aria-describedby`) et un résumé (`role="alert"`). Une erreur 422 du serveur s'affiche de la même façon. (43)
27. Une création réussie appelle `POST /api/cards` avec les seuls champs remplis, ferme le tiroir, et la carte apparaît dans « À faire », mise en évidence un instant. (42, 44)

### Administration

28. Le lien « Administration » n'apparaît que pour le rôle `admin` (`GET /api/me`). Un `member` qui ouvre l'adresse de la page voit « page introuvable », sans appel à `/api/admin`. (46)
29. La page liste les comptes (adresse, rôle, statut, dépense du jour, plafond) et les invitations. Elle permet d'inviter, de retirer une invitation, de désactiver ou réactiver un compte et de changer un plafond, par les routes `/api/admin`. Un refus du serveur s'affiche avec son `detail`. (47 à 51)

### Texte, mobile, accessibilité

30. Un titre, une description ou un commentaire qui contient `<img src=x onerror=...>` ou `<script>` s'affiche comme du texte, sans exécution ni élément HTML créé. Le code du front ne contient aucun `dangerouslySetInnerHTML` (règle ESLint qui échoue). (58)
31. Sous 900 px de large : colonnes à 86 % de la largeur avec aimantation, tiroirs en plein écran, barre du haut sur une ligne, menu « Compte » (☰) avec adresse, Tableau, Administration (admin seulement) et Déconnexion. Aucun débordement horizontal de la page à 390 px. (52, 53, 54)
32. Chaque action se fait au clavier, avec un focus visible. Les boutons d'icône ont un nom accessible. Un changement de statut d'une carte est annoncé par une région `aria-live` polie. (55, 56)

### Outillage et production

33. `make check` lance aussi la vérification des types, le lint, les tests et le build du front. Chacune de ces étapes fait échouer `make check` si elle échoue. La CI fait de même. (61)
34. Le build du front affiche la taille du paquet principal, sous 200 Ko compressé (gzip) ; `make check` échoue au-delà. Sur le tableau avec 30 cartes, le décalage de mise en page cumulé (CLS) reste sous 0,1, mesuré par la capture du bout en bout. (61)
35. L'image Docker construit le front dans une étape séparée (Node épinglé), puis ne copie que les fichiers construits. L'image finale ne contient ni Node ni `node_modules`. (60)
36. **Production** : après déploiement par le pipeline, `/` affiche la page de connexion en HTTPS, la CSP est présente, l'élève se connecte par lien e-mail et par Google, voit ses cartes 1 à 3, crée une carte, la suit jusqu'à « En revue », télécharge le livrable et la passe « Terminé ». Sur un téléphone, les colonnes s'empilent de haut en bas.

## Implementation Decisions

### Front

- **Pile** : React et TypeScript strict, build Vite en fichiers statiques. Composants shadcn/ui (Radix UI + Tailwind) copiés dans le dépôt. 21st.dev en appoint seulement, relu comme notre code (Q0, Q13).
- **Animation** : Motion (ex-Framer Motion), pour le glissement FLIP entre deux lectures (`layout`) et l'indicateur « agent au travail ». `MotionConfig reducedMotion="user"` coupe tout sous `prefers-reduced-motion`.
- **Client de l'API** : un seul module parle à `/api`. Il fait des requêtes `fetch` de même origine, avec `credentials: "same-origin"`. Il traduit les erreurs `{ error, detail }` en un type d'erreur unique et signale tout 401 à l'application. C'est la seam des tests du front.
- **Identité** : un adaptateur isole le SDK de Firebase (lien e-mail, Google, sortie). Il rend un jeton d'identité, puis se déconnecte de Firebase. La persistance de Firebase est en mémoire : rien n'est écrit dans le stockage du navigateur. L'adresse saisie pour le lien e-mail est gardée dans `sessionStorage` le temps du retour, puis effacée (exception documentée, ce n'est pas un secret). Ses tests passent par un faux adaptateur.
- **Données** : le tableau et le détail se relisent toutes les 5 s, seulement quand `document.visibilityState` vaut `visible` (Q4). Aucune bibliothèque de cache n'est imposée ; l'architecte choisit (TanStack Query ou un petit hook).
- **Routage** : 3 vues : connexion, tableau (avec tiroir), administration. L'adresse reflète la carte ouverte (`/cartes/{id}`) pour garder un lien direct. Le routage est côté client, et le serveur sert `index.html` sur ces chemins.
- **Texte** : tout texte venu du serveur passe par le rendu échappé de JSX. Pas de rendu Markdown du fil ni du livrable dans l'interface (le livrable se télécharge). Une règle ESLint interdit `dangerouslySetInnerHTML`.
- **Thème** : sombre seulement, comme la maquette v5. Mobile sous 900 px (Q16, Q17).

### Serveur

- **Service des fichiers construits** : `create_app` sert le dossier construit (chemin lu dans l'environnement, avec un défaut dans l'image). Retour sur `index.html` pour un `GET` hors des préfixes réservés. Aucun nouveau chemin ne capte `/api`, `/mcp`, `/health` ni `/cards/`.
- **En-têtes** : un intergiciel pose la CSP et les en-têtes de sécurité sur les réponses de l'application. La CSP autorise `'self'` et les domaines exigés par Firebase Authentication (`connect-src` vers les API d'identité de Google, `frame-src` vers le domaine d'authentification du projet, `script-src` pour la connexion Google). Les valeurs exactes sont figées à l'architecture, puis vérifiées en production (critère 36).
- **Configuration publique** : `GET /app-config.json`, sans session. Elle renvoie `apiKey`, `authDomain` (défaut `<FIREBASE_PROJECT_ID>.firebaseapp.com`) et `projectId`. La clé de l'API Firebase n'est pas un secret : elle identifie le projet, et les règles de Firebase la protègent. Elle vient d'une **variable** GitHub `FIREBASE_API_KEY`, ajoutée à `.env.example` et au workflow de déploiement. Ce choix évite de lier l'image à un projet au moment du build.
- **Aucune route métier nouvelle** : l'interface n'utilise que le contrat de `comptes`. Une route qui manque au front est un écart à signaler, pas une route à ajouter en douce.

### Outillage et image

- **Ticket 00 `Kind: tooling`** : `package.json` avec dépendances épinglées et fichier de verrouillage ; `make check` étendu (`tsc --noEmit`, ESLint, Vitest, `vite build`) ; CI étendue (Node épinglé) ; Dockerfile en plusieurs étapes ; `node_modules` et le dossier construit exclus de gitleaks et de Git.
- **Gardes de l'usine** : le garde rouge/vert de l'usine ne lit que les résultats de pytest. Voir « Further Notes », question 1.
- **Skill `frontend` de l'usine** : le développeur et le relecteur le lisent pour chaque ticket du front (tests par rôle, sécurité, accessibilité, budgets de performance).

## Testing Decisions

- **Ce qui fait un bon test ici** : un test pilote l'interface comme un utilisateur (rôles, libellés, clavier), à travers la seam, et vérifie ce qu'il voit ou les requêtes envoyées. Jamais l'état interne d'un composant.
- **Seam 1, serveur** : `create_app` avec `TestClient` (comme `comptes`). Il couvre le service de `index.html` et des fichiers construits, les en-têtes et la CSP, `/app-config.json`, et la non-régression des routes existantes. Le test utilise un faux dossier construit.
- **Seam 2, front** : l'application entière rendue par Vitest + Testing Library, avec un **faux client HTTP** (réponses du contrat de `comptes`) et un **faux adaptateur d'identité**. Le temps (rafraîchissement de 5 s), `document.visibilityState` et `prefers-reduced-motion` sont simulés. Une seule seam couvre la connexion, le tableau, le détail, les actions, la création et l'administration.
- **Seam 3, bout en bout (léger)** : `capture.mjs` (Playwright sans fenêtre, bureau 1440 × 900 et iPhone 13) sur le serveur réel lancé en local avec un faux vérificateur. Il signale les erreurs JavaScript, la CSP violée et les débordements horizontaux (critères 3, 31). Il est lancé à l'intégration, pas dans `make check`.
- **Prior art** : `tests/test_api_*.py` et `tests/api_fakes.py` (seam `create_app`, faux vérificateur) ; `prototype/interface/capture.mjs`.

## Out of Scope

- Thème clair, choix de la langue (français seulement).
- Connexion Apple (programme payant ; possible plus tard sans changement chez nous).
- Rendu Markdown ou aperçu du livrable dans l'interface.
- Glisser-déposer des cartes entre colonnes (les déplacements passent par les boutons d'action).
- Notifications (e-mail, push), mode hors ligne, application installable (PWA).
- Jetons MCP personnels générés dans l'interface.
- Flux en direct (SSE) ; le rafraîchissement de 5 s suffit (Q4).
- Les mineurs reportés de `comptes` (`docs/features/comptes/durcissement-reporte.md`) et le pare-feu de sortie (ticket tooling séparé, avant d'inviter un proche).

## Further Notes

Questions ouvertes, avec la réponse recommandée :

1. **Gardes de l'usine et tests TypeScript.** Tranchée le 2026-11-30 (A) : le ticket 41 de l'usine (garde multi-outils, rapport JSON de Vitest lu à côté de pytest) se fait avant le premier ticket du front. Les tickets du front gardent la discipline rouge/vert vérifiée.
2. **Configuration de Firebase.** Tranchée le 2026-11-30 (A) : `GET /app-config.json` à l'exécution, lue dans l'environnement ; nouvelle variable GitHub `FIREBASE_API_KEY`. L'image reste indépendante du projet.
3. **Bibliothèque d'animation.** Tranchée le 2026-11-30 (A) : Motion, avec `reducedMotion="user"`.
4. **Domaine autorisé et lien e-mail.** Le lien de connexion revient sur `https://<DOMAIN>/connexion`. Ce domaine est déjà autorisé dans la console Firebase (fait le 2026-11-30).
