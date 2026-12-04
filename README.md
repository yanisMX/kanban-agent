# kanban-agent

[![CI](https://github.com/yanisMX/kanban-agent/actions/workflows/ci.yml/badge.svg)](https://github.com/yanisMX/kanban-agent/actions/workflows/ci.yml)

> Le badge s'affiche quand le dépôt est public ; tant qu'il est privé, l'image reste vide pour un visiteur non connecté. La CI (`make check` : formatage, lint, types stricts, contrats d'imports, recherche de secrets, puis `pytest`) tourne à chaque push et à chaque pull request.

Un **Kanban agentique** : un tableau dont les cartes décrivent des demandes de travail, réalisées par des agents spécialisés. On passe une carte « En cours », et un agent la réalise ; un juge relit la présentation du livrable et demande au besoin des retouches ; la carte arrive ensuite « En revue » avec son livrable en Markdown, PDF ou Word. Seul son propriétaire la passe « Terminé ». Depuis l'étape 5a, le tableau a des **comptes** : l'administrateur et quelques proches invités, chacun avec ses cartes et son plafond de dépense. Depuis l'étape 5b, une **interface web** le rend utilisable dans un navigateur. Le dépôt contient cinq choses :

1. **Le tableau Kanban** (`app/kanban/`) : le tableau, ses règles et deux portes d'entrée MCP, avec les mêmes six outils.
   - En **stdio**, sur le poste (étape 1) : Claude Code lance le serveur, l'identité est fixée par `KANBAN_ACTOR`. Ce mode ne lance jamais d'agent.
   - En **HTTP**, en ligne sous `/mcp` (étape 2) : chaque requête est authentifiée par le jeton de l'utilisateur, et l'identité se déduit du jeton.
2. **L'orchestrateur et ses agents** (`app/orchestrator/`, étape 3) : du code déterministe qui fait avancer chaque carte « En cours », un agent de **tri** (Haiku), un **agent Rapport** (Sonnet) et un **juge** (Sonnet, étape 4), une conversion isolée vers PDF ou Word avec des graphiques dessinés par le serveur, et une route qui sert le livrable.
3. **Les comptes et l'API web** (`app/kanban/accounts.py`, `app/identity/`, `app/web/`, étape 5a) : invitations, connexion par Firebase, sessions serveur, isolation des cartes, deux sources de facturation, plafonds par personne et une API JSON sous `/api`.
4. **L'interface web** (`web/`, `app/web/static.py`, étape 5b) : une application React servie sur la même origine que `/api`, avec connexion par lien e-mail ou Google, tableau, détail, création, actions et administration.
5. **Le déploiement sur Hetzner** : Docker, Caddy, le pare-feu de sortie du conteneur et GitHub Actions.

En production, un seul processus sert le tout : `app/server.py` monte le tableau sous `/mcp`, l'API web sous `/api`, la route du livrable, `/health` et l'interface web sur toute autre route, et démarre l'orchestrateur avec l'application. Le tableau n'importe jamais l'orchestrateur : seule cette racine les assemble.

La langue du domaine (carte, statut, phase, déplacement, rejet, Échec, acquittement, verrou, acteur, tri, réalisation, relecture, retouche, livrable, compte, propriétaire, invitation, session, source de facturation, plafond personnel…) est fixée par [`GLOSSARY.md`](GLOSSARY.md).

---

## Le pare-feu de sortie du conteneur

L'agent Rapport lit le web (`WebFetch`, `WebSearch`). Le garde des outils refuse déjà les adresses privées écrites en clair, mais pas un nom public qui y mène (par exemple `169.254.169.254.nip.io`). Une page piégée, ou la carte d'un proche, pouvait donc faire lire à l'agent les métadonnées du serveur Hetzner, Caddy ou un service de l'hôte (SSRF). Le pare-feu de sortie ferme ce chemin.

```
                     réseau default (sortie)  │  réseau interne (internal: true)
Internet ──:80/:443──▶ caddy ─────────────────┼──▶ agent :8000
Internet ◀──:443 seul── proxy :3128 ◀─────────┼─── agent (CONNECT)
                                              │    agent ──✗──▶ tout le reste, DNS externe compris
```

- **L'agent n'a aucune route directe vers l'extérieur.** Le conteneur `agent` vit seul sur le réseau Docker `interne`, sans route vers Internet ni vers l'hôte. Il ne résout aucun nom externe. Un outil qui ignore le proxy ne sort donc pas.
- **Sa seule sortie est le service `proxy`**, dans le même `docker-compose.yml`. C'est un petit proxy `CONNECT` en Python, bibliothèque standard seule (`app/egress/proxy.py`). Il tourne sans root, sans port publié sur l'hôte, sur une image épinglée par empreinte.
- **Ce que le proxy refuse.** Toute méthode autre que `CONNECT`. Tout port autre que 443. Tout nom dont l'une des adresses n'est pas globale : privée, boucle locale, lien local, partagée, réservée, multicast, en IPv4 comme en IPv6. Le proxy résout le nom une seule fois, puis se connecte à l'adresse qu'il a vérifiée : un DNS rebinding ne passe pas.
- **Ce qui passe.** Le web public en HTTPS (port 443), l'API Anthropic sur les deux sources de facturation, et les clés publiques de Google pour la connexion. Il n'y a pas de liste blanche de domaines.
- **Fermé en cas de panne.** Si le proxy est arrêté, rien ne sort. Les sessions déjà ouvertes restent valides. Une nouvelle connexion répond « Vérification d'identité indisponible. » (503) dès que les clés de Google en cache expirent. Une carte qui démarre passe en Échec `error` avec le commentaire « sortie réseau indisponible (proxy arrêté), relancer la carte plus tard ». Le proxy redémarre seul (`restart: unless-stopped`). S'il reste arrêté, relance le dernier run Deploy.
- **Le garde des outils reste en place**, en défense en profondeur.

Le pare-feu est prouvé à trois niveaux :

1. `make check` teste chaque règle du proxy par de vraies sockets, ainsi que les clients et le contrat Compose.
2. Le job CI `pare-feu` lance la vraie pile `docker compose` et vérifie, depuis le conteneur `agent`, chaque refus, chaque ligne de log et le comportement proxy arrêté. Un écart rend la CI rouge.
3. Chaque déploiement lance, après `/health`, trois sondes dans le conteneur `agent` : le proxy sort vers Google, l'agent ne joint pas `169.254.169.254`, et il ne résout aucun nom externe. Une sonde en échec fait échouer le déploiement.

### Lire les refus du proxy

Le proxy écrit **une ligne par refus**, et rien pour une sortie acceptée. Une ligne ne contient ni en-tête, ni jeton, ni contenu :

```
<date ISO 8601 UTC> refus <hôte:port> <raison>
```

Le workflow **Logs** (`logs.yml`) montre les dernières lignes de chaque conteneur, celles du proxy comprises (préfixe `proxy-1`). Aucun accès nouveau au serveur n'est nécessaire :

```bash
# Mac : lancer le workflow, attendre la fin du run, puis garder les refus
gh workflow run logs.yml
id="$(gh run list --workflow logs.yml --limit 1 --json databaseId -q '.[0].databaseId')"
gh run watch "$id"
gh run view "$id" --log | grep ' refus '
```

| Raison | Ce qu'elle veut dire |
|---|---|
| `adresse non globale` | Le nom mène à une adresse interne. Plusieurs refus de ce type sur des noms étranges signalent souvent une injection de consigne : relis la carte et la page qu'elle cite. |
| `port interdit` | Une destination sur un autre port que 443. Le refus est voulu. |
| `nom introuvable` | Le nom ne se résout pas (ou pas en 5 s) : faute de frappe, ou site disparu. |
| `connexion impossible` | Le site ne répond pas. |
| `requête invalide`, `requête refusée` | Une requête mal formée, ou une autre méthode que `CONNECT`. |
| `trop de connexions` | Plus de 64 tunnels ouverts en même temps. |

Le proxy ne prévient personne : lis ces lignes quand une carte échoue sur une source web, ou de temps en temps.

### Mettre le pare-feu en production

Le serveur n'a besoin d'aucune action à la main : le déploiement crée les réseaux et le service `proxy`. Un serveur neuf installé par `deploy/cloud-init.yml` l'a aussi, sans étape de plus. Le serveur doit avoir Docker 28.0 au moins.

1. **Sauvegarder la base**, comme avant chaque fusion : `gh workflow run backup.yml`, puis vérifie l'artefact du run.
2. **Fusionner dans `main`.** Le job Deploy doit afficher `deploy : sondes du pare-feu passées`. Sinon, il nomme la sonde en échec.
3. **Le test réel, une fois, par l'administrateur.** Connecte-toi avec Google : la connexion doit réussir. Crée ensuite une carte Rapport qui lit des pages web, et passe-la « En cours » : elle doit produire son livrable, avec ses sources.

Une fois ces vérifications faites, tu peux inviter un proche (étape 7 de [Mettre en place les comptes](#mettre-en-place-les-comptes)).

---

## L'interface web (étape 5b)

Depuis l'étape 5b, le tableau a une **interface web**. C'est une application React d'une seule page, dans `web/`. Vite la construit en fichiers statiques, et le serveur la sert sur la même origine que `/api`. On s'y connecte par un lien e-mail ou par Google. On y voit ses cartes en 4 colonnes, on les crée, on les suit, on répond au tri, on valide ou on rejette, on télécharge le livrable. L'administrateur y gère aussi les comptes, les invitations et les plafonds. Claude Code sur le Mac continue de marcher sans changement.

```
navigateur ──HTTPS──▶ Caddy ──▶ app/server.py (create_app)
                                 ├─ /health, /api/*, /mcp, /cards/{id}/deliverable   (inchangés)
                                 └─ toute autre route ─▶ app/web/static.py
                                       ├─ GET /app-config.json  → {apiKey, authDomain, projectId}, sans session
                                       ├─ GET /assets/<fichier> → fichier construit (cache long), sinon 404
                                       ├─ GET autre chemin      → index.html (no-cache, nonce neuf, CSP)
                                       └─ autre verbe           → 404, comme avant
```

- **Aucune route métier nouvelle.** L'interface n'utilise que l'API `/api` de l'étape 5a. Le serveur reste l'autorité : l'interface cache les boutons interdits, le serveur refuse.
- **Le jeton Firebase ne sert qu'une fois.** Le navigateur l'obtient de Firebase, l'envoie à `POST /api/session`, puis se déconnecte de Firebase. Firebase garde son état en mémoire seulement. Seul le cookie `HttpOnly` porte l'accès. Rien n'est écrit dans `localStorage`, IndexedDB ou un cookie lisible. Une seule exception : l'adresse saisie pour le lien e-mail reste dans `sessionStorage` le temps du retour, puis est effacée.
- **Aucun texte n'est interprété comme du HTML.** Titres, descriptions, commentaires des agents et messages d'erreur passent par le rendu échappé de React. Une règle ESLint refuse `dangerouslySetInnerHTML`, `innerHTML`, `eval` et le stockage du navigateur.
- **Le tableau se relit toutes les 5 s**, seulement quand l'onglet est visible. Un 401 pendant l'usage ramène à la page de connexion avec « Session expirée ».

### Configurer Firebase pour l'interface

Le projet Firebase existe déjà (voir [Mettre en place les comptes](#mettre-en-place-les-comptes), étape 1). L'interface a besoin de trois choses en plus.

**1. Déclarer une application Web.** Dans la [console Firebase](https://console.firebase.google.com), ouvre **Paramètres du projet**, onglet **Général**, section **Vos applications**. Ajoute une application **Web** (icône `</>`), sans Firebase Hosting. La console affiche un objet `firebaseConfig` : relève la valeur de `apiKey`. Les autres valeurs sont inutiles : le serveur déduit `authDomain` (`<FIREBASE_PROJECT_ID>.firebaseapp.com`) et `projectId` de `FIREBASE_PROJECT_ID`.

**2. Poser la variable du dépôt.** La clé d'API Web de Firebase n'est pas un secret : elle identifie le projet, et le navigateur la reçoit par `GET /app-config.json`. C'est donc une **variable** GitHub, pas un secret. Le serveur la lit à l'exécution : l'image ne dépend d'aucun projet Firebase.

```bash
# Mac
gh variable set FIREBASE_API_KEY --body "<apiKey de firebaseConfig>"
```

Pose-la **avant** de fusionner : sans `FIREBASE_API_KEY`, le serveur refuse de démarrer, avec un message qui nomme la variable, et `/health` ne répond plus. Le serveur refuse aussi une valeur hors de `[A-Za-z0-9_-]` (10 à 100 caractères) : elle entre dans un en-tête HTTP. `FIREBASE_AUTH_DOMAIN` est facultative et absente de `.env.example` : le défaut suffit.

**3. Vérifier le domaine autorisé et la liaison des comptes.** Dans **Authentication**, onglet **Settings** :

- **Domaines autorisés** : ton `DOMAIN` doit y être (fait le 2026-11-30). Le lien e-mail revient sur `https://<DOMAIN>/connexion`. `localhost` y figure par défaut.
- **Association de comptes utilisateur** : garde **Associer les comptes qui utilisent la même adresse e-mail** (le réglage par défaut). Le serveur reconnaît un compte par son `uid` Firebase. Avec des comptes séparés, le lien e-mail et Google donneraient deux `uid` pour la même adresse, et la seconde connexion recevrait « Accès sur invitation ».

En option, dans la console Google Cloud (**API et services**, **Identifiants**), tu peux restreindre la clé aux référents `https://<DOMAIN>/*` et `https://<FIREBASE_PROJECT_ID>.firebaseapp.com/*`. Ce n'est qu'une défense en profondeur : l'invitation reste la vraie défense.

### La CSP et les domaines de Firebase

Chaque réponse de l'application (`index.html`, fichiers construits, `/app-config.json`) porte ces en-têtes. Les routes existantes (`/api`, `/mcp`, `/health`, livrable) n'en reçoivent aucun nouveau.

```
Content-Security-Policy: default-src 'self'; script-src 'self' https://apis.google.com; style-src 'self' 'nonce-<nonce>';
  img-src 'self' data:; font-src 'self'; connect-src 'self' https://identitytoolkit.googleapis.com https://securetoken.googleapis.com;
  frame-src https://<authDomain>; object-src 'none'; base-uri 'none'; form-action 'self'; frame-ancestors 'none'
X-Content-Type-Options: nosniff
Referrer-Policy: same-origin
```

(Une seule ligne dans la vraie réponse.)

| Domaine | Pourquoi |
|---|---|
| `apis.google.com` (`script-src`) | Le SDK de Firebase y charge le script de la fenêtre de connexion Google. |
| `identitytoolkit.googleapis.com` (`connect-src`) | Envoi et vérification du lien e-mail, connexion. |
| `securetoken.googleapis.com` (`connect-src`) | Obtention du jeton d'identité. |
| `<authDomain>` (`frame-src`) | Le cadre caché `/__/auth/iframe` du SDK. La fenêtre de connexion Google est une fenêtre, pas un cadre : la CSP ne la touche pas. |

- **Aucun script en ligne**, ni `unsafe-inline` ni `unsafe-eval` pour les scripts.
- **Le nonce sert aux styles seulement.** Radix (tiroirs) et Motion (animations) injectent des balises `<style>`. Le serveur tire un nonce neuf de 128 bits à chaque réponse HTML, le pose dans la CSP et dans `<meta name="csp-nonce">` d'`index.html`, et l'application le transmet à ces bibliothèques.
- **Firebase est chargé à la demande**, sur la page de connexion seulement. Il ne pèse pas sur le paquet principal.
- **Une violation en production** (console du navigateur : « Refused to … because it violates the following Content Security Policy directive ») veut dire qu'il manque un domaine à Firebase. N'élargis pas la CSP à la main : ajoute le seul domaine signalé par un ticket, qui met à jour `app/web/static.py`, ses tests et cette section.

### Développement local

Prérequis : Node 24.22.3 (`web/.nvmrc`), en plus de `uv`, pandoc et Typst.

```bash
# Mac, à la racine du dépôt
make check                   # Python, puis typecheck, lint, Vitest, build et budget du front
npm run build --prefix web   # reconstruit seulement web/dist/
uv run python scripts/e2e_server.py
```

`make check` installe les dépendances du front (`npm ci --ignore-scripts`), puis lance chaque porte. La moindre erreur l'arrête : types (`tsc`), ESLint (`--max-warnings=0`), Vitest, build Vite, et budget du paquet principal (200 000 octets gzip au plus, mesuré par `scripts/web_budget.py`). La CI fait de même.

`scripts/e2e_server.py` lance le vrai serveur sur `https://127.0.0.1:8443`, avec un certificat auto-signé et une base de 30 cartes réparties dans toutes les colonnes. Il remplace Firebase par un faux vérificateur, qui accepte le seul jeton `e2e-token`, et ne lance aucun agent. Il n'écoute que `127.0.0.1` et refuse tout autre `--host` : il n'entre jamais dans l'image. Options : `--dist` (défaut `web/dist`), `--work` (dossier de travail, temporaire par défaut).

Pour ouvrir l'interface dans un navigateur, accepte le certificat sur `https://127.0.0.1:8443`. La page de connexion s'affiche : le vrai Firebase ne marche pas ici, car la clé est fausse. Ouvre la console du navigateur et ouvre la session avec le jeton de test, puis recharge la page :

```js
await fetch("/api/session", {method: "POST", headers: {"Content-Type": "application/json"}, body: JSON.stringify({id_token: "e2e-token"})})
```

Pour essayer la vraie connexion Firebase en local, passe par Docker (`docker compose up --build`, voir [Étape 1 — Tester en local](#étape-1--tester-en-local)) avec `DOMAIN=localhost` et la vraie `FIREBASE_API_KEY` dans `.env`. Attention : ce serveur lance de vrais agents.

### La capture de bout en bout

`web/e2e/capture.mjs` ouvre l'interface du serveur de bout en bout dans un vrai navigateur sans fenêtre, au format bureau (1440 × 900) puis iPhone 13. Il ne fait pas partie de `make check` : on le lance à l'intégration, ou après un changement visible. Playwright reste hors du dépôt.

```bash
# Mac, une seule fois : Playwright hors du dépôt
npm i --prefix ~/.cache/kanban-capture playwright-core
node ~/.cache/kanban-capture/node_modules/playwright-core/cli.js install chromium

# À chaque capture, serveur lancé dans un autre terminal
npm run build --prefix web
uv run python scripts/e2e_server.py
node web/e2e/capture.mjs /tmp/capture-kanban
```

Le script écrit ses captures d'écran dans le dossier donné. Il sort avec le code 1 sur une erreur JavaScript, une violation de CSP, un débordement horizontal à 390 px, un décalage de mise en page cumulé (CLS) d'au moins 0,1 avec 30 cartes, ou une animation sous `prefers-reduced-motion: reduce` après un déplacement. `KANBAN_CAPTURE_HOME` change le dossier de Playwright ; `KANBAN_CAPTURE_CHROME` remplace le navigateur (par défaut, le headless shell de Playwright pour macOS arm64).

### Mettre l'interface en production (critère 36)

Fais ces étapes dans l'ordre. L'interface ne change pas le schéma de la base : aucune migration. Si l'étape 5a n'est pas encore déployée, fais d'abord [Mettre en place les comptes](#mettre-en-place-les-comptes), étapes 1 à 5.

**1. Avant la fusion.** Déclare l'application Web et pose `FIREBASE_API_KEY` (voir [Configurer Firebase pour l'interface](#configurer-firebase-pour-linterface)). Vérifie que la variable existe :

```bash
# Mac
gh variable list | grep FIREBASE
```

**2. Fusionner, puis vérifier le service.** Fusionne dans `main`. La CI construit le front, puis le déploiement construit l'image : une étape Node construit `web/dist/`, et l'image finale n'en copie que les fichiers construits, sans Node ni `node_modules`. Après le déploiement :

```bash
# Mac
curl -fsS https://<DOMAIN>/health                                   # {"ok": true}
curl -sI https://<DOMAIN>/ | grep -i -E '^(HTTP|content-type|content-security-policy|referrer-policy)'
curl -fsS https://<DOMAIN>/app-config.json                          # trois clés : apiKey, authDomain, projectId
curl -i https://<DOMAIN>/api/me                                     # 401 : aucune session
```

`/` répond 200 en `text/html`, avec la CSP ci-dessus et `Referrer-Policy: same-origin`. Dans Claude Code, relis une carte par le MCP `kanban` : `/mcp` répond comme avant.

**3. Se connecter par lien e-mail.** Ouvre `https://<DOMAIN>/` dans un navigateur de bureau, console des outils de développement ouverte. La page de connexion s'affiche, jamais le tableau. Saisis `ADMIN_EMAIL`, puis ouvre le lien reçu. La connexion se termine et le tableau s'affiche. Si c'est ta première connexion, elle lie le compte administrateur à ton `uid` (étape 6 de [Mettre en place les comptes](#mettre-en-place-les-comptes)). La console ne doit montrer aucune violation de CSP. Dans l'onglet **Application** des outils, `localStorage`, IndexedDB et les cookies lisibles ne contiennent aucun jeton.

**4. Se connecter par Google.** Clique sur « Se déconnecter », puis connecte-toi avec Google, avec le compte de la même adresse. Le tableau s'affiche à nouveau. Si le serveur répond « Accès sur invitation », vérifie la liaison des comptes dans Firebase (voir plus haut).

**5. Le parcours d'une carte.** Tes cartes 1 à 3 sont là. Crée une carte Rapport, au format PDF par exemple. Passe-la « En cours » : l'indicateur « Agent au travail » s'affiche, puis la carte glisse jusqu'à « En revue ». Ouvre-la, télécharge le livrable, puis clique sur « Valider » : la carte passe « Terminé ».

**6. Sur un téléphone.** Ouvre `https://<DOMAIN>/` et connecte-toi. Le tableau défile colonne par colonne, sans débordement horizontal ; le menu « Compte » (☰) donne l'adresse, le tableau, l'administration et la déconnexion.

**En cas de violation de CSP**, ne touche pas au serveur à la main : note la directive et le domaine signalés, et ouvre un ticket (voir [La CSP et les domaines de Firebase](#la-csp-et-les-domaines-de-firebase)). L'invitation d'un proche (étape 7 de [Mettre en place les comptes](#mettre-en-place-les-comptes)) se fait maintenant dans la page **Administration**.

---

## Les comptes : invitations, sessions et facturation (étape 5a)

L'étape 5 ouvre le tableau au navigateur et à quelques proches. Elle se fait en deux fonctionnalités : **`comptes`** (le serveur, décrit ici), puis **`interface`** (le front React). Après `comptes`, le serveur a tout ce dont le front aura besoin, mais aucune page web : la connexion par navigateur arrive avec `interface` (voir [L'interface web](#linterface-web-étape-5b)). Claude Code sur le Mac continue de marcher sans changement.

```
navigateur ──HTTPS──▶ Caddy ──▶ app/server.py
                                 ├─ /api/* ─▶ gardien de session (Origin, cookie __Host-session)
                                 │             └─▶ app/web/api.py ─▶ cœur (compte = celui de la session)
                                 │                  POST /api/session ─▶ vérificateur Firebase (app/identity/firebase.py)
                                 ├─ /mcp, /cards/{id}/deliverable ─▶ jeton Bearer ─▶ cœur (compte = administrateur)
                                 └─ orchestrateur ─▶ source de la carte : abonnement (administrateur) ou clé API (proche)
```

### Qui entre, et comment

- **Firebase prouve qui est la personne** (lien par e-mail ou compte Google). Le serveur vérifie lui-même le jeton d'identité : signature RS256 seule, clés publiques de Google, audience et émetteur du projet, dates, adresse vérifiée. Le jeton ne sert qu'à ouvrir la session. Firebase est derrière un adaptateur (`app/identity/firebase.py`) : le reste du code ne connaît qu'une identité vérifiée.
- **L'accès se fait sur invitation.** L'administrateur invite une adresse. La première connexion avec cette adresse, vérifiée par Firebase, crée le compte et consomme l'invitation. Ensuite, l'identifiant stable de Firebase (`uid`) fait foi, pas l'adresse : un changement d'adresse ne donne pas le compte à un autre. Sans invitation, ou pour un compte désactivé, le serveur répond 403 `access_denied`, la même réponse dans les deux cas, et rien n'est écrit en base.
- **Le compte administrateur naît à la migration**, depuis `ADMIN_EMAIL`, sans `uid`. La première connexion vérifiée avec cette adresse le lie à son `uid`. Tant qu'il n'est pas lié, le serveur reprend `ADMIN_EMAIL` à chaque démarrage : une faute de frappe se corrige en changeant la variable.
- **La session vit en base.** Après la vérification, le serveur tire un secret de 256 bits et le pose dans le cookie `__Host-session` (`HttpOnly`, `Secure`, `SameSite=Strict`, `Path=/`, sans `Domain`). La base ne garde que son empreinte SHA-256 : une base volée n'ouvre aucune session. Une session expire après 7 jours sans usage, et 30 jours après la connexion dans tous les cas. `DELETE /api/session` la supprime. Désactiver un compte supprime aussitôt toutes ses sessions.
- **Un seul mode par route.** `/api/*` s'ouvre par le cookie seul : un jeton Bearer y reçoit 401. `/mcp` et `/cards/{id}/deliverable` s'ouvrent par le jeton seul : un cookie y reçoit 401.
- **CSRF.** Toute écriture sur `/api` (`POST`, `PATCH`, `DELETE`, connexion comprise) exige un en-tête `Origin` égal à `https://<DOMAIN>`. Sinon, le serveur répond 403 sans rien faire.

### Chacun ses cartes

- **Chaque carte a un propriétaire**, le compte qui l'a créée. Le cœur du tableau applique l'isolation, pour toutes les portes d'entrée. La carte d'un autre compte répond 404, avec le même corps qu'une carte qui n'existe pas : le serveur ne révèle même pas qu'elle existe.
- **L'administrateur gère des comptes, jamais le contenu des autres.** Il ne voit aucune carte d'un proche, ni par le web ni par le MCP.
- **Le jeton MCP agit comme l'administrateur**, comme le mode stdio et la route du livrable par jeton. La migration rattache toutes les cartes existantes à son compte.
- **L'identité vient de la session**, jamais du corps de la requête : un champ `author`, `owner_id`, `actor` ou `user_id` reçoit 422. Un commentaire est signé `user` ; le propriétaire de la carte dit de quelle personne il s'agit.
- **Seul le propriétaire, sous `user`, passe sa carte « Terminé ».**
- **La suppression** (`DELETE /api/cards/{id}`) n'existe que dans l'API web, jamais dans le MCP. La carte disparaît partout (web, MCP, file de l'orchestrateur) et son dossier est effacé du disque. Ses exécutions restent en base et comptent toujours dans les dépenses du jour : supprimer une carte ne remet aucun plafond à zéro. Pendant une exécution, la suppression est refusée (409).
- **Paramètres facultatifs.** `subject`, `goal`, `audience` et `depth` sont facultatifs ; `depth` vaut alors `summary`. L'agent déduit le sujet du titre et de la description ; le tri demande des précisions s'il manque l'essentiel.

### Deux sources de facturation

| | Administrateur | Proche |
|---|---|---|
| Source | abonnement (`CLAUDE_CODE_OAUTH_TOKEN`) | clé API (`ANTHROPIC_API_KEY`) |
| Plafond personnel par défaut | 3 $ par jour | 1 $ par jour (à la création du compte) |
| Identifiant absent | la carte prend l'Échec `error` | la carte attend « En cours », sans Échec, avec un seul commentaire |

- **Pourquoi.** L'abonnement est personnel : les conditions d'Anthropic interdisent de le partager. La carte d'un proche ne part jamais avec l'abonnement, même si la clé API manque. Il n'y a aucun repli.
- **Comment.** À chaque exécution, le serveur pose la valeur de la source choisie et une chaîne vide pour l'autre (il vide aussi `ANTHROPIC_AUTH_TOKEN`). Le processus du serveur connaît les deux valeurs, et le CLI de Claude donne la priorité à `ANTHROPIC_API_KEY` : la chaîne vide l'empêche de prendre la mauvaise.
- **La clé API est facultative.** Le serveur démarre sans elle, et les cartes de l'administrateur partent. Elle n'est lue qu'au **démarrage** : après l'avoir ajoutée ou retirée, relance le dernier run Deploy. Sans redémarrage, le serveur garde l'état du démarrage : les cartes des proches continuent d'attendre, ou partent encore avec l'ancienne clé.
- **Une limite d'usage par source.** Une limite atteinte sur l'abonnement met en pause les cartes de l'abonnement seulement ; une carte d'un proche part pendant cette pause. L'inverse vaut pour la clé API. Le quota de l'abonnement est partagé avec Claude Code sur le Mac.

### Les plafonds

Avant chaque lancement, l'orchestrateur vérifie, dans cet ordre :

1. **Le plafond quotidien** (`DAILY_BUDGET_USD`, 8 $ par défaut) : le filet absolu, toutes sources et tous comptes confondus. Il vit hors de la base : une erreur de réglage dans l'administration ne peut pas le dépasser.
2. **Le plafond personnel** du propriétaire de la carte (3 $ pour l'administrateur, 1 $ pour un proche).
3. **Le plafond de la clé API** (5 $ par jour), pour toutes les cartes des proches ensemble.

Une carte bloquée attend « En cours », sans Échec, avec un seul commentaire par jour. Elle repart d'elle-même après minuit UTC. Elle ne bloque pas les autres : l'orchestrateur essaie la carte suivante au même passage. Les plafonds 2 et 3 vivent en base : l'administrateur les règle par `/api/admin`, et la valeur s'applique au passage suivant, sans redémarrage. Les exécutions des cartes supprimées comptent toujours. Pose en plus une **limite mensuelle de 20 $** dans la console Anthropic, hors code.

### L'API `/api`

Toutes les routes répondent en JSON, sauf le livrable. Une erreur a toujours la forme `{"error": "<code>", "detail": "<message>"}` : 401 sans session valide, 403 pour un rôle ou une `Origin` refusés, 404 pour une carte introuvable, 409 pour un conflit, 422 pour une entrée invalide, 503 si les clés de Google sont inaccessibles, 500 sans détail pour une erreur imprévue.

| Route | Rôle |
|---|---|
| `POST /api/session` `{"id_token"}`, `DELETE /api/session` | ouvrir, fermer la session |
| `GET /api/me` | adresse et rôle du compte |
| `GET /api/meta` | listes fermées, transitions et bornes du modèle |
| `GET`, `POST /api/cards` ; `GET`, `PATCH`, `DELETE /api/cards/{id}` | mes cartes (la lecture donne aussi les commentaires, les exécutions et le coût total) |
| `POST /api/cards/{id}/move` `{"status"}`, `POST /api/cards/{id}/comments` `{"body"}` | déplacer, commenter |
| `GET /api/cards/{id}/deliverable` | le livrable, en pièce jointe |
| `GET /api/schedule` | ma dépense du jour, mon plafond, la pause de ma source |
| `GET /api/admin/users`, `PATCH /api/admin/users/{id}` `{"status"?, "daily_budget_usd"?}` | comptes : lister, désactiver, réactiver, régler le plafond |
| `GET`, `POST /api/admin/invitations` `{"email"}`, `DELETE /api/admin/invitations/{id}` | invitations : lister, inviter, retirer une invitation pas encore utilisée |
| `GET`, `PATCH /api/admin/settings` `{"api_key_daily_budget_usd"}` | plafond de la clé API |

Un compte `member` reçoit 403 sur toute route `/api/admin`. L'administrateur ne peut pas désactiver son propre compte (409).

### Mettre en place les comptes

Fais ces étapes dans l'ordre.

**1. Créer le projet Firebase.** Dans la [console Firebase](https://console.firebase.google.com) :

1. Crée un projet (Google Analytics est inutile).
2. Dans **Authentication**, onglet **Sign-in method**, active **E-mail/Mot de passe** avec **Lien envoyé par e-mail (connexion sans mot de passe)**, puis **Google**.
3. Dans **Authentication**, onglet **Settings**, **Domaines autorisés** : ajoute ton `DOMAIN` (par exemple `203-0-113-42.sslip.io`).
4. Dans les **Paramètres du projet**, relève l'**ID du projet** : c'est `FIREBASE_PROJECT_ID`. Il n'est pas secret. La configuration Web du projet servira au front (`interface`).
5. Défense en profondeur, si la console le permet (après le passage à Identity Platform) : ferme les inscriptions publiques. Le serveur ne s'y fie pas : l'invitation reste la vraie défense.

L'offre gratuite (Spark) envoie 5 liens de connexion par e-mail par jour pour tout le projet. Cela suffit pour un petit cercle : une session dure 7 à 30 jours, et la connexion Google n'envoie aucun e-mail.

**2. Poser les variables du dépôt.** `ADMIN_EMAIL` est l'adresse vérifiée de ton compte Google ou Firebase. Vérifie son orthographe : une faute vers une adresse réelle donnerait le rôle d'administrateur à son titulaire.

```bash
# Mac
gh variable set ADMIN_EMAIL --body "moi@example.org"
gh variable set FIREBASE_PROJECT_ID --body "kanban-agent-1234"
gh variable set DAILY_BUDGET_USD --body "8"
```

Si `DAILY_BUDGET_USD` valait 3 dans GitHub, cette valeur l'emporte sur le défaut : remets-la à 8 (3 $ pour toi, plus 5 $ de clé API). Sans `ADMIN_EMAIL` ou `FIREBASE_PROJECT_ID`, le serveur refuse de démarrer, avec un message qui nomme la variable. Depuis l'étape 5b, `FIREBASE_API_KEY` est obligatoire aussi (voir [Configurer Firebase pour l'interface](#configurer-firebase-pour-linterface)). Ne pose pas encore `ANTHROPIC_API_KEY` (voir l'étape 5).

**3. Sauvegarder la base avant la migration.** Le premier démarrage migre la base en version 4, en une seule transaction. L'ancien code refuse ensuite une base v4 : pour revenir en arrière, il faut restaurer la sauvegarde.

```bash
# Mac : lancer la sauvegarde, puis attendre la fin du run
gh workflow run backup.yml
gh run watch "$(gh run list --workflow backup.yml --limit 1 --json databaseId -q '.[0].databaseId')"
```

Vérifie que le run a produit son artefact (voir [La base](#la-base--un-volume-à-part-et-sa-sauvegarde)) avant de fusionner.

**4. Déployer et vérifier.** Fusionne dans `main`. Après le déploiement :

```bash
# Mac
curl -fsS https://<DOMAIN>/health        # {"ok": true}
curl -i https://<DOMAIN>/api/me          # 401 : aucune session
```

Dans Claude Code sur le Mac, relis les cartes 1 et 2 par le MCP `kanban` : elles doivent être là, inchangées. Vérifie ensuite, en lecture seule, qu'aucun fichier d'identifiants du CLI n'existe dans le volume `claude-state` :

```bash
# Serveur (console web Hetzner), dans ~/kanban-agent
docker compose exec agent find /home/app/.claude -name .credentials.json
```

La commande ne doit rien afficher. Si elle affiche un fichier, arrête-toi : le CLI pourrait s'en servir en repli. Traite-le avant d'aller plus loin.

**5. Le premier test réel, avant la clé API.** `ANTHROPIC_API_KEY` n'est pas encore posée en production. Depuis Claude Code, crée une carte Rapport (titre, description, type de tâche et format suffisent), puis passe-la « En cours ». Elle doit aller jusqu'à « En revue » avec l'abonnement. La console Anthropic ne doit montrer aucune dépense de clé API pour cette carte. Ce test prouve que tes cartes partent bien sur l'abonnement, et qu'un jeton d'abonnement manquant se verrait aussitôt. Ensuite seulement, pose la limite mensuelle dans la console Anthropic, puis la clé, et relance le déploiement (la clé n'est lue qu'au démarrage) :

```bash
# Mac : la commande lit la clé au clavier, sans l'afficher
gh secret set ANTHROPIC_API_KEY
gh run rerun "$(gh run list --workflow deploy.yml --branch main --limit 1 --json databaseId -q '.[0].databaseId')"
```

**6. Se connecter juste après le déploiement.** Ta première connexion lie le compte administrateur à ton `uid` Firebase ; ensuite, `ADMIN_EMAIL` n'est plus lue. Fais-la donc juste après le déploiement qui apporte la connexion par navigateur (voir [Mettre l'interface en production](#mettre-linterface-en-production-critère-36), étape 3). Elle passe par `POST /api/session` avec le jeton d'identité que le front obtient de Firebase.

**7. Inviter un proche.**

Le pare-feu de sortie du conteneur est en place : l'agent ne joint plus aucune adresse interne, même par un nom public (voir [Le pare-feu de sortie du conteneur](#le-pare-feu-de-sortie-du-conteneur)). Fais d'abord, une fois, le test réel de [Mettre le pare-feu en production](#mettre-le-pare-feu-en-production). Un proche peut toujours faire lire à l'agent un site public : le pare-feu ferme l'accès aux adresses internes, pas l'envoi vers un site public (voir [Limites assumées](#limites-assumées)).

L'administrateur invite par l'API, avec sa session et l'en-tête `Origin` :

```bash
# Mac : cookie de session de l'administrateur dans ~/.kanban-cookie (fichier en 600)
curl -fsS -b ~/.kanban-cookie -H "Origin: https://<DOMAIN>" -H "Content-Type: application/json" \
  -d '{"email": "proche@example.org"}' https://<DOMAIN>/api/admin/invitations
```

La page **Administration** de l'interface fait la même chose par un formulaire. Le serveur n'envoie aucun e-mail : préviens le proche toi-même. Il se connecte ensuite avec l'adresse invitée, par un lien e-mail ou par Google. Son compte démarre à 1 $ par jour. Tu peux changer son plafond, ou le désactiver, par `PATCH /api/admin/users/{id}`.

---

## Le juge : relecture, retouches et validation humaine (étape 4)

Le premier vrai rapport produit en production avait un bon contenu, mais un tableau de 20 lignes débordait de la page. Personne n'avait regardé le rendu. L'étape 4 ajoute une **relecture** avant « En revue », et des **graphiques** dessinés par le serveur.

### Le cycle d'une carte

```
En cours, triage ──ready (triage)──▶ En cours, work
En cours, work ──delivered (worker)──▶ En cours, review
En cours, review ──needs_fixes (reviewer), retouches < 2──▶ En cours, work, retouches + 1
En cours, review ──satisfied | needs_fixes au plafond | relecture impossible──▶ En revue
En revue ──user seul──▶ Terminé
En revue ──user──▶ En cours, work, retouches = 0, rejets + 1 (3ᵉ → Échec too_many_rejections)
```

1. **La relecture.** Quand l'agent Rapport livre, la carte reste « En cours », en phase `review`. L'orchestrateur lance le **juge**. Il reçoit la carte, tout son fil et `rapport.md`. Pour un livrable PDF ou Word, il reçoit aussi les 10 premières pages du rendu Typst en images (100 ppi). Pour un Word, il regarde ce rendu Typst : le serveur n'embarque pas LibreOffice. Pour un Markdown, il ne lit que le texte.
2. **Le verdict.** Le juge rend `satisfied`, ou `needs_fixes` avec 1 à 5 critiques : où, quel problème, quelle correction. Il juge la présentation (mise en page, structure, lisibilité, pertinence des visuels), jamais le fond. Un verdict incohérent (`needs_fixes` sans critique, `satisfied` avec critiques) compte comme un échec du juge.
3. **Le commentaire.** L'orchestrateur compose lui-même le commentaire, signé `reviewer`, à partir du résultat revalidé : « Relecture satisfaisante », ou les critiques numérotées. Le juge n'écrit jamais de texte libre dans le fil.
4. **La retouche.** Sur `needs_fixes`, un agent Rapport **neuf** repart du dossier de la carte et du fil, critiques comprises. Il réécrit `rapport.md` en entier ; le serveur reconvertit le livrable, puis un nouveau jugement porte sur le nouveau rendu. Le cœur admet **2 retouches** par cycle. Au plafond, la carte passe « En revue » avec les critiques restantes, sans Échec : un livrable utilisable vaut mieux qu'une carte bloquée.
5. **La validation.** « En revue » veut dire « prêt pour l'utilisateur ». **Seul `user` passe une carte « Terminé »**, et le cœur le garantit par toutes les entrées : stdio (quel que soit `KANBAN_ACTOR`), HTTP (seul le jeton `user` existe) et orchestrateur. Son renvoi vers « En cours » reste un **rejet** : il remet les retouches à 0, ouvre un nouveau cycle de réalisation et de relecture, et le 3ᵉ rejet pose l'Échec `too_many_rejections`.

Le glossaire distingue les deux reprises. Une **retouche** est demandée par le juge, dans le cycle (2 au plus). Une **correction** suit un **rejet** de l'utilisateur (2 au plus avant l'Échec). Le cœur les compte à part : `retouch_count` et `revision_count`.

### Pourquoi le juge n'est ni l'orchestrateur ni le valideur final

Le projet partage le travail entre du **code déterministe**, qui décide, et un **jugement délégué au LLM**, qui conseille.

- **Le juge n'est pas l'orchestrateur.** L'orchestrateur est du code : il lance le juge comme on appelle une fonction, lit sa réponse structurée et la revalide. Ensuite, le **cœur du tableau** applique la règle : retouche, ou « En revue ». Le juge n'a aucun outil, aucun serveur MCP, aucun jeton : il ne peut ni déplacer une carte, ni écrire dans le fil, ni relancer un agent. Le plafond de retouches, le budget du juge (0,15 $, 3 tours, 120 s) et le plafond quotidien sont dans le code, pas dans un prompt. Une injection cachée dans le rapport, le fil ou une image peut au pire dégrader le peaufinage : renvoyer à tort une ou deux fois, ou se dire satisfaite d'un rendu médiocre. Elle ne peut ni valider, ni boucler, ni dépenser au-delà des plafonds.
- **Le juge n'est pas le valideur final.** La vision prévoyait qu'un relecteur passe la carte « Terminé ». Mais un juge LLM est complaisant, et il ignore l'intention réelle de l'utilisateur : il juge la forme d'après un prompt fixe. Valider, c'est dire « ce travail répond à ma demande », et seul le demandeur peut le dire. Le juge garde donc le rôle où il est utile et peu risqué : repérer un tableau qui déborde ou une page blanche avant l'utilisateur.
- **Une panne du juge ne bloque rien.** Un juge qui plante, rend une sortie invalide ou dépasse sa durée, ses tours ou son budget fait passer la carte « En revue » avec « Relecture impossible : <cause> », sans badge. Le livrable est déjà payé ; il arrive non relu, et le fil le dit. Un redémarrage pendant une relecture donne de même « Relecture interrompue ». En revanche, une **retouche** qui échoue pose un Échec normal : l'utilisateur ne reçoit pas un livrable à moitié modifié.
- Annulation, plafond quotidien et limite d'usage s'appliquent au juge comme aux autres agents : remettre la carte « À faire » pendant une relecture l'annule, et un juge qui finit au même moment ne déplace pas la carte.

### Les graphiques

L'agent Rapport n'a pas `Bash` : il ne trace rien lui-même. Il peut écrire dans `rapport.md` un **bloc de graphique**, un bloc de code d'étiquette `chart` qui décrit les données en JSON :

````markdown
```chart
{"type": "bar", "title": "Prix mensuel", "labels": ["A", "B", "C"],
 "series": [{"name": "2026", "values": [5, 7.5, 9]}], "y_label": "€ / mois"}
```
````

- Types : `bar`, `line`, `pie`. Bornes : 10 graphiques par rapport, 5 séries, 50 points, libellés de 40 caractères, titre de 80, bloc de 20 000 caractères.
- Le serveur valide le bloc (Pydantic), puis le dessine avec matplotlib, dans un processus séparé (`python -I`, dossiers vides, aucun réseau, aucune formule interprétée). Le graphique devient une image dans un PDF ou un Word, et un tableau des mêmes données dans un Markdown (`livrable.md`, fichier dérivé ; `rapport.md` n'est jamais modifié).
- Un bloc invalide ou hors bornes devient un message d'erreur visible à sa place, sans Échec : le juge le voit et le fait corriger.
- Seules les images que le serveur vient de dessiner entrent dans le livrable. Le filtre de conversion les reconnaît par une liste exacte, dans un dossier au nom aléatoire créé pendant la conversion. Un lien d'image écrit par l'agent, un fichier qu'il a déposé sous un nom de graphique, une image `data:` ou web restent retirés.

### Ce que le juge peut et ne peut pas faire

| | Juge |
|---|---|
| Modèle | `claude-sonnet-5-5` |
| Outils | **aucun**, ni serveur MCP ni réglages chargés |
| Reçoit | la carte et son fil, `rapport.md` (50 000 caractères au plus), une ligne par bloc de graphique, les pages en PNG (PDF et Word) |
| Rend | `{"verdict": "satisfied" \| "needs_fixes", "critiques": [{"location", "problem", "fix"}]}` |
| Durée, tours, budget | 120 s, 3 tours, 0,15 $ (le budget de la carte ne s'applique pas) |

Son prompt système ne dépend que du rôle et du type de tâche : deux cartes de même rôle et de même type reçoivent le même, octet pour octet. Coût au pire d'une carte : 3 réalisations à 0,50 $ et 3 jugements à 0,15 $, soit environ 2 $ ; le plafond personnel (3 $ pour l'administrateur, 1 $ pour un proche) et le plafond quotidien (8 $) restent les disjoncteurs.

---

## Les agents : orchestrateur, tri et agent Rapport (étape 3)

### Comment une carte passe du tri à la réalisation

```
user (Claude Code) ── move_card(id, "in_progress") ──▶ tableau : carte « En cours », phase triage
                                                              │
Orchestrateur (dans le serveur, un passage toutes les ~2 s)   │ lit la file
  ├─ phase triage ─▶ tri (Haiku, aucun outil) ─▶ verdict structuré, revalidé
  │                     ├─ needs_info ─▶ carte « Besoin de précisions » + 1 à 5 questions (signées triage)
  │                     └─ ready      ─▶ la carte reste « En cours », phase work
  └─ phase work   ─▶ agent Rapport (Sonnet, web + fichiers du dossier de la carte)
                        └─ rapport.md ─▶ conversion isolée (pdf, docx) ─▶ résumé en commentaire (signé worker)
                                                                        ─▶ phase review : le juge (étape 4)
Mac ── GET /cards/{id}/deliverable (jeton user) ──▶ livrable.md | rapport.pdf | rapport.docx
```

1. **Le déclenchement.** Passer une carte « En cours » suffit, quelle que soit la porte d'entrée : l'orchestrateur ne réagit pas à un événement, il **réconcilie**. Un passage (`reconcile_once`) lit l'état du tableau et fait avancer la plus ancienne carte « En cours », sans badge, sans exécution en cours et que rien ne bloque (plafond, clé API absente, compte désactivé). Une carte passée « En cours » pendant un redémarrage est donc traitée au démarrage suivant.
2. **La phase.** Une carte « En cours » porte une **phase** (champ `stage`, visible par `get_card` et `list_cards`) : `triage` quand `user` la passe « En cours » (depuis « À faire », « Besoin de précisions » ou par un acquittement), `work` quand le tri l'a jugée prête, `review` pendant la relecture (étape 4). Seul le cœur la pose : `update_card` refuse de la modifier.
3. **Le tri.** Un agent Haiku, **sans aucun outil**, juge la carte d'après la *Definition of Ready* du rôle Rapport. Il rend un verdict structuré : `ready`, ou `needs_info` avec une à cinq questions. Les questions sont publiées en commentaire et la carte passe « Besoin de précisions ». On la complète, on la repasse « En cours », et le tri juge à nouveau.
4. **La réalisation.** L'agent Rapport suit le workflow par défaut du type de tâche (`create_report`, `benchmark`, `market_study`, `case_study`), ou la surcharge de workflow de la carte. Il cherche sur le web, écrit `rapport.md` à la racine du dossier de la carte, cite ses sources et écrit en français sauf demande contraire. La profondeur `in_depth` active la réflexion adaptative du modèle, `summary` non.
5. **Le livrable.** L'orchestrateur vérifie que `rapport.md` existe, le convertit si le format demandé est `pdf` ou `docx`, publie le résumé de l'agent en commentaire et passe la carte en phase `review` : le juge la relit avant « En revue » (voir [Le juge](#le-juge--relecture-retouches-et-validation-humaine-étape-4)). Sans `rapport.md`, ou si la conversion échoue, la carte prend l'Échec `error` : elle ne prétend jamais avoir un livrable qu'elle n'a pas.

Une seule exécution tourne à la fois (`MAX_CONCURRENT_RUNS=1`) ; les autres cartes attendent, dans l'ordre de création. Une carte bloquée par un plafond ou par l'absence de clé API laisse partir la suivante (étape 5a). Une carte en Échec n'est jamais lancée. Seul le propriétaire passe une carte « En revue » à « Terminé » : aucun agent ne valide (étape 4).

### Ce que chaque agent peut et ne peut pas faire

| | Tri | Agent Rapport |
|---|---|---|
| Modèle | `claude-haiku-5-5` | `claude-sonnet-5-5` |
| Outils | **aucun** | `Read`, `Write`, `Edit`, `Glob`, `Grep`, `WebSearch`, `WebFetch` |
| Fichiers | aucun | seulement le dossier de sa carte, `/work/cards/<id>/` |
| Tableau | aucun accès : il reçoit la carte et son fil dans son message | aucun accès, idem |
| Rend | `{"verdict": "ready" \| "needs_info", "questions": [...]}` | `{"summary": "..."}` (2 000 caractères au plus) |
| Durée, tours, budget | 60 s, 3 tours, 0,05 $ | 600 s, 20 tours, 0,50 $ (le budget de la carte peut le baisser) |

Aucun agent n'a `Bash`, de serveur MCP, de jeton du tableau ni les réglages Claude Code du serveur (`setting_sources=[]`, `strict_mcp_config=True`, `permission_mode="dontAsk"`). Les deux agents n'agissent sur le tableau qu'à travers l'orchestrateur, qui revalide leur résultat avant d'écrire.

- **Le garde de chemins.** Un hook `PreToolUse` du SDK (`app/orchestrator/path_guard.py`) inspecte chaque appel d'outil avant son exécution. C'est une liste blanche : tout outil absent de la liste (`Bash`, `NotebookEdit`, sous-agents, outils MCP) est refusé. Pour les outils de fichiers, le chemin visé est résolu, liens symboliques compris, et doit rester dans le dossier de la carte : `../`, un chemin absolu, `~` ou un lien qui sort sont refusés, ainsi qu'un motif `Glob` absolu ou contenant `..`. Un hook qui plante bloque l'appel (`on_failure="block"`). Un hook plutôt que `can_use_tool`, que le SDK court-circuite pour les outils déjà autorisés.
- **Des prompts qu'aucune carte ne réécrit.** Le prompt système de chaque agent ne dépend que de la phase, du rôle et du type de tâche. Il est assemblé à partir de fichiers Markdown versionnés et relus avant fusion (`app/orchestrator/prompts/`). La carte, sa surcharge de workflow et tout le fil de commentaires arrivent dans le message utilisateur, entre balises `<carte>` et échappés : un commentaire qui contient `</carte>` ne ferme pas l'enveloppe. La règle fixe « une surcharge de workflow remplace le workflow par défaut, jamais les règles du rôle » est dans le prompt système. Un type de tâche sans workflow fait échouer `make check`, et le serveur refuse de démarrer.
- **Des résultats structurés, revalidés.** Chaque agent rend un JSON imposé par un schéma (`output_format` du SDK). Le serveur le revalide avec Pydantic (`extra="forbid"`, bornes de longueur) : un résultat absent, mal typé ou avec un champ en trop donne l'Échec `error`. Aucun résultat ne contient de chemin, et l'orchestrateur ne réutilise jamais un chemin fourni par un agent. Le nom du livrable est fixé par le serveur. Le cœur vérifie enfin que seul `triage` déclare une carte prête ou à préciser, que seul `worker` la livre et que seul `reviewer` rend un verdict de relecture.

### Les garde-fous

| Garde-fou | Comportement |
|---|---|
| **Limites par profil** | Chaque agent a ses propres tours, budget et durée (tableau ci-dessus). Ces limites sont plafonnées par `MAX_TURNS` et `MAX_BUDGET_USD`. Le `max_budget_usd` d'une carte ne peut que **baisser** celui de l'agent Rapport. |
| **Durée maximale** | Une exécution qui dépasse la durée de son profil est arrêtée (le CLI est tué). Elle est clôturée `timeout` au coût de son budget, et la carte prend l'Échec `timeout`. |
| **Plafond quotidien** | Aucune exécution ne démarre si la dépense du jour (UTC) plus le budget de l'agent à lancer dépasse `DAILY_BUDGET_USD` (8 $ par défaut, toutes sources confondues, variable GitHub : réglable sans livrer de code). Le plafond personnel et le plafond de la clé API s'ajoutent à lui (voir [Les plafonds](#les-plafonds)). La dépense est comptée au pire cas : les exécutions en cours comptent pour leur budget, et un coût inconnu vaut le budget. La carte attend sans badge, reçoit un seul commentaire par jour et repart d'elle-même après minuit UTC. |
| **Limite d'usage** | Si le quota d'une source (abonnement ou clé API) est atteint, l'exécution est clôturée `rate_limited` et les cartes de cette source se mettent en pause jusqu'à l'heure de remise à zéro annoncée (15 minutes si elle manque, 24 h au plus). Les cartes de l'autre source continuent. La carte reste « En cours », sans badge, avec un seul commentaire qui donne l'heure de reprise. |
| **Échecs** | `error`, `budget_exceeded`, `max_turns` et `timeout` posent le badge Échec (sauf pour le juge : « Relecture impossible », sans badge). Une carte en Échec n'est jamais relancée avant un acquittement. Chaque échec ajoute un commentaire : la cause (une phrase fixe, jamais un texte d'erreur du SDK), les tours consommés, le coût (« estimé » s'il s'agit du pire cas) et les fichiers déjà produits. |
| **Traçabilité** | Toute exécution clôturée porte un coût et une durée. L'orchestrateur écrit dans le tableau sous l'identité de l'acteur concerné (`triage` pour le verdict, `worker` pour la réalisation, `reviewer` pour la relecture) : le fil dit qui a fait quoi. |
| **Annulation** | Voir ci-dessous. |

### Annuler une exécution

Pour arrêter un agent qui part dans la mauvaise direction, on remet sa carte « À faire » (`move_card(id, "todo")`). C'est la seule exception au verrou : elle n'est permise qu'à `user`, et seulement pour ce déplacement. Tout autre déplacement ou toute modification pendant une exécution reste refusé.

- Dans la même transaction, la carte passe « À faire » et l'exécution est marquée « annulation demandée ». Au passage suivant, l'orchestrateur arrête l'agent et clôt l'exécution `cancelled`, sans badge. La carte garde son fil et les fichiers de son dossier : on la corrige, puis on la relance.
- L'annulation l'emporte toujours, pendant le tri, la réalisation ou la relecture. Si l'agent finit au même moment, la clôture relit la marque dans la transaction qui l'aurait déplacée : la carte reste « À faire », sans critique du juge.
- Remettre la carte « En cours » avant que l'annulation soit traitée est refusé. Deux exécutions ne se chevauchent jamais sur une carte.

### La conversion isolée

`rapport.md` est écrit par un agent qui a lu des pages web : c'est une entrée non fiable, que le serveur fait traiter par ses propres outils. La conversion (`app/orchestrator/conversion.py`) ne doit donc ni lire un fichier hors du dossier de la carte, ni joindre le réseau, ni embarquer de contenu brut :

- **Word** : `pandoc --sandbox` (pandoc ne lit que les fichiers de sa ligne de commande et ne joint pas le réseau) produit le `.docx` directement.
- **PDF** : pandoc produit du Typst, puis `typst compile --root <dossier de la carte> --ignore-system-fonts` produit le PDF. Les chemins de paquets Typst pointent vers un dossier vide.
- Un filtre Lua (`app/orchestrator/no_images.lua`) remplace chaque image par son texte alternatif, retire tout contenu brut (HTML, LaTeX, blocs `{=typst}`) et vide les métadonnées. Depuis l'étape 4, seules les images des graphiques que le serveur vient de dessiner sont admises, par une liste exacte (voir [Les graphiques](#les-graphiques)).
- pandoc reçoit un `--data-dir`, un `HOME` et un `XDG_DATA_HOME` vides, hors du dossier de la carte : un gabarit ou un script déposé par l'agent ne s'exécute pas. Les processus sont lancés sans shell, avec des arguments fixes et un environnement réduit, sans aucun secret.
- `rapport.md` fait 2 Mo au plus, et la conversion dure 60 s au plus : au-delà, le processus est tué et la carte prend l'Échec `error`.
- pandoc 3.14 et Typst 0.15.1 sont épinglés par version et SHA-256, les mêmes dans le `Dockerfile` et la CI (un test vérifie qu'ils concordent). Les tests convertissent un Markdown hostile (`\input{/etc/passwd}`, HTML brut, image hors du dossier ou sur le réseau) et vérifient que le contenu visé n'apparaît pas.

### Télécharger le livrable depuis le Mac

`GET /cards/{id}/deliverable` sert le livrable d'une carte, au format de la carte, en pièce jointe (`carte-<id>.<format>`). La route est protégée par le même gardien que `/mcp`. Sans jeton `user` valide, elle répond 401, avant même de regarder la carte. Elle répond 404 si la carte ou le livrable n'existe pas, et 405 à toute méthode autre que `GET`. Elle ne lit aucun chemin ni aucun paramètre de requête : elle ne peut servir que `rapport.pdf`, `rapport.docx` ou `livrable.md` (format Markdown, dérivé de `rapport.md` par le serveur) du dossier de la carte, s'il est un fichier régulier et non un lien symbolique.

```bash
# Mac : télécharge le livrable de la carte 12 dans le dossier courant (ici carte-12.pdf)
security find-generic-password -s kanban-token-user -w \
  | sed 's/.*/header = "Authorization: Bearer &"/' \
  | curl -fsS -K - -OJ https://2-29-182-174.sslip.io/cards/12/deliverable
```

Le jeton est lu dans le trousseau et passé à `curl` par l'entrée standard, comme ligne de configuration (`-K -`). Il n'apparaît ni à l'écran, ni dans l'historique du shell, ni dans la liste des processus. `-OJ` reprend le nom du fichier donné par le serveur ; `curl` refuse d'écraser un fichier qui existe déjà. `-f` fait échouer la commande sur une erreur (401, 404) sans rien écrire.

### Le retrait de l'ancienne API

Le socle d'origine exposait une API qui lançait, pour une consigne libre, un agent doté de `Bash`, avec sa page web et son propre jeton. Cet agent tournait sous le même utilisateur que le serveur : il pouvait lire les jetons dans son environnement et écrire dans la base du tableau sans passer par ses règles. Cette API, sa page et son jeton sont **supprimés**. Le serveur ne répond qu'à `/health`, `/mcp`, `/cards/{id}/deliverable` et, depuis l'étape 5a, `/api/*` ; toute autre route reçoit 404.

Les jetons HTTP des autres acteurs ont disparu avec elle. `/mcp` n'accepte plus que `KANBAN_TOKEN_USER`, et le serveur démarre avec ce seul jeton. Les agents n'ont plus besoin de jeton, puisqu'ils n'accèdent pas au tableau ; un ancien jeton reçoit 401. Les acteurs `triage`, `worker` et `reviewer` existent toujours dans le tableau, mais seul l'orchestrateur les endosse, en code.

### Architecture de l'orchestrateur

```
app/server.py                 racine : routes, orchestrateur dans le cycle de vie de l'application
app/orchestrator/
  reconciler.py               Orchestrator.reconcile_once() : file, garde-fous, issue de chaque exécution   ┐
  ports.py                    ports AgentRunner et CardFiles, horloge                                       │ noyau pur :
  profiles.py                 profils d'agent, limites du serveur (variables d'environnement)               │ ni os, ni sqlite3,
  prompts.py, prompts/        prompts système versionnés, message utilisateur échappé                       │ ni subprocess,
  results.py                  résultats structurés (TriageResult, ReportResult, ReviewResult)               │ ni SDK
  charts.py                   blocs de graphique : lecture, validation, image ou tableau                    ┘
  sdk_runner.py               adaptateur Claude Agent SDK : options par profil, traduction des messages
  path_guard.py               garde de chemins (hook PreToolUse), fonction pure
  card_files.py               dossiers de cartes, liste des fichiers, livrable
  conversion.py               pandoc et Typst, isolés ; pages en PNG pour le juge
  chart_draw.py               dessin matplotlib, lancé dans un processus séparé
  deliverable_http.py         route du livrable
```

L'orchestrateur appelle le cœur du tableau (`Board`) directement, sans MCP, sous l'identité de l'acteur. Il reste donc soumis aux mêmes règles : machine à états, verrou, permissions par acteur. Des contrats import-linter (`make lint`) vérifient que le noyau de l'orchestrateur est pur, que seul `sdk_runner` importe `claude_agent_sdk`, et que le tableau n'importe jamais l'orchestrateur : le serveur stdio ne peut lancer aucun agent.

Les tests passent par trois seams : un **faux `AgentRunner`** scripté (tri prêt ou à préciser, rapport écrit ou non, plantage, limite d'usage, agent bloqué), une **horloge injectée** (minuit UTC, heure de reprise, durées) et **`reconcile_once()`** appelé directement, sans attente, sur une vraie base SQLite. Les fonctions pures (garde de chemins, options de chaque profil, prompts) ont leurs tests ; la conversion est testée en CI avec les vrais pandoc et Typst.

À l'ouverture, le schéma de la base passe à la version 4 (depuis la version 1, 2 ou 3) en une seule transaction, sans perte de cartes, de commentaires ni d'exécutions : le compte administrateur est créé depuis `ADMIN_EMAIL` et toutes les cartes lui sont rattachées. Une base d'une version future fait refuser le démarrage.

### Limites assumées

Le service n'a que quelques comptes : l'administrateur et des proches invités. Ces limites sont connues et assumées :

- **Usage personnel du jeton d'abonnement.** Le jeton d'abonnement (`CLAUDE_CODE_OAUTH_TOKEN`, obtenu par `claude setup-token`) est réservé à l'usage personnel de l'abonné : seules les cartes de l'administrateur l'utilisent. Les cartes des proches partent avec la clé API (`ANTHROPIC_API_KEY`, facturée à l'usage), et jamais avec l'abonnement (voir [Deux sources de facturation](#deux-sources-de-facturation)). Le quota de l'abonnement est partagé avec Claude Code sur le Mac : le plafond personnel, le plafond quotidien et la pause sur limite d'usage évitent qu'une dérive l'épuise. Si l'usage supplémentaire (*extra usage*) de l'abonnement est activé, la limite d'usage ne bloque plus et la consommation devient payante : les plafonds restent alors la seule protection.
- **`WebFetch` peut faire sortir des données.** Une page piégée peut demander à l'agent d'envoyer le contenu de son dossier vers une URL de son choix. Le dossier ne contient que le travail de la carte : ni la base, ni un secret. Le pare-feu de sortie laisse le web public ouvert en HTTPS : il ferme l'accès aux adresses internes (SSRF), pas cet envoi vers un site public (voir [Le pare-feu de sortie du conteneur](#le-pare-feu-de-sortie-du-conteneur)).
- **L'agent tourne sous le même utilisateur que le serveur.** La protection des fichiers repose sur le hook du SDK et sur l'absence de `Bash`, pas sur le système. Une faille du CLI qui contournerait les hooks donnerait accès à la base et au jeton Claude, présent dans l'environnement du CLI. Le futur rôle Dev, qui aura besoin d'exécuter du code, demandera une isolation par le système (un conteneur par exécution).
- **État en mémoire.** La pause de limite d'usage et le dédoublonnage des commentaires du plafond sont perdus au redémarrage : au pire, une tentative ou un commentaire de plus. Un redémarrage pendant une exécution la clôt en Échec `interrupted`, au coût de son budget, à acquitter.
- **Coût au pire cas.** Une exécution arrêtée (durée maximale, annulation) compte pour tout son budget, faute de connaître son coût réel.
- Le Markdown est servi tel que l'agent l'a écrit, en pièce jointe, jamais affiché par le serveur. L'interface web de l'étape 5 devra l'afficher sans HTML.
- Rien ne limite le débit sur la route du livrable, comme sur `/mcp`. Avec 256 bits d'aléa dans le jeton, l'essai est vain.
- Les valeurs des profils et des plafonds (60 s, 600 s ; 8 $ par jour en tout, 3 $ pour l'administrateur, 1 $ par proche, 5 $ pour la clé API) sont des valeurs de départ, à ajuster d'après les durées et les coûts mesurés.

---

## Serveur MCP Kanban

Un serveur [MCP](https://modelcontextprotocol.io) local, lancé en **stdio** par Claude Code, qui expose un tableau Kanban stocké dans **SQLite**. Depuis Claude Code, on crée une carte Rapport, on la liste, on la lit, on la modifie, on la déplace et on la commente, en langage naturel. Les règles du tableau sont appliquées par le serveur : une valeur hors liste, un déplacement interdit ou une action sur une carte verrouillée reçoit un **refus** avec un message qui explique quoi faire, et rien n'est écrit.

Le serveur stdio ne déclenche jamais d'agent : c'est un simple accès au tableau. Les agents tournent sur le serveur de production (voir [Les agents](#les-agents--orchestrateur-tri-et-agent-rapport-étape-3)).

### Les 6 outils

| Outil | Rôle |
|---|---|
| `list_cards(status?, role?)` | Liste les cartes, par identifiant croissant, avec filtres facultatifs sur le statut et le rôle (lecture seule). |
| `get_card(id)` | Lit une carte et son fil de commentaires, dans l'ordre chronologique (lecture seule). |
| `create_card(role, title, description, params, workflow_override?, max_budget_usd?)` | Crée une carte, placée « À faire ». |
| `update_card(id, changes)` | Modification des champs éditables : `title`, `description`, `params` (fusionnés champ à champ puis revalidés), `workflow_override`, `max_budget_usd`. Jamais le statut ni la phase. |
| `move_card(id, status)` | Déplacement selon la machine à états ; un déplacement interdit renvoie les statuts possibles. |
| `add_comment(id, body)` | Ajoute un commentaire, signé de l'acteur de la connexion. |

Il n'y a volontairement **aucun outil de suppression**, ni d'ouverture ou de clôture d'exécution : un client MCP ne peut ni détruire de données, ni lever un verrou, ni falsifier l'historique des exécutions. La suppression d'une carte n'existe que dans l'API web (étape 5a). Les outils agissent comme le compte administrateur : ils ne voient ni ne touchent les cartes des proches.

**Paramètres d'une carte Rapport** (`role = "report"`) ; `task_type` et `output_format` sont obligatoires, les autres facultatifs depuis l'étape 5a :

| Champ | Valeurs |
|---|---|
| `task_type` (type de tâche) | `create_report`, `benchmark`, `market_study`, `case_study` |
| `subject`, `goal`, `audience` | texte, 1 à 1 000 caractères ; facultatifs (l'agent déduit le sujet du titre et de la description) |
| `depth` | `summary` (par défaut), `in_depth` |
| `output_format` | `md`, `pdf`, `docx` |

Le titre fait au plus 200 caractères, la description, la surcharge de workflow et un commentaire au plus 10 000 ; le budget `max_budget_usd`, s'il est fourni, est strictement positif et fini (vide = limite du serveur).

### La machine à états

Une carte a un **statut** parmi `todo` (À faire), `in_progress` (En cours), `needs_info` (Besoin de précisions), `in_review` (En revue) et `done` (Terminé). Le **déplacement** est le seul moyen de changer de statut :

```
todo         -> in_progress
in_progress  -> needs_info | in_review
needs_info   -> todo | in_progress
in_review    -> done                    validation : user seul (étape 4)
in_review    -> in_progress             rejet : une correction de plus
```

- **Phase.** Une carte « En cours » porte une phase : `triage` à l'entrée par `user`, `work` après un tri « prête », un rejet ou une demande de retouche, `review` après une livraison. Hors de « En cours », elle n'en a pas.
- **« Terminé » réservé à `user`.** Tout autre acteur (`triage`, `worker`, `reviewer`) reçoit un refus, par stdio comme par l'orchestrateur.
- **Rejet et Échec.** Chaque rejet (« En revue » → « En cours ») incrémente `revision_count`. Une carte admet deux corrections : le troisième rejet est accepté, mais il pose le badge **Échec** avec la raison `too_many_rejections`.
- **Échec.** L'Échec est un badge, pas une colonne. Ses raisons sont codifiées : `error`, `budget_exceeded`, `max_turns`, `timeout`, `too_many_rejections`, `interrupted`. Une carte en Échec refuse tout déplacement sauf l'**acquittement** vers `todo` ou `in_progress`, qui efface le badge et remet le compteur à zéro. Avant d'acquitter, on peut relever son budget ou corriger ses paramètres.
- **Modification.** Permise seulement « À faire », « Besoin de précisions » ou en Échec.
- **Verrou.** Une carte qui a une exécution en cours refuse tout déplacement et toute modification, à une exception près : `user` peut la remettre « À faire », ce qui **annule** l'exécution. Au démarrage, le serveur fait le **nettoyage** : toute exécution restée en cours passe en échec et sa carte prend le badge Échec `interrupted` (ou, si son annulation était demandée, est close `cancelled` ; une relecture fait passer sa carte « En revue », sans badge, avec « Relecture interrompue »), pour qu'aucune carte ne reste verrouillée pour toujours.
- `done` est terminal. Toute autre demande reçoit un refus.

### Architecture : un cœur pur, des adaptateurs minces

```
Claude Code / MCP Inspector
        │  JSON-RPC sur stdio (arguments produits par un LLM : non fiables)
        ▼
app/kanban/mcp_server.py      adaptateur MCP : identité lue au lancement, 6 outils, refus → erreurs d'outil
        │
        ▼
app/kanban/board.py           cœur : Board (validation, machine à états, phase, Échec, verrou, annulation, acteur)
app/kanban/model.py           types : modèles Pydantic des cartes, commentaires, exécutions
app/kanban/errors.py          erreurs métier, messages en français
        │  port Store / Transaction
        ▼
app/kanban/sqlite_store.py    adaptateur SQLite : schéma, migration, WAL, transactions, SQL paramétré
        │
        ▼
fichier SQLite (KANBAN_DB)
```

Toutes les règles vivent dans le **cœur**, qui ne connaît ni MCP, ni SQLite, ni le système de fichiers. Les portes d'entrée (MCP stdio, MCP HTTP, l'orchestrateur, demain l'interface web) réutilisent le même cœur, donc les mêmes règles et les mêmes messages.

Garanties, et ce qui les vérifie :

| Garantie | Vérifiée par |
|---|---|
| Le cœur est pur : il n'importe ni `sqlite3`, ni `os`, ni `mcp`, ni aucun adaptateur. | Contrat import-linter (`make lint`). |
| L'acteur vient de la connexion (`KANBAN_ACTOR`, fixé au lancement), jamais d'un argument : aucun outil n'accepte d'auteur. Sans acteur connu, le serveur refuse de démarrer. | Tests de l'adaptateur MCP. |
| Toute règle qui vérifie puis écrit (verrou, transition, compteur, annulation, clôture) tient dans une seule transaction d'écriture (`BEGIN IMMEDIATE`) ; un refus n'écrit rien. Deux ouvertures d'exécution simultanées sur une carte n'en créent qu'une. | Tests sur base fichier, deux connexions concurrentes. |
| Requêtes SQL paramétrées uniquement ; contraintes `CHECK` et index unique en défense en profondeur. | Tests du cœur (titre piégé relu à l'identique). |
| Les cartes et commentaires persistent entre deux lancements ; la base est en mode WAL. | Tests sur base fichier. |
| Rien n'est écrit sur la sortie standard, qui porte le protocole ; seules les erreurs métier traversent vers le modèle, sans SQL ni chemin ni trace. | Revue de sécurité. |

Les tests passent par les interfaces publiques : `Board` sur une base en mémoire (une base neuve par test), `open_board` sur un fichier temporaire, et `create_server` pour l'adaptateur MCP, appelé en mémoire sans stdio.

### Lancer et tester

Prérequis : Python 3.11 ou plus, [uv](https://docs.astral.sh/uv/), et pour `make check` [gitleaks](https://github.com/gitleaks/gitleaks), [pandoc](https://pandoc.org) et [Typst](https://typst.app) (tests de conversion). Depuis la racine du dépôt :

```bash
uv sync                  # installe les dépendances
uv run pytest            # tous les tests
make check               # les contrôles de la CI, dans le même ordre
```

Configuration, par variables d'environnement :

| Variable | Rôle |
|---|---|
| `KANBAN_ACTOR` | **Obligatoire.** L'acteur de la connexion : `user`, `triage`, `worker` ou `reviewer`. Depuis Claude Code, c'est `user`. |
| `KANBAN_DB` | Facultatif. Chemin du fichier SQLite ; par défaut `~/.kanban-agent/kanban.db`, hors du dépôt. Le dossier est créé s'il manque. |

Sans `KANBAN_ACTOR`, le serveur refuse de démarrer, écrit la raison sur la sortie d'erreur et sort avec le code 1 :

```bash
uv run python -m app.kanban
# Acteur inconnu : None. Acteurs connus : user, triage, worker, reviewer.
```

### Inspecter le serveur avec MCP Inspector

[MCP Inspector](https://github.com/modelcontextprotocol/inspector) (Node.js requis) lance le serveur et affiche ses outils dans le navigateur. Avec une base d'essai, pour ne pas toucher au vrai tableau :

```bash
npx @modelcontextprotocol/inspector \
  -e KANBAN_ACTOR=user -e KANBAN_DB=/tmp/kanban-essai.db \
  -- uv run --directory "$PWD" python -m app.kanban
```

Dans l'onglet **Tools**, *List Tools* affiche exactement les 6 outils, chacun avec sa description.

### Brancher le serveur sur Claude Code

Depuis la racine du dépôt, une seule fois :

```bash
claude mcp add kanban --scope user \
  -e KANBAN_ACTOR=user \
  -e KANBAN_DB="$HOME/.kanban-agent/kanban.db" \
  -- "$(command -v uv)" run --directory "$PWD" python -m app.kanban
```

- `--scope user` rend le tableau disponible dans toutes les sessions Claude Code ; sans cette option, il ne l'est que dans le dossier courant.
- `KANBAN_ACTOR=user` fixe l'identité de la connexion : chaque commentaire sera signé `user`. Le modèle ne peut pas la changer.
- `KANBAN_DB` fixe le chemin de la base (ici, la valeur par défaut, écrite explicitement).
- `"$(command -v uv)"` et `"$PWD"` sont remplacés par des chemins absolus à l'enregistrement, pour que Claude Code trouve `uv` et le dépôt quel que soit le dossier où il est lancé.

Vérifier : `claude mcp list` doit indiquer `kanban` connecté ; dans une session, `/mcp` montre ses 6 outils. Puis, en langage naturel :

> Crée une carte benchmark « Hébergeurs VPS européens », au format PDF, pour choisir un hébergeur, à destination de l'équipe technique, en version résumée. Liste les cartes, passe-la en cours, ajoute le commentaire « Comparer aussi les prix IPv4 », puis passe-la en Terminé.

Le dernier déplacement est refusé : depuis « En cours », seuls « Besoin de précisions » et « En revue » sont possibles, et Claude Code l'explique avec le message du serveur. En local, rien ne réalise la carte : seul le tableau de production a un orchestrateur.

Chaque session Claude Code lance son propre processus serveur ; tous partagent le même fichier de base. Les fichiers `*.db` et leurs fichiers WAL sont ignorés par Git.

---

## Le tableau en ligne : MCP HTTP et authentification (étape 2)

Le même tableau, avec le même cœur et les mêmes six outils, est joignable en HTTPS à `https://2-29-182-174.sslip.io/mcp`. Il tourne sur le serveur Hetzner, derrière Caddy, dans le processus qui fait aussi tourner l'orchestrateur et ses agents. Il fallait un tableau partagé, à une adresse réseau, et une identité **prouvée** plutôt que **déclarée**.

```
Claude Code (Mac) ──HTTPS──▶ Caddy :443 ──▶ agent :8000  app/server.py (un seul processus uvicorn)
                                              ├─ /health                     {"ok": true}
                                              ├─ /mcp  ─▶ gardien (jeton → acteur, sinon 401)
                                              │            └─▶ SDK MCP (Host, Origin) ─▶ 6 outils ─▶ cœur ─▶ /data/kanban.db
                                              ├─ /cards/{id}/deliverable ─▶ même gardien ─▶ livrable de la carte
                                              └─ orchestrateur (tâche de fond) ─▶ cœur, en direct, sans MCP ni jeton
```

### Le modèle d'authentification

- **Un jeton, celui de l'utilisateur.** `KANBAN_TOKEN_USER`, rangé dans `.env`. Chaque requête envoie `Authorization: Bearer <jeton>`. Les agents n'en ont pas besoin : ils n'accèdent pas au tableau, et l'orchestrateur appelle le cœur dans le processus.
- **L'acteur est déduit du jeton, et de rien d'autre.** Aucun outil n'a de paramètre d'auteur. Le serveur ne lit aucun en-tête maison ni aucun champ du corps pour savoir qui agit. Un commentaire ajouté par `/mcp` est signé `user`, et un client ne peut pas se faire passer pour un autre acteur en le déclarant.
- **Un gardien unique, avant le protocole.** Un middleware ASGI (`app/kanban/guard.py`) se place devant `/mcp` et devant la route du livrable. Sans jeton, avec un jeton inconnu ou avec un autre schéma que `Bearer`, il répond lui-même `401 {"detail": "Jeton manquant ou invalide."}`. Il le fait sans lire le corps ni appeler le SDK MCP : un anonyme n'atteint jamais le code du protocole. Le jeton reçu est comparé en temps constant (`hmac.compare_digest`), et chaque cause de refus reçoit la même réponse.
- **Aucune exception pour localhost.** Une requête venue de `127.0.0.1` sans jeton valide reçoit 401, comme une autre. Le gardien ignore l'adresse d'origine et `X-Forwarded-For`. Ainsi, un processus du conteneur ou une requête piégée (SSRF) n'obtient aucun privilège : le serveur ne joue pas le « député confus ».
- **Protection du `Host` (DNS rebinding).** Pour une requête authentifiée, le SDK MCP n'accepte que deux en-têtes `Host` : la valeur de `DOMAIN` (ici `2-29-182-174.sslip.io`, transmise telle quelle par Caddy) et `127.0.0.1:8000`. Tout autre `Host` reçoit 421, y compris `localhost:8000`. Une `Origin` de navigateur autre que `https://<DOMAIN>` ou `http://127.0.0.1:8000` reçoit 403. Un site malveillant ne peut donc pas viser le serveur sous un autre nom.
- **Sans état.** Le transport tourne en `stateless_http=True` : chaque requête est authentifiée seule, et aucune session n'est gardée côté serveur. Une identité ne peut pas déborder d'une requête sur la suivante. Cela vaut pour `/mcp` ; l'API web `/api` de l'étape 5a a, elle, des sessions serveur (voir [Les comptes](#les-comptes--invitations-sessions-et-facturation-étape-5a)).
- **Refus de démarrer.** Le serveur refuse de démarrer si le jeton manque, est vide ou fait moins de 32 caractères. Le message nomme la variable, jamais sa valeur :

  ```
  app.kanban.guard.TokenConfigError: Configuration des jetons refusée : KANBAN_TOKEN_USER fait moins de 32 caractères.
  ```

Au démarrage, le serveur nettoie aussi les exécutions restées en cours, au nom de `user`. Les règles du tableau (machine à états, verrou, validation, messages) sont exactement celles du stdio : les deux modes partagent les mêmes outils, écrits une seule fois.

**Choix écartés, et pourquoi.**

| Option | Pourquoi non |
|---|---|
| OAuth 2.1 (prévu par la spécification MCP) | Il faudrait un serveur d'autorisation pour un seul utilisateur. Le `TokenVerifier` du SDK suppose OAuth, et son API n'est pas stable. |
| Une identité déclarée (`KANBAN_ACTOR`, un en-tête `X-Actor`) | Sur un réseau, une identité déclarée peut être usurpée. Le stdio la garde parce que le processus appartient à l'utilisateur. |
| Un jeton par agent, les agents passant par `/mcp` | Un agent lit des pages web non fiables : avec un accès au tableau, une injection de consigne pourrait fausser les cartes. Les agents rendent un résultat structuré, et l'orchestrateur agit pour eux sous leur acteur. |
| Une confiance accordée à localhost | Tout processus du conteneur, y compris un agent détourné, deviendrait `user` sans rien prouver. |
| Des jetons en base, émis et révoqués en ligne | Cela ajoute une surface d'attaque, alors qu'un jeton fixe suffit. La rotation passe par `.env` et un redémarrage. |

### Générer le jeton (sur le Mac, rangé dans GitHub)

Le `.env` du serveur n'est jamais édité à la main : le workflow de déploiement le fabrique à partir des **secrets GitHub** du dépôt (voir [Mise en production](#mise-en-production-github-actions)). Le jeton est une valeur aléatoire de 64 caractères hexadécimaux, générée par `openssl rand -hex 32`. Un secret GitHub ne se relit pas, et le jeton sert aussi à Claude Code sur le Mac : on le génère donc dans le trousseau macOS, puis on le copie vers GitHub, sans jamais l'afficher :

```bash
# Mac : le jeton user, dans le trousseau puis dans le secret
security add-generic-password -U -s kanban-token-user -a "$USER" -w "$(openssl rand -hex 32)"
security find-generic-password -s kanban-token-user -w | gh secret set KANBAN_TOKEN_USER
```

Un `.env` au jeton vide ou trop court fait refuser le démarrage : `/health` ne répond pas et le job de déploiement échoue.

### Changer le jeton (rotation)

Si le jeton a fuité, régénère-le dans le trousseau et dans son secret (commandes ci-dessus), puis relance le dernier déploiement : le `.env` est réécrit et le conteneur recréé (le jeton n'est lu qu'au démarrage).

```bash
# Mac
gh run rerun "$(gh run list --workflow deploy.yml --branch main --limit 1 --json databaseId -q '.[0].databaseId')"
```

GitHub ne relance pas un run de plus de 30 jours : dans ce cas, déclenche un nouveau déploiement par un commit sur `main` (`git commit --allow-empty -m "chore: redéploiement"`, via une PR).

Après le redémarrage, l'ancien jeton reçoit 401 et le nouveau est accepté. Refais ensuite le branchement de Claude Code ci-dessous.

### Brancher Claude Code sur le tableau de production (sur le Mac)

Récupère le jeton `user` dans une variable du shell, sans l'afficher ni le laisser dans l'historique :

```bash
# Mac : lit le jeton user dans le trousseau
export KANBAN_TOKEN_USER="$(security find-generic-password -s kanban-token-user -w)"
```

Puis enregistre le serveur, une seule fois :

```bash
# Mac
claude mcp add --transport http --scope user kanban https://2-29-182-174.sslip.io/mcp \
  --header "Authorization: Bearer $KANBAN_TOKEN_USER"
```

Le shell remplace `$KANBAN_TOKEN_USER` par le jeton à l'enregistrement. On peut aussi taper le jeton à la place de `<jeton user>` dans `--header "Authorization: Bearer <jeton user>"`, mais il resterait dans l'historique du shell. `--scope user` range la configuration dans `~/.claude.json`, hors de tout dépôt, pour toutes les sessions Claude Code. Vérifier : `claude mcp list` doit indiquer `kanban` connecté, et `/mcp` dans une session montre les six outils. Les commentaires écrits par Claude Code sont signés `user`.

Ce serveur porte le même nom (`kanban`) que le serveur stdio de l'étape 1. Pour passer de l'un à l'autre, retire d'abord l'ancien avec `claude mcp remove kanban --scope user`. Fais de même après une rotation du jeton.

**Variante sans secret dans un fichier.** Le bloc ci-dessous décrit le même serveur pour un fichier `.mcp.json`, mais lit le jeton dans la variable d'environnement `KANBAN_TOKEN_USER` au lancement de Claude Code :

```json
{
  "mcpServers": {
    "kanban": {
      "type": "http",
      "url": "https://2-29-182-174.sslip.io/mcp",
      "headers": { "Authorization": "Bearer ${KANBAN_TOKEN_USER}" }
    }
  }
}
```

Copie ce bloc dans un fichier `.mcp.json` à la racine du projet où tu veux le tableau, et lance `claude` depuis un shell où `KANBAN_TOKEN_USER` est définie. Le fichier ne contient aucun secret : il peut être partagé ou commité, pas le jeton. Ce dépôt ne fournit ni `.mcp.json` ni fichier d'exemple, seulement ce bloc : un `.mcp.json` ici serait chargé d'office par Claude Code dans chaque session ouverte dans le dépôt.

**Vérifier à la main** (Mac) : sans jeton, le serveur répond 401. Avec le jeton, il liste les six outils :

```bash
curl -i https://2-29-182-174.sslip.io/mcp -X POST -H "Content-Type: application/json" -d '{}'
curl https://2-29-182-174.sslip.io/mcp \
  -H "Authorization: Bearer $KANBAN_TOKEN_USER" \
  -H "Content-Type: application/json" -H "Accept: application/json, text/event-stream" \
  -d '{"jsonrpc": "2.0", "id": 1, "method": "tools/list"}'
```

### La base : un volume à part, et sa sauvegarde

En production, la base vit dans `/data/kanban.db` (`KANBAN_DB`). `/data` est le volume Docker nommé `kanban-data`, qui appartient à l'utilisateur non-root `app` du conteneur. Elle survit à `docker compose up -d --build` et à `docker compose down`, mais pas à `docker compose down -v`. Elle est rangée hors de `/work`, le dossier où travaillent les agents.

La sauvegarde est automatique : le workflow **Backup** (`.github/workflows/backup.yml`) tourne chaque nuit à 03:17 UTC, et à la demande (`gh workflow run backup.yml`). Il demande au serveur une copie par `.backup` de `sqlite3`, cohérente même en mode WAL et serveur démarré. Il vérifie que c'est bien une base SQLite, la **chiffre avec `age`**, puis la range comme artefact du run, gardé 90 jours. Lance-la à la main avant un déploiement qui change le schéma.

Le chiffrement utilise la clé **publique** de la variable `BACKUP_AGE_RECIPIENT`. La clé **privée** n'est que dans le trousseau du Mac (`kanban-backup-age`) : GitHub conserve les sauvegardes sans pouvoir les lire, même si le compte est volé. Une sauvegarde contient tout le tableau, mais aucun jeton.

```bash
# Mac : créer la paire de clés, une seule fois (brew install age)
security add-generic-password -s kanban-backup-age -a "$USER" -w "$(age-keygen 2>/dev/null | grep '^AGE-SECRET-KEY-')"
gh variable set BACKUP_AGE_RECIPIENT --body "$(security find-generic-password -s kanban-backup-age -w | age-keygen -y)"
```

> ⚠️ Perdre la clé privée, c'est perdre toutes les sauvegardes. Garde-en une copie hors du Mac (gestionnaire de mots de passe).

Pour restaurer (opération rare et volontairement manuelle) : télécharge l'artefact, déchiffre-le sur le Mac, copie-le sur le serveur, puis arrête le service, écrase la base avec `.restore` et relance. Au redémarrage, le serveur met le schéma à niveau si besoin et nettoie les exécutions restées en cours :

```bash
# Mac : télécharger et déchiffrer la sauvegarde d'un run Backup
gh run download <id du run> --dir /tmp/sauvegarde
age -d -i <(security find-generic-password -s kanban-backup-age -w) \
  -o ~/sauvegardes/kanban.db /tmp/sauvegarde/*/kanban-*.db.age
scp ~/sauvegardes/kanban.db agent:~/sauvegardes/kanban-a-restaurer.db
```

```bash
# Serveur, dans ~/kanban-agent
docker compose stop agent
docker compose run --rm --no-deps -v ~/sauvegardes/kanban-a-restaurer.db:/restore.db:ro \
  agent sqlite3 /data/kanban.db ".restore /restore.db"
docker compose up -d
```

### Lancer le serveur HTTP en local (sans Docker)

```bash
export KANBAN_DB=/tmp/kanban-essai.db WORK_ROOT=/tmp/kanban-work DAILY_BUDGET_USD=1
export KANBAN_TOKEN_USER=$(openssl rand -hex 32)
export ADMIN_EMAIL=moi@example.org FIREBASE_PROJECT_ID=kanban-essai FIREBASE_API_KEY=cle-firebase-essai
uv run uvicorn app.server:create_app --factory --host 127.0.0.1 --port 8000
```

Sans `ADMIN_EMAIL`, `FIREBASE_PROJECT_ID` ou `FIREBASE_API_KEY`, le serveur refuse de démarrer. Sans `WEB_DIST`, l'interface n'est pas servie (`/` répond 404) ; pour l'essayer en local, voir [Développement local](#développement-local). Vise `http://127.0.0.1:8000/mcp`, et non `localhost:8000` : ce `Host` n'est pas autorisé. Attention : l'orchestrateur démarre avec le serveur, et passer une carte « En cours » lance de vrais agents, sur le compte Claude de ta session. D'où une base d'essai et un plafond quotidien bas ; pandoc et Typst doivent être installés pour les formats PDF et Word.

Les tests (`make check`, et la CI) n'appellent jamais Claude : ils passent un faux runner à `create_app`. Ils couvrent le gardien seul, l'application composée (refus de démarrer, `Host`, route du livrable, nettoyage, routes retirées en 404) et un test de bout en bout, qui démarre un vrai uvicorn et s'y connecte avec le client MCP officiel et le jeton `user`.

### Risques acceptés à cette étape

- Le jeton `user` est rangé en clair dans `~/.claude.json` sur le Mac.
- Rien ne limite le débit sur `/mcp` : un attaquant peut essayer des jetons sans frein. Avec 256 bits d'aléa par jeton, l'essai est vain.
- Une `Origin` de navigateur non autorisée (MCP Inspector sur `http://localhost:6274`, par exemple) est refusée en 403. Claude Code n'envoie pas d'`Origin`.

Les limites propres aux agents sont dans [Limites assumées](#limites-assumées).

---

## Déploiement sur Hetzner (Docker + GitHub Actions)

Le serveur tourne dans un conteneur Docker, derrière **Caddy** (HTTPS automatique), sur un serveur **Hetzner Cloud**, déployé par GitHub Actions.

```
Internet ──HTTPS──▶ Caddy :443 ──réseau Docker interne──▶ agent :8000 (Starlette : tableau, livrable, orchestrateur)
                                                              │
                                                              ├─ /data/kanban.db         base du tableau (volume kanban-data)
                                                              ├─ /work/cards/<id>/       dossiers de cartes (volume agent-work)
                                                              └─ appelle Claude (CLI du Claude Agent SDK)
                                                                   └─▶ proxy :3128 ──:443 seul──▶ Internet (seule sortie de l'agent)
```

### Contenu du projet

| Fichier | Rôle |
|---|---|
| `app/server.py` | La racine : `/health`, le tableau (`/mcp`), l'API web (`/api`), la route du livrable et l'orchestrateur, dans un seul processus lancé par `uvicorn app.server:create_app --factory` |
| `app/kanban/` | Le tableau : cœur (cartes et comptes), stockage SQLite, adaptateurs MCP, gardien |
| `app/identity/` | Le vérificateur du jeton d'identité Firebase, derrière un port |
| `app/web/` | L'API `/api`, son gardien de session, et le service de l'interface (`static.py` : fichiers construits, CSP, `/app-config.json`) |
| `web/` | L'interface web : React et TypeScript, construite par Vite dans `web/dist/`, tests Vitest, capture de bout en bout (`web/e2e/`) |
| `scripts/e2e_server.py` | Le serveur de bout en bout local (faux vérificateur, jamais dans l'image) |
| `app/orchestrator/` | L'orchestrateur, les profils et prompts des agents, l'adaptateur SDK, la conversion, la route du livrable |
| `Dockerfile` | Étape Node (build du front), puis image Python, pandoc et Typst épinglés, utilisateur non-root, healthcheck ; l'image finale ne contient que les fichiers construits du front |
| `docker-compose.yml` | L'agent (non exposé, sur le réseau `interne` seul) + Caddy (seul à écouter sur 80/443) + le proxy de sortie (non exposé) ; volumes `kanban-data` (base) et `agent-work` (dossiers de cartes) |
| `app/egress/proxy.py` | Le proxy de sortie (pare-feu) : `CONNECT` vers 443 seul, adresses non globales refusées, une ligne de log par refus |
| `scripts/egress_probe.py`, `scripts/egress_stack_check.py` | Les sondes du pare-feu, lancées dans le conteneur `agent` au déploiement et par le job CI `pare-feu` |
| `Caddyfile` | Reverse proxy + certificat HTTPS automatique |
| `.env.example` | Les variables à remplir (identifiants Claude, administrateur, projet Firebase, domaine, plafonds, jeton du tableau) |

Garde-fous en place : jeton obligatoire sur `/mcp` et sur le livrable, session obligatoire sur `/api`, isolation des cartes par compte, limites de tours, de budget et de durée par agent, plafonds quotidien, personnel et de la clé API, une exécution à la fois, un dossier par carte, agents sans `Bash`, conteneur non-root, limite de RAM/CPU, serveur jamais exposé en direct, sortie de l'agent par le seul proxy de sortie.

---

### Étape 1 — Tester en local

Prérequis : Docker Desktop (ou Docker Engine) installé.

```bash
cp .env.example .env
# Édite .env : CLAUDE_CODE_OAUTH_TOKEN (tes cartes), ANTHROPIC_API_KEY (facultative, cartes des proches),
# ADMIN_EMAIL, FIREBASE_PROJECT_ID et FIREBASE_API_KEY (obligatoires), DOMAIN=localhost,
# et KANBAN_TOKEN_USER (openssl rand -hex 32, sinon le serveur refuse de démarrer)
docker compose up --build
```

Dans un autre terminal (`-k` car en local Caddy utilise un certificat auto-signé) :

```bash
curl -k https://localhost/health
curl -k -i https://localhost/cards/1/deliverable
```

Le premier répond `{"ok": true}`. Le second répond `401` : sans le bon jeton, rien ne passe. C'est voulu.

---

### Mise en production (GitHub Actions)

**La production ne se modifie que par le pipeline.** On pousse dans `main`, la CI (`make check`) passe, puis `.github/workflows/deploy.yml` déploie **ce commit précis**. Aucun poste n'a besoin d'accès au serveur : ni pour l'installer, ni pour le déployer, ni pour changer un secret.

```
push main ──▶ CI verte ──▶ Deploy (workflow_run) ──ssh, clé bridée──▶ /home/deploy/bin/kanban-deploy <sha>
                                │  stdin : jeton GitHub éphémère + .env                │
                                │                                                      ├─ vérifie le SHA (commit de main)
                                │                                                      ├─ git fetch avec le jeton éphémère
                                │                                                      ├─ écrit .env (noms de .env.example)
                                │                                                      └─ server-deploy.sh du commit :
                                │                                                         checkout, compose up --build, /health, sondes du pare-feu
```

Les choix, et pourquoi :

- **Une clé bridée** : l'utilisateur `deploy` est dans le groupe `docker`, ce qui équivaut à root. La clé confiée à GitHub a donc une **commande forcée** (`restrict,command="/home/deploy/bin/kanban-deploy"`) : ni shell, ni tunnel. Volée, elle ne permet que de redéployer un commit qui est déjà dans `main`.
- **Aucune clé GitHub permanente sur le serveur** : il lit le dépôt avec le jeton éphémère du job (`contents: read`), passé par stdin et jamais écrit sur disque.
- **Le `.env` vient des secrets GitHub** : seuls les noms déclarés dans `.env.example` sont acceptés.
- **Aucune action tierce** dans le job qui manipule ces secrets, et l'empreinte du serveur est figée (`DEPLOY_KNOWN_HOSTS`).
- **La prod ne recule jamais** : deux fusions rapprochées lancent deux CI qui peuvent finir dans le désordre. Le serveur retient le dernier commit déployé (`~/.kanban-deployed`) et ignore tout commit plus ancien. Le même commit reste accepté (relancer après un changement de secret).
- **Pas de retour arrière automatique** : si `/health` ne répond pas, ou si une sonde du pare-feu échoue, le job échoue. On revient en arrière par `git revert` sur `main`, qui repasse par la CI.

#### Étape 2 — Créer le serveur avec cloud-init

Dans la console Hetzner Cloud → **Add Server** :

1. **Location** : Falkenstein ou Nuremberg (Allemagne). **Image** : Ubuntu 24.04. **Type** : un petit serveur **x86** (2 vCPU / 4 Go de RAM). Choisis x86 : le binaire Claude Code embarqué par le SDK y est plus sûr, et pandoc et Typst sont épinglés pour x86_64.
2. **Firewalls** : règles entrantes TCP 22, 80 et 443. Utilise le **firewall Hetzner** : Docker modifie iptables, et un port publié par Docker passe à travers `ufw`.
3. **Cloud config** : colle le contenu de [`deploy/cloud-init.yml`](deploy/cloud-init.yml). Au premier démarrage, le serveur crée l'utilisateur `deploy`, installe Docker depuis le dépôt officiel, interdit root et les mots de passe en SSH, et n'autorise qu'une clé : celle de GitHub Actions, bridée.
4. Crée le serveur et note son **adresse IPv4**.

Le fichier ne contient que du public (la clé **publique** de GitHub Actions). Le point d'entrée `kanban-deploy` y est une copie exacte de `scripts/deploy-hook.sh`, vérifiée par les tests.

#### Étape 3 — Les secrets et variables du dépôt

| Nom | Type | Contenu |
|---|---|---|
| `DEPLOY_SSH_KEY` | secret | La clé privée de GitHub Actions (sa clé publique est dans `deploy/cloud-init.yml`) |
| `DEPLOY_HOST` | secret | `deploy@IP_DU_SERVEUR` |
| `DEPLOY_KNOWN_HOSTS` | secret | L'empreinte du serveur, une ligne `known_hosts` |
| `CLAUDE_CODE_OAUTH_TOKEN` | secret | Le jeton d'abonnement : cartes de l'administrateur seulement |
| `ANTHROPIC_API_KEY` | secret | La clé API : cartes des proches. Facultative ; lue au démarrage seulement (voir [Deux sources de facturation](#deux-sources-de-facturation)) |
| `ADMIN_EMAIL` | variable | L'adresse vérifiée de l'administrateur (obligatoire) |
| `FIREBASE_PROJECT_ID` | variable | L'identifiant du projet Firebase (obligatoire, non secret) |
| `FIREBASE_API_KEY` | variable | La clé d'API Web de l'application Firebase (obligatoire, non secrète ; voir [Configurer Firebase pour l'interface](#configurer-firebase-pour-linterface)) |
| `KANBAN_TOKEN_USER` | secret | Voir [Générer le jeton](#générer-le-jeton-sur-le-mac-rangé-dans-github) |
| `DOMAIN` | variable | Ton domaine, ou l'IP avec des tirets + `.sslip.io` (ex. `203-0-113-42.sslip.io`) |
| `MAX_TURNS`, `MAX_BUDGET_USD` | variables | Les plafonds des profils d'agent (20 tours et 0,50 $ par défaut) |
| `DAILY_BUDGET_USD` | variable | Le plafond quotidien absolu, toutes sources confondues (8 $ par défaut) |

```bash
# Mac : quelques exemples (les valeurs ne s'affichent pas)
gh variable set DOMAIN --body "203-0-113-42.sslip.io"
gh variable set DAILY_BUDGET_USD --body "8"
echo "deploy@203.0.113.42" | gh secret set DEPLOY_HOST
```

L'empreinte du serveur (`DEPLOY_KNOWN_HOSTS`) : relève-la dans la **console web** Hetzner (bouton `>_`, `cat /etc/ssh/ssh_host_ed25519_key.pub`), et non par le réseau, pour être sûr de figer la bonne machine. Écris-la sous la forme `IP ssh-ed25519 AAAA…`.

Les secrets et variables absents de ce tableau (ceux de l'ancienne API et des anciens jetons d'acteur) ne servent plus : `gh secret list` et `gh variable list` les montrent, `gh secret delete <nom>` les retire.

#### Étape 4 — Premier déploiement

Pousse sur `main`, ou relance le dernier déploiement : `gh run rerun <id du dernier run Deploy>`. Le premier passage clone le dépôt dans `~/kanban-agent`, écrit le `.env` et démarre les conteneurs. Le job se termine en vert quand `/health` répond en HTTPS :

```bash
curl https://203-0-113-42.sslip.io/health
```

Pour vérifier la chaîne complète : crée une carte Rapport au format PDF depuis Claude Code, passe-la « En cours », attends qu'elle arrive « En revue » (une à quelques minutes), puis télécharge son PDF (voir [Télécharger le livrable](#télécharger-le-livrable-depuis-le-mac)).

#### Changer de serveur

Le workflow ne contient aucune adresse : un nouveau serveur se crée avec le même `deploy/cloud-init.yml` (étape 2), puis on met à jour `DEPLOY_HOST`, `DEPLOY_KNOWN_HOSTS` et, avec `sslip.io`, la variable `DOMAIN` (la nouvelle IP change l'URL : rebranche Claude Code). Les données ne suivent pas toutes seules : restaure la dernière sauvegarde de la base (voir plus haut) avant de supprimer l'ancien serveur. Les dossiers de cartes (`agent-work`) ne sont pas sauvegardés. Le projet Compose porte un nom fixe (`name: agent-hetzner`) : les volumes ne dépendent pas du nom du dossier.

---

### Au quotidien

| Action | Comment |
|---|---|
| Déployer une modification | fusionner dans `main` : la CI verte déclenche le déploiement |
| Revenir à une version | `git revert <commit>` sur `main`, puis push |
| Changer un secret, le jeton ou le plafond quotidien | `gh secret set …` ou `gh variable set …`, puis relancer le dernier run Deploy |
| Changer un plafond personnel ou celui de la clé API | `PATCH /api/admin/users/{id}` ou `PATCH /api/admin/settings`, sans redémarrage |
| Suivre un déploiement | `gh run watch`, ou l'onglet Actions du dépôt |
| Vérifier la prod | `curl https://<DOMAIN>/health` |
| Lire les logs | `gh workflow run logs.yml`, puis `gh run view --log` ; refus du proxy : voir [Lire les refus du proxy](#lire-les-refus-du-proxy) |
| Sauvegarder la base | automatique chaque nuit ; à la demande : `gh workflow run backup.yml` |
| Récupérer un livrable | voir [Télécharger le livrable](#télécharger-le-livrable-depuis-le-mac) |

Les volumes (`/work`, sessions, base du tableau, certificats) survivent aux déploiements.
`docker compose down -v` les **supprime**, tableau compris.

---

### Sécurité et coûts : à lire

- **Limite de dépense** : avant de poser la clé API, fixe une limite mensuelle (20 $) dans la console Anthropic. Le plafond quotidien (`DAILY_BUDGET_USD`) borne la dépense par jour, toutes sources confondues ; les plafonds personnels et celui de la clé API bornent chaque compte et l'ensemble des proches ; `MAX_BUDGET_USD` borne chaque agent.
- **Le jeton `user` est ta seule protection** sur `/mcp` et sur les livrables : long, aléatoire, jamais dans le code ni affiché. Sur `/api`, c'est la session, ouverte sur invitation. `FIREBASE_API_KEY` n'est pas un secret : le navigateur la reçoit.
- **Le pare-feu de sortie** limite l'agent au web public en HTTPS : aucune adresse interne, aucun autre port. Il ne ferme pas l'envoi vers un site public (voir [Le pare-feu de sortie du conteneur](#le-pare-feu-de-sortie-du-conteneur)).
- **Les agents n'ont pas `Bash`** et leurs outils de fichiers sont confinés au dossier de leur carte. Ils tournent toutefois dans le conteneur, sous le même utilisateur que le serveur, avec les identifiants Claude dans leur environnement : voir [Limites assumées](#limites-assumées).
- Les dossiers de cartes (`/work/cards/`) sont conservés entre deux tentatives et grossissent avec le temps. Purge de temps en temps ceux des cartes terminées (`docker compose exec agent sh -c 'rm -rf /work/cards/<id>'`).

### Pour aller plus loin

1. Une restauration testée régulièrement : une sauvegarde qu'on n'a jamais restaurée reste une hypothèse.
2. Un conteneur **par exécution** (modèle éphémère) pour une isolation par le système, nécessaire au futur rôle Dev.
3. Observabilité : variables OpenTelemetry (`CLAUDE_CODE_ENABLE_TELEMETRY=1`, etc.).

Doc de référence : <https://code.claude.com/docs/en/agent-sdk/hosting>
