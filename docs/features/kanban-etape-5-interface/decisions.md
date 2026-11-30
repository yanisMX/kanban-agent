# Étape 5 du Kanban : interface web — décisions du questionnement

Notes de travail, prises au fil du questionnement commencé le 2026-11-21. Elles servent de source à `spec.md`. Point de départ : le brouillon de contrat d'API rédigé par la session de l'étape 4 (notes personnelles de l'élève, `contrat-api-etape-5.md`).

## Q0 — Technologie du front → React + TypeScript, build Vite

SPA construite par Vite en fichiers statiques, copiés dans l'image par un build Docker multi-étapes et servis par le même service, sur la même origine que `/api`. Pas de Next.js.

Pourquoi : ni SSR ni SEO utiles (application privée, mono-utilisateur) ; un seul runtime en production et une seule source de vérité métier (le cœur Python) ; même origine → pas de CORS. Un build Vite ne produit aucun script inline : la CSP reste stricte. JSX échappe le texte par défaut ; `dangerouslySetInnerHTML` sera interdit par une règle ESLint.

Conséquence : ticket 00 `Kind: tooling` pour étendre `make check` (`tsc --noEmit`, ESLint, Vitest, build) et décider comment les gardes rouge/vert de l'usine traitent les fichiers `.ts`/`.tsx`. Le front passe par l'usine.

## Q1 — Où vit la session du navigateur → B, table `sessions` en SQLite

Une page de connexion échange le jeton `user` contre un identifiant de session aléatoire, posé dans un cookie `HttpOnly`, `Secure`, `SameSite=Strict`. La session vit dans une table `sessions` de la base du Kanban ; contrôle de l'`Origin` sur toute écriture.

Pourquoi : révocation session par session (couper une session volée sans tout invalider), expiration contrôlée côté serveur, coût négligeable (la base existe). Écartés : cookie signé sans état (révocation seulement par rotation de la clé, qui coupe tout) ; jeton Bearer en `localStorage` (volé par la moindre faille XSS).

## Q3 — Durée de vie → B, inactivité 7 jours + plafond 30 jours

Une session expire après 7 jours sans usage, et dans tous les cas 30 jours après la connexion. `last_seen_at` n'est réécrit que si la valeur en base date de plus d'une heure (le polling ne provoque pas une écriture toutes les quelques secondes). « Se déconnecter » supprime la ligne et le cookie. Session expirée ou inconnue → 401.

Pourquoi : le plafond borne la durée de vie d'un cookie volé même s'il sert sans arrêt ; l'inactivité ferme l'onglet oublié ; une session trop courte pousserait à garder le jeton dans un endroit peu sûr. Écartée : durée fixe seule.

## Q2 — Stockage de l'identifiant → B, empreinte SHA-256 seulement

Identifiant de 32 octets aléatoires (`secrets.token_urlsafe(32)`) dans le cookie ; la table ne garde que `sha256(identifiant)`. Chaque requête hache le cookie reçu et cherche l'empreinte.

Pourquoi : l'identifiant vaut un mot de passe ; une base lue (sauvegarde déchiffrée, copie oubliée, faille de lecture de fichier) ne doit ouvrir aucune session. SHA-256 suffit : bcrypt/Argon2 protègent les secrets faibles choisis par des humains, pas un aléa de 256 bits ; un hachage rapide ne ralentit pas chaque requête. Écarté : identifiant en clair.

## Q4 — Mise à jour en direct → A, rafraîchissement périodique

Le front rappelle `GET /api/cards` toutes les 5 s quand l'onglet est visible (API Page Visibility), jamais quand il est caché ; la carte ouverte relit aussi son détail au même rythme.

Pourquoi : serveur sans état, aucun bus d'événements à ajouter au cœur, aucune connexion longue derrière Caddy ; même chemin testé (session puis lecture du cœur) pour chaque requête ; coût négligeable pour un seul utilisateur ; 5 s de retard sans importance pour des tâches d'une minute. Même logique que la réconciliation de l'étape 3 (level-triggered : on relit l'état au lieu de réagir à des événements). Écarté : flux SSE (bus d'événements, reconnexion, expiration de session en cours de flux). Un passage au SSE plus tard ne changerait pas le contrat : `GET /api/cards` reste la source de vérité.

## Q5 — Suppression d'une carte → C, suppression logique

`DELETE /api/cards/{id}` pose `deleted_at` sur la carte (migration : une colonne). La carte disparaît de partout : `list_cards`, `get_card` (introuvable), MCP compris. Ses exécutions restent intactes ; son dossier (fichiers de l'agent, livrable) est effacé du disque. Refusée pendant une exécution (carte verrouillée) ; réservée à `user` ; jamais exposée en MCP ; le front demande confirmation. Pas de corbeille dans l'interface.

Pourquoi : les coûts des exécutions alimentent le plafond quotidien ; une suppression physique les effacerait et remettrait le plafond à zéro (contournement en un clic). Aucune contrainte de clé étrangère relâchée. Écartées : suppression physique de tout (A, faille du plafond) ; suppression physique de la carte avec exécutions gardées (B, clé étrangère nullable et migration plus lourde).

## Q6 — Authentification du navigateur → OAuth GitHub, puis nos sessions serveur (**remplacée par Q6 bis**)

L'élève demande une authentification fiable (OAuth ou JWT) et annonce un usage multi-utilisateur à terme. Flux *authorization code* de GitHub avec `state` et PKCE ; au retour, le serveur lit l'identifiant **numérique** du compte GitHub (jamais le nom, qui peut changer) et n'ouvre de session que pour un compte admis. La session est celle de Q1 à Q3 (table, cookie `HttpOnly`, empreinte SHA-256, 7 j / 30 j). Le jeton `KANBAN_TOKEN_USER` ne sert plus qu'à `/mcp` et au livrable en Bearer ; il ne transite plus jamais par le navigateur. Une « OAuth App » GitHub est nécessaire (identifiant et secret dans les secrets du dépôt).

Pourquoi : second facteur hérité de GitHub, aucun secret tapé dans le navigateur, accès web séparé du jeton MCP. Écarté : JWT comme session (format sans état, non révocable avant expiration, l'argument de Q1). Le `id_token`/l'appel à l'API GitHub ne sert qu'au moment de la connexion.

## Q6 bis — Qui gère l'identité → A, Firebase Authentication derrière un adaptateur

L'élève veut plusieurs moyens de connexion (adresse e-mail, Apple, Google…), pas GitHub seul, et vise le multi-utilisateur. Un fournisseur d'identité géré fait le courtage : Firebase Authentication. Au départ : e-mail par lien magique et Google ; Apple plus tard (programme développeur Apple payant), sans changement chez nous. Le front utilise le SDK de Firebase ; il envoie le jeton d'identité à `POST /api/session` ; le serveur en vérifie la signature, l'émetteur, l'audience et l'expiration (clés publiques de Google), lit l'identifiant stable (`uid`) et l'adresse vérifiée, puis ouvre **sa** session (Q1 à Q3 inchangées : table, cookie `HttpOnly`, empreinte SHA-256, 7 j / 30 j). Le jeton Firebase ne sert qu'une fois, à la connexion. Firebase est isolé derrière un adaptateur : le cœur ne connaît qu'un « utilisateur vérifié ».

Pourquoi : chaque moyen de connexion a ses pièges (particularités d'Apple, envoi d'e-mails, liaison des comptes) ; un courtier spécialisé les gère, avec le second facteur. Écartés : serveur d'identité auto-hébergé (Keycloak, Authentik, Zitadel : un service lourd de plus à opérer sur une petite machine) ; tout faire soi-même (surface d'attaque). Q6 (OAuth GitHub direct) est remplacée. Tarifs et quotas de Firebase à vérifier avant la spec définitive.

## Q7 — Qui peut entrer → A, cercle fermé sur invitation, administré par l'élève

L'élève veut ouvrir le service aux personnes qu'il connaît, et à elles seules. Authentification déléguée (Firebase prouve qui est la personne), **autorisation chez nous** (le serveur décide si elle entre, à chaque ouverture de session).

- Tables `users` (`uid` Firebase, adresse vérifiée, rôle `admin` | `member`, statut `active` | `disabled`, dates) et `invitations` (adresse, date, invitée par, consommée le).
- Une invitation est consommée à la première connexion dont l'**adresse vérifiée** correspond ; le compte est alors lié à l'`uid`, qui fait foi ensuite. Sans invitation : refus (« accès sur invitation »), aucune session, aucune ligne créée.
- Désactiver un compte supprime aussitôt toutes ses sessions (raison du choix des sessions en base, Q1).
- L'élève est `admin` (posé par la migration) ; une page « Administration » réservée à ce rôle : inviter, lister, désactiver.
- Un propriétaire par carte (`owner_id`) ; isolation testée : la carte d'un autre répond 404 (ne pas révéler qu'elle existe). Les cartes existantes sont rattachées au compte de l'élève par la migration.
- Défense en profondeur : inscriptions publiques fermées côté Firebase si possible, sans s'y fier.

Pourquoi : un inconnu qui crée un compte Firebase ne doit rien pouvoir dépenser ni lire. Inviter ou exclure sans redéployer, avec un historique. Écartée : liste d'adresses dans une variable GitHub (déploiement à chaque changement, pas d'historique).

À trancher ensuite : le coût (le jeton d'abonnement est réservé à l'usage personnel de l'élève → clé API facturée et plafond par personne avant d'admettre un proche).

## Q8 — Qui paie les agents → B, l'élève paie ; deux sources selon le propriétaire de la carte

Pour l'instant, l'élève paie les cartes de ses proches (la clé de chacun pourra venir plus tard).
- Cartes de l'élève (`admin`) : jeton d'abonnement (`CLAUDE_CODE_OAUTH_TOKEN`), son usage personnel.
- Cartes des proches (`member`) : clé API (`ANTHROPIC_API_KEY`), facturée à l'élève.
- L'adaptateur SDK choisit la source à chaque exécution d'après le rôle du propriétaire de la carte ; règle testée (une carte d'un proche ne part jamais avec le jeton d'abonnement, et inversement).
- Plafond quotidien **par personne** (valeur par défaut à fixer dans la spec, réglable par l'élève dans l'administration), en plus du plafond global existant ; limite mensuelle à poser dans la console Anthropic (filet ultime, leçon de l'incident de novembre). `GET /api/schedule` devient par utilisateur : dépense du jour et plafond de la personne connectée.

Pourquoi : ne pas payer deux fois l'usage personnel de l'élève, déjà couvert par l'abonnement ; respecter l'usage personnel du jeton d'abonnement ; borner chaque proche. Écartées : une clé API pour tout le monde (A, l'usage de l'élève payé deux fois) ; chacun sa clé (C, secrets tiers à stocker sur le serveur, comptes Anthropic pour les proches).

## Q9 — Accès MCP → A, réservé à l'élève, rattaché à son compte

`KANBAN_TOKEN_USER` est rattaché au compte `admin` de l'élève : par `/mcp`, il ne voit et ne crée que ses propres cartes, avec la même isolation que le web. Les proches n'utilisent que le web. L'administrateur gère des **comptes**, jamais le contenu des autres : il ne voit pas les cartes de ses proches, ni par MCP ni par le web (moindre privilège).

Pourquoi : changement minime, la configuration Claude Code du Mac continue de marcher. Reporté : jetons MCP personnels (générés dans l'interface, stockés par empreinte, révocables), possibles plus tard sans migration grâce à `users` et `owner_id`.

## Q10 — Découpage → A, deux fonctionnalités : `comptes` puis `interface`

1. **`comptes`** (serveur seulement) : tables `users`, `invitations`, `sessions` ; migration (`owner_id`, `deleted_at`) ; vérification du jeton Firebase derrière un adaptateur ; isolation dans le cœur ; deux sources de facturation et plafonds par personne ; API `/api` complète ; MCP rattaché au compte de l'élève. Testée sans navigateur, par les routes, avec un faux vérificateur Firebase.
2. **`interface`** : front React + TypeScript + Vite branché sur l'API livrée, outillage `make check` du TypeScript (ticket `tooling`).

Ordre de fusion : `durcissement-4`, étape 4, `comptes`, `interface` (`comptes` dépend de l'étape 4 : les deux changent la carte et le schéma). En attendant : maquette du front sur une fausse API (skill `prototype`), sans toucher au serveur.

Pourquoi : chaque fonctionnalité vérifiable seule ; la sécurité des comptes relue à part, sans le bruit du front ; des MR lisibles. Écartée : une seule fonctionnalité (deux fois plus de tickets, revue finale énorme, rien de livrable si le front coince).

## Q11 — Authentification par route → A, un seul mode par route, séparé par préfixe

- `/api/*` : cookie de session seulement ; toute écriture (`POST`, `PATCH`, `DELETE`) contrôle aussi l'en-tête `Origin` (en plus de `SameSite=Strict`). Livrable du navigateur : `GET /api/cards/{id}/deliverable`.
- `POST /api/session` : seule route qui reçoit le jeton Firebase (ouverture de session), avec contrôle de l'`Origin` ; `DELETE /api/session` : déconnexion.
- `/mcp` et `/cards/{id}/deliverable` : Bearer seulement, inchangés, rattachés au compte de l'élève (Q9).

Pourquoi : un cookie part tout seul avec une requête forgée (CSRF), un en-tête `Authorization` jamais ; une route n'a qu'une façon d'être ouverte, simple à tester et à expliquer. Le livrable existe sous deux routes qui appellent le même service. Écartée : routes acceptant l'un ou l'autre (CSRF à raisonner selon le mode, risque d'erreur d'ordre dans le gardien).

## Q12 — Plafonds, et conditions de l'abonnement vérifiées (2026-11-21)

L'élève demandait si un proche peut tester l'application sur son abonnement. Conditions lues le 2026-11-21 :
- Consumer Terms, section 2 : « You may not share your Account login information, Anthropic API key, or Account credentials with anyone else » et « or make your Account available to anyone else ».
- Usage Policy (en vigueur le 2026-11-12), « Do Not Abuse Our Platform » : « Resell, proxy, or otherwise provide access to Claude through unauthorized means », « including services that route requests through consumer subscriptions ».
- Consumer Terms, section 3, item 7 : l'accès automatisé n'est permis que « via an Anthropic API Key or where we otherwise explicitly permit it ».
→ Une carte d'un proche ne passe **jamais** par le jeton d'abonnement : Q8 (B) est confirmée. Le jeton d'abonnement ne sert qu'aux cartes de l'élève ; toute carte d'un autre compte part avec la clé API (Console, Commercial Terms). Lecture des conditions, pas un avis juridique.

Montants par défaut (l'élève laisse le choix, réglables dans l'administration) :
- proche, par jour (clé API) : 1 $ ;
- élève, par jour (abonnement, montant équivalent calculé par le SDK) : 3 $, la valeur actuelle ;
- total de la clé API, par jour : 5 $ ;
- limite mensuelle de la console Anthropic : 20 $, posée par l'élève dans la console (hors code) ;
- par exécution : inchangé (`MAX_BUDGET_USD`, budget optionnel de la carte).
Sans clé API configurée, les cartes des proches ne partent pas (refus explicite, jamais de repli sur l'abonnement).

## Q13 — Bibliothèque du front → A, shadcn/ui (Radix + Tailwind), 21st.dev en appoint

Composants shadcn/ui copiés dans le dépôt (le code nous appartient), posés sur Radix UI (accessibilité : clavier, focus, ARIA) et stylés par Tailwind. 21st.dev seulement en appoint, pour un composant précis qui manque ; tout composant importé est relu comme notre code : pas de `dangerouslySetInnerHTML` (règle ESLint, Q0), pas de dépendance lourde sans raison, accessible au clavier.

Intentions de l'élève : **thème sombre épuré** ; **animation des cartes** quand elles changent de colonne et quand un agent prend une carte et travaille dessus. Conséquences à porter dans la spec `interface` : l'animation suit les changements d'état observés par le rafraîchissement périodique (Q4), elle respecte `prefers-reduced-motion`, et le choix de la bibliothèque d'animation (par exemple Motion, ex-Framer Motion) reste à trancher.

Pourquoi : une application de travail a besoin de dialogues, menus, formulaires et tableaux parfaits au clavier ; style homogène ; aucune dépendance « shadcn » à mettre à jour. Écartée : 21st.dev comme source principale (qualité et style inégaux, dépendances d'animation souvent lourdes).

## Q14 — Mise en page → colonnes + tiroir, fil en conversation ; bandeau « à traiter » retiré

Maquettes : `prototype/interface/maquette.html` (v1, 3 variantes), `maquette-v2.html`, `maquette-v3.html` (retenue).

- Vue principale : les 5 colonnes du tableau, thème sombre ; un clic sur une carte ouvre un **tiroir** à droite, le tableau reste visible derrière.
- Le tiroir présente le fil comme une **conversation** (l'utilisateur à droite, les agents à gauche), avec le champ de réponse en bas selon l'état (répondre au tri, rejeter en revue) ; exécutions et coûts repliés sous le fil.
- Animation : agent au travail (bordure lumineuse, barre indéterminée, phase affichée) ; glissement FLIP d'une carte qui change de colonne, calculé entre deux lectures du rafraîchissement (Q4) ; tout coupé sous `prefers-reduced-motion`.
- **Pas de bandeau « à traiter »** au-dessus du tableau pour l'instant (choix de l'élève) : les pastilles des cartes (question du tri, prêt à valider, échec) suffisent.

## Q15 — Création de carte → dans un tiroir, champs obligatoires signalés

- « Nouvelle carte » ouvre le **même tiroir** que le détail, au-dessus du tableau : pas de page à part. Après création, le tiroir se ferme et la nouvelle carte apparaît dans « À faire », mise en évidence un instant.
- **Obligatoires : titre, description, type, format**, marqués d'un astérisque et annoncés en tête du formulaire. Type et format partent sans valeur (« Choisir… ») : l'utilisateur les choisit, on ne les devine pas.
- **Facultatifs** (section « Pour préciser ») : sujet, objectif, public, profondeur (défaut : synthèse), budget max.
- Erreurs à la soumission : message sous chaque champ manquant et résumé en pied (`aria-invalid`, `aria-describedby`, `role="alert"`) ; le serveur reste l'autorité (422).

**Conséquence côté serveur, à porter dans la spec `comptes`** : aujourd'hui `ReportParams` exige `subject`, `goal`, `audience` (1 à 1 000 caractères) et `depth`. Ils deviennent facultatifs (`depth` par défaut `summary`). Le prompt de l'agent doit gérer leur absence (le sujet se déduit du titre et de la description) ; le tri peut demander des précisions s'il manque l'essentiel. Effet sur l'outil MCP `create_card` et la migration : aucun pour les cartes existantes (les champs remplis restent valides).

## Q16 — 4 colonnes, « Précisions demandées » sous « À faire », mobile (maquette v4)

- Le statut `needs_info` ne change pas côté serveur ; seule l'affichage change : ses cartes sont rangées **dans la colonne « À faire », sous une sous-section « Précisions demandées »** (affichée seulement si elle n'est pas vide). Le tableau passe à **4 colonnes** : À faire, En cours, En revue, Terminé. Le compteur de la colonne inclut les deux.
- **Mobile** (moins de 900 px) : colonnes à 86 % de la largeur, défilement horizontal avec aimantation colonne par colonne ; tiroirs en plein écran ; barre du haut réduite (e-mail et navigation masqués ; l'accès à l'administration sur mobile reste à placer, par exemple dans un menu du compte).
- Formulaire de création : une seule typographie (champs 14 px, libellés 13 px, `select` sans apparence native), description de 8 lignes au moins, redimensionnable.

## Q17 — Ajustements de la maquette v5

- Le détail d'une carte affiche sa **description** sous le titre (défilante au-delà de quelques lignes) ; les champs facultatifs vides (sujet, objectif, public) ne sont pas affichés.
- **Mobile** : la barre du haut tient sur une ligne (marque, budget du jour, menu) ; un **menu « Compte » (☰)** regroupe l'e-mail, Tableau, Administration et Déconnexion. Cela règle l'accès à l'administration sur mobile laissé ouvert en Q16.
- Vérification visuelle : `prototype/interface/capture.mjs` (Playwright sans fenêtre, bureau 1440 × 900 et iPhone 13 émulé) produit des captures, signale les erreurs JavaScript et tout débordement horizontal. `playwright-core` est installé hors du dépôt (`~/.cache/kanban-capture`), car `gitleaks dir .` parcourt tout le dossier. La même méthode pourra servir aux tests de bout en bout de la fonctionnalité `interface`.
