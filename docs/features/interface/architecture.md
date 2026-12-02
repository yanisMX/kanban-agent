# Architecture : interface web du Kanban (étape 5b)

Status: approved

Spec : [spec.md](spec.md) (approuvée, 61 stories, 36 critères) ; décisions : [../kanban-etape-5-interface/decisions.md](../kanban-etape-5-interface/decisions.md) (Q0 à Q17) ; contrat de l'API : [../comptes/spec.md](../comptes/spec.md), « Contrat de l'API » ; menaces des comptes : [../comptes/architecture.md](../comptes/architecture.md) (C1 à C30) ; maquette : `prototype/interface/maquette-v5.html` ; skill `frontend` de l'usine.

Base relue : branche `feature/interface`, HEAD `b1b8d8d`.

## Plan

Le front est une application React d'une page, construite par Vite dans `web/dist/`. Le serveur la sert sur la même origine que `/api`. Le serveur ne gagne qu'un module : `app/web/static.py` (fichiers construits, retour sur `index.html`, CSP, `/app-config.json`). Aucune route métier nouvelle.

```
navigateur ──HTTPS──▶ caddy ──▶ app/server.py (create_app)
                                  ├─ /health, /api/*, /mcp, /cards/{id}/deliverable   (inchangés)
                                  └─ /{path:path} ─▶ web.static.create_web_app(dist, config)
                                        ├─ GET /app-config.json  → {apiKey, authDomain, projectId}
                                        ├─ GET /assets/<fichier> → fichier ou 404 (jamais index.html)
                                        ├─ GET préfixe réservé (/mcp…, /health…, /cards/…) → 404
                                        ├─ GET autre chemin → index.html (nonce de style par réponse)
                                        └─ autre verbe → 404 {"detail": "Introuvable."} (comme avant)
```

```
web/src/main.tsx (racine de composition : fetch, Firebase, enregistrement de fichier)
  └─ <App fetch identity saveFile />            ← seam 2
       ├─ api/client.ts   createApiClient(fetch, onUnauthorized)  (seul module qui parle à /api)
       ├─ identity/firebase.ts  (chargé par import() dynamique, à la connexion seulement)
       ├─ routing.ts      /connexion, /, /cartes/{id}, /administration, autre → introuvable
       ├─ domain/*        fonctions pures : colonnes, pastilles, actions, formulaire, libellés
       ├─ hooks/usePolling.ts  une minuterie, 5 s, onglet visible seulement
       └─ pages/, board/, layout/, components/ui/ (shadcn copiés)
```

Emplacement : le front vit dans `web/` à la racine du dépôt. Le dossier construit est `web/dist/` en local, `/app/web-dist` dans l'image (`ENV WEB_DIST=/app/web-dist`).

Pourquoi ces modules :
- **Un seul client de l'API** (`createApiClient`) : il cache `fetch`, les chemins, `credentials: "same-origin"`, la traduction `{error, detail}` en `ApiError` et le signal 401. Tout le reste l'appelle. Le faux `fetch` des tests le traverse : le test vérifie aussi le client.
- **L'identité derrière un port** (`Identity`) : deux adaptateurs (Firebase, faux des tests). Firebase est chargé par `import()` : il sort du paquet principal (budget de 200 Ko) et ne tourne que sur la page de connexion.
- **Le domaine du front est pur** (`domain/*`) : regroupement des colonnes, pastilles, actions permises, validation du formulaire. Ces règles d'affichage restent en un seul endroit. Elles ne décident rien : le serveur tranche.
- **Pas de bibliothèque de cache ni de routeur** : un hook de rafraîchissement et un petit routeur sur l'API History suffisent pour 4 vues (budget, moins de dépendances).
- **`static.py` séparé de `api.py`** : il ne touche ni au tableau ni aux sessions. Les routes existantes ne passent pas par lui (critère 5).

### Seams retenus

| Seam | Adaptateurs | Couvre |
|------|-------------|--------|
| **Seam 1 — `create_app(env, runner=, clock=, verifier=)`** + `TestClient(base_url="https://<DOMAIN>")` | faux dossier construit dans `tmp_path` (`WEB_DIST`) | service de `index.html` et des fichiers, chemins hostiles, en-têtes et CSP, nonce, `/app-config.json`, refus de démarrer, non-régression des routes existantes. Entrée exposée (F-014) des refus du serveur. |
| **Seam 2 — `<App fetch={faux} identity={faux} saveFile={faux} />`** rendu par Vitest + Testing Library | `web/tests/fakes/http.ts` (réponses du contrat, journal des requêtes), `fakes/identity.ts`, `vi.useFakeTimers`, `document.visibilityState`, `matchMedia` | connexion, session, tableau, rafraîchissement, mouvement, tiroir, actions, création, administration, mobile, accessibilité. Entrée exposée (F-014) des refus du front (formulaire, rejet sans commentaire, page d'administration). |
| Seam 2b — `createFirebaseIdentity(fetch)` avec `vi.mock("firebase/app")`, `vi.mock("firebase/auth")` | SDK simulé | **Raison** : seul code qui touche au SDK de Firebase ; la persistance en mémoire et la déconnexion après le jeton (I2) ne se voient pas par le seam 2. Comme `FirebaseVerifier` côté serveur. |
| **Seam 3 — bout en bout léger** : `scripts/e2e_server.py` (vrai serveur, HTTPS local, faux vérificateur) + `web/e2e/capture.mjs` (Playwright hors du dépôt) | bureau 1440 × 900, iPhone 13 | violations de CSP, erreurs JavaScript, débordement à 390 px, CLS < 0,1 sur 30 cartes, aucune animation sous `reduce`. Lancé à l'intégration, pas dans `make check`. |
| Seam 7 — fichiers du dépôt (pytest : texte, JSON, `make -n`, ESLint par `npx`) | — | outillage (ticket 00), budget du paquet, fixture du contrat. |

Temps : `vi.useFakeTimers({ shouldAdvanceTime: true })` ; fuseau `TZ=UTC` dans la configuration de Vitest. Les montants en français contiennent une espace insécable : les tests les cherchent par expression régulière.

### Fichiers touchés (liste fermée)

Serveur : `app/web/static.py` (nouveau), `app/server.py`.

Outillage (ticket 00) : `Makefile`, `pyproject.toml` (`[tool.mypy] files` + `scripts`), `.github/workflows/ci.yml`, `.github/workflows/deploy.yml`, `Dockerfile`, `.dockerignore`, `.gitignore`, `.gitleaks.toml`, `.env.example`, `scripts/web_budget.py`, `web/package.json`, `web/package-lock.json`, `web/.nvmrc`, `web/tsconfig.json`, `web/vite.config.ts`, `web/eslint.config.js`, `web/index.html`, `web/components.json`.

Front : `web/src/main.tsx`, `web/src/App.tsx`, `web/src/api/types.ts`, `web/src/api/client.ts`, `web/src/routing.ts`, `web/src/identity/types.ts`, `web/src/identity/firebase.ts`, `web/src/auth/pendingEmail.ts`, `web/src/domain/labels.ts`, `web/src/domain/board.ts`, `web/src/domain/actions.ts`, `web/src/domain/cardForm.ts`, `web/src/hooks/usePolling.ts`, `web/src/hooks/useMediaQuery.ts`, `web/src/pages/SignInPage.tsx`, `web/src/pages/BoardPage.tsx`, `web/src/pages/AdminPage.tsx`, `web/src/pages/NotFoundPage.tsx`, `web/src/board/Board.tsx`, `web/src/board/Column.tsx`, `web/src/board/CardTile.tsx`, `web/src/board/AgentWorking.tsx`, `web/src/board/CardDrawer.tsx`, `web/src/board/Thread.tsx`, `web/src/board/RunsPanel.tsx`, `web/src/board/CardActions.tsx`, `web/src/board/CardForm.tsx`, `web/src/layout/TopBar.tsx`, `web/src/layout/AccountMenu.tsx`, `web/src/layout/LiveRegion.tsx`, `web/src/lib/utils.ts`, `web/src/styles/index.css`, `web/src/components/ui/button.tsx`, `web/src/components/ui/sheet.tsx`, `web/src/components/ui/alert-dialog.tsx`, `web/src/components/ui/dropdown-menu.tsx`, `web/src/components/ui/collapsible.tsx`, `web/src/components/ui/input.tsx`, `web/src/components/ui/textarea.tsx`, `web/src/components/ui/label.tsx`.

Bout en bout (ticket 11) : `scripts/e2e_server.py`, `web/e2e/capture.mjs`.

Tests : `tests/test_web_tooling.py`, `tests/test_web_budget.py`, `tests/test_web_static.py`, `tests/test_web_contract.py`, `tests/test_e2e_server.py`, `web/tests/setup.ts`, `web/tests/fakes/*`, `web/tests/*.test.ts(x)`.

### Tests existants dont l'attente change (spec, pas affaiblissement)

- Ticket 01 : `FIREBASE_API_KEY` devient obligatoire. Les aides d'environnement de `create_app` l'ajoutent, avec une valeur qui ne ressemble pas à une clé Google (`cle-firebase-de-test`, sinon gitleaks signale `AIza…`) : `tests/api_fakes.py`, `test_accounts_migration.py`, `test_deliverable.py`, `test_kanban_methods.py`, `test_retraits.py`, `test_server_e2e.py`, `test_server_orchestrator.py`, `test_server.py`, et tout fichier qui appelle `create_app(` (`test_api_schedule.py`, `test_hardening.py`, `test_orchestrator_queue.py`, à vérifier).
- `test_retraits.py` attend 404 sur `GET /` : l'attente reste vraie, car ces tests ne posent pas `WEB_DIST`.
- `test_socle.py` : `check` lance encore les portes Python dans l'ordre, puis pytest ; les nouvelles étapes s'ajoutent.

## Interfaces

### `app/web/static.py` (serveur)

```python
class WebConfigError(ValueError): ...  # message qui nomme la variable, jamais la valeur


def load_public_config(env: Mapping[str, str], project_id: str) -> dict[str, str]:
    """{"apiKey", "authDomain", "projectId"} ; WebConfigError si FIREBASE_API_KEY manque ou est invalide,
    ou si FIREBASE_AUTH_DOMAIN est invalide."""


def create_web_app(dist: Path | None, public_config: Mapping[str, str]) -> ASGIApp:
    """Application de la dernière route. dist None : tout chemin hors /app-config.json répond 404
    comme avant. WebConfigError si dist n'a pas d'index.html ou pas d'emplacement de nonce."""
```

Règles :
- `FIREBASE_API_KEY` : obligatoire, `^[A-Za-z0-9_-]{10,100}$`. `FIREBASE_AUTH_DOMAIN` : facultatif, défaut `<projectId>.firebaseapp.com`, nom d'hôte en minuscules avec au moins un point (`^([a-z0-9]([a-z0-9-]{0,61}[a-z0-9])?\.)+[a-z]{2,63}$`). Ces valeurs entrent dans un en-tête : aucune espace, aucun `;`, aucune apostrophe (I9).
- `index.html` est lu une fois à la construction. Il contient une seule fois `<meta name="csp-nonce" content="__CSP_NONCE__">`. Chaque réponse HTML remplace l'emplacement par un nonce neuf (`secrets.token_urlsafe(16)`), le même que dans la CSP.
- `GET /app-config.json` : JSON des trois clés, `Cache-Control: no-cache`, sans session, même sans `dist`.
- `GET /assets/<chemin>` : fichier ordinaire sous `dist/assets`, sinon 404 JSON. `Cache-Control: public, max-age=31536000, immutable`. Type par extension (`.js` → `text/javascript`, `.css`, `.svg`, `.woff2`, `.png`).
- `GET /<nom>` (un seul segment, fichier ordinaire à la racine de `dist`, pas `index.html`, pas de point initial) : le fichier, `Cache-Control: no-cache`. Tout autre `GET` hors préfixes réservés : `index.html`, `Cache-Control: no-cache`, `text/html; charset=utf-8`.
- Préfixes réservés : `/api`, `/mcp`, `/health`, `/cards/` (le chemin égal au préfixe ou qui commence par lui suivi de `/`). Ils répondent 404 JSON `{"detail": "Introuvable."}` s'ils arrivent ici. Tout verbe autre que `GET` : même 404.
- Chemins : segment `..`, `.`, segment qui commence par `.`, `\`, octet nul → 404 sous `/assets/`, `index.html` ailleurs. Le fichier est ouvert en `O_NOFOLLOW`, contrôlé par `fstat` (fichier ordinaire, 10 Mo au plus), et son `realpath` doit rester sous celui de `dist` (I10). Lu depuis le descripteur.
- En-têtes sur **toute** réponse de cette application : la CSP ci-dessous, `X-Content-Type-Options: nosniff`, `Referrer-Policy: same-origin`. Les routes existantes ne reçoivent aucun de ces en-têtes nouveaux (critère 5).

**CSP exacte** (une ligne, directives séparées par `; `) :

```
default-src 'self'; script-src 'self' https://apis.google.com; style-src 'self' 'nonce-<nonce>'; img-src 'self' data:; font-src 'self'; connect-src 'self' https://identitytoolkit.googleapis.com https://securetoken.googleapis.com; frame-src https://<authDomain>; object-src 'none'; base-uri 'none'; form-action 'self'; frame-ancestors 'none'
```

Domaines de Firebase : `apis.google.com` (script de la fenêtre Google, chargé par le SDK), `identitytoolkit.googleapis.com` (lien e-mail, connexion), `securetoken.googleapis.com` (jeton), `<authDomain>` (cadre `/__/auth/iframe`). La fenêtre de connexion Google est une fenêtre, pas un cadre : la CSP ne la touche pas. Le nonce de style sert aux balises `<style>` injectées par `react-remove-scroll` (Radix Dialog) et par Motion ; les styles posés par JavaScript (`element.style`, prop `style` de React) ne demandent rien.

### `app/server.py`

`_REQUIRED` gagne `FIREBASE_API_KEY`. `create_app` appelle `load_public_config` puis `create_web_app(Path(WEB_DIST) ou None, config)` ; une `WebConfigError` devient `ConfigError` avec le même message. La dernière route `Route("/{path:path}", endpoint=web, methods=_ALL_METHODS)` remplace `_not_found`.

### `web/src/App.tsx` (seam 2)

```ts
export interface AppProps {
  fetch: typeof fetch;                          // requêtes de même origine
  identity: Identity;                           // Firebase ou faux
  saveFile: (file: Blob, name: string) => void; // téléchargement (lien objet en production)
}
export function App(props: AppProps): JSX.Element
```

`App` lit le nonce dans `<meta name="csp-nonce">`, appelle `setNonce` (`get-nonce`) et le passe à `MotionConfig nonce=… reducedMotion="user"`. États : `chargement` (rien du tableau, `role="status"`) → `déconnecté(message?)` ou `connecté(me)`. Au démarrage : `GET /api/me`. Un 401 pendant `connecté` → `déconnecté("Session expirée. Reconnectez-vous.")`, rafraîchissement arrêté, aucune nouvelle requête.

### `web/src/api/types.ts`

Formes du contrat (JSON du serveur) : `Me {email, role}`, `Status`, `Card` (champs de `Card` du cœur : `id, role, title, description, status, failed, failure_reason, revision_count, workflow_override, max_budget_usd, params{task_type, subject, goal, audience, depth, output_format}, created_at, updated_at, stage, retouch_count, owner_id, deleted_at`), `Comment {id, card_id, author, body, created_at}`, `Run`, `CardDetail = Card & {comments, runs, total_cost_usd}`, `Meta {roles, statuses, task_types, depths, output_formats, transitions, acknowledge, limits}`, `Schedule {spent_usd, daily_budget_usd, source, paused_until}`, `AccountView`, `Invitation`, `BudgetSettings`, `NewCardPayload`, `CardPatch`.

### `web/src/api/client.ts`

```ts
export class ApiError extends Error {}   // code step : status, code, detail
export interface ApiClient {
  me(): Promise<Me>; meta(): Promise<Meta>; schedule(): Promise<Schedule>;
  openSession(idToken: string): Promise<Me>; closeSession(): Promise<void>;
  listCards(): Promise<Card[]>; getCard(id: number): Promise<CardDetail>;
  createCard(p: NewCardPayload): Promise<Card>; updateCard(id: number, p: CardPatch): Promise<Card>;
  moveCard(id: number, status: Status): Promise<Card>; addComment(id: number, body: string): Promise<Comment>;
  deleteCard(id: number): Promise<void>; deliverable(id: number): Promise<{ file: Blob; name: string }>;
  admin: { users(); updateUser(id, p); invitations(); invite(email); revoke(id); settings(); updateSettings(p) };
}
export function createApiClient(fetchFn: typeof fetch, onUnauthorized: () => void): ApiClient
```

Chemins relatifs `/api/...`, `credentials: "same-origin"`, jamais d'en-tête `Authorization`. Erreur : `ApiError(status, error, detail)` ; corps illisible → `detail` générique ; échec réseau → `status 0`. Nom du livrable : `filename="…"` de `Content-Disposition`, dernier segment après `/` ou `\`, caractères de contrôle retirés, `livrable` à défaut (I20).

### `web/src/identity/types.ts` et `firebase.ts`

```ts
export interface Identity {
  sendEmailLink(email: string, continueUrl: string): Promise<void>;
  completeEmailLink(email: string, link: string): Promise<string>; // jeton, après signOut
  signInWithGoogle(): Promise<string>;                             // jeton, après signOut
}
export class IdentityFailure extends Error {}  // message : "cancelled" | "invalid_link" | "unavailable"
export function createFirebaseIdentity(fetchFn: typeof fetch): Identity
```

L'adaptateur lit `/app-config.json`, charge `firebase/app` et `firebase/auth` par `import()`, appelle `initializeAuth(app, { persistence: inMemoryPersistence, popupRedirectResolver: browserPopupRedirectResolver })` (jamais `getAuth`), puis `getIdToken()` et `signOut()` avant de rendre le jeton. `sendSignInLinkToEmail(auth, email, { url: continueUrl, handleCodeInApp: true })`.

### `web/src/auth/pendingEmail.ts`

`savePendingEmail(email)`, `readPendingEmail()`, `clearPendingEmail()` : seul fichier autorisé à lire `sessionStorage` (règle ESLint). Une seule clé.

### `web/src/domain/*` (pur)

- `board.ts` : `toColumns(cards): ColumnView[]` (4 colonnes ; `needs_info` dans `todo.pending` ; `count` = cartes + en attente) ; `badgeOf(card)` (`needs_info`, `in_review`, `failed` d'abord) ; `statusChanges(before, after)` pour la région `aria-live`.
- `actions.ts` : `actionsFor(card, meta, running: boolean): CardAction[]`, `canDownload(card)` (`in_review`, `done`), `canEdit(card)` (`todo`, `needs_info`, Échec). Règle (question ouverte 1) : transitions de `meta.transitions[status]` (ou `meta.acknowledge` si Échec), **moins** les transitions de l'agent (`in_progress → needs_info`, `in_progress → in_review`), **plus** « Annuler » (`in_progress → todo`) si une exécution tourne. Libellés : Lancer, Répondre et relancer, Remettre à faire, Annuler, Valider, Rejeter, Acquitter (À faire), Acquitter et lancer.
- `cardForm.ts` : `validateCardForm(values, meta): FieldErrors`, `toCreatePayload(values)` (seuls les champs remplis ; `depth` seulement s'il est choisi), `toPatchPayload(card, values)` (seuls les champs changés), `fieldErrorsFrom422(detail)` (lit `title : …`, `params.subject : …` dans le message du cœur).
- `labels.ts` : libellés français des statuts, types, formats, profondeurs, acteurs (`user` → Vous, `triage` → Tri, `worker` → Agent, `reviewer` → Relecteur), phases (tri, travail, relecture) ; valeur brute si inconnue.

### `web/src/hooks/usePolling.ts`

`usePolling(tick: () => Promise<void>, intervalMs: number, enabled: boolean): void`. Un tick tout de suite, puis toutes les `intervalMs` tant que `document.visibilityState === "visible"` ; caché : minuterie arrêtée ; retour visible : tick immédiat. Pas de tick pendant un tick en cours. `BoardPage` a un seul tick : cartes, `schedule`, détail ouvert.

### `web/src/routing.ts`

`parseRoute(pathname): Route` (`signin` `/connexion`, `board` `/`, `card {id}` `/cartes/{id}`, `admin` `/administration`, `notFound`) ; `useRoute()` ; `navigate(path, { replace })`.

### Composants

`SignInPage`, `BoardPage`, `AdminPage` (chargée par `React.lazy`), `NotFoundPage` ; `Board`, `Column`, `CardTile` (`m.div` de Motion, `layoutId` = id de la carte, `key` = id), `AgentWorking` (texte « Agent au travail — <phase> » ; barre `role="progressbar"` sans `aria-valuenow` sauf sous `reduce`), `CardDrawer` (Sheet Radix, création et détail), `Thread`, `RunsPanel` (Collapsible), `CardActions` (AlertDialog pour supprimer), `CardForm` ; `TopBar`, `AccountMenu` (DropdownMenu, sous 900 px), `LiveRegion` (`aria-live="polite"`).

Motion : `LazyMotion` + `domMax` et composants `m.*` ; n'animer que `transform` et `opacity` (la bordure tournante de la maquette se fait par rotation d'un pseudo-élément, la jauge du budget par `scaleX`). Règles CSS animées sous `@media (prefers-reduced-motion: no-preference)` seulement.

## Squelettes

Fichiers que le développeur peut créer ou compléter comme squelettes à l'étape tests. Un squelette TypeScript ne contient que imports, types, signatures sur une ligne dont le corps est `throw new Error("not implemented");`, et classes d'erreur vides. Les CSS, la configuration et les composants shadcn ne sont pas des squelettes (étape code).

```factory-skeleton
app/web/static.py
app/server.py
scripts/web_budget.py
scripts/e2e_server.py
web/src/App.tsx
web/src/api/types.ts
web/src/api/client.ts
web/src/routing.ts
web/src/identity/types.ts
web/src/identity/firebase.ts
web/src/auth/pendingEmail.ts
web/src/domain/labels.ts
web/src/domain/board.ts
web/src/domain/actions.ts
web/src/domain/cardForm.ts
web/src/hooks/usePolling.ts
web/src/hooks/useMediaQuery.ts
web/src/pages/SignInPage.tsx
web/src/pages/BoardPage.tsx
web/src/pages/AdminPage.tsx
web/src/pages/NotFoundPage.tsx
web/src/board/Board.tsx
web/src/board/Column.tsx
web/src/board/CardTile.tsx
web/src/board/AgentWorking.tsx
web/src/board/CardDrawer.tsx
web/src/board/Thread.tsx
web/src/board/RunsPanel.tsx
web/src/board/CardActions.tsx
web/src/board/CardForm.tsx
web/src/layout/TopBar.tsx
web/src/layout/AccountMenu.tsx
web/src/layout/LiveRegion.tsx
```

## Seams

- **Seam 1** (`tests/test_web_static.py`) : faux `dist` (`index.html` avec l'emplacement, `assets/app-abc123.js`, `assets/app.css`, `favicon.svg`, `.vite/manifest.json`, lien symbolique vers un fichier hors de `dist`). CSP lue directive par directive. Mutations à rejouer (F-016) : retirer le contrôle `realpath` ; servir `index.html` sous `/assets/` ; retirer `frame-ancestors` ; accepter `;` dans `FIREBASE_AUTH_DOMAIN` ; réutiliser le même nonce.
- **Seam 2** (`web/tests/*.test.tsx`) : `FakeHttp` répond par `méthode + chemin` avec les formes du contrat et garde le journal des requêtes (`url`, `method`, `credentials`, en-têtes, corps). Fixture `web/tests/fakes/contract/meta.json`, comparée à `meta()` du cœur par `tests/test_web_contract.py` (F-018). Requêtes par rôle et libellé, actions par `userEvent`, jamais `getByTestId`. Mutations : retirer le contrôle de visibilité ; retirer le retour à la connexion sur 401 ; rendre un texte par `innerHTML` (ESLint doit refuser) ; envoyer un champ vide à la création.
- **Seam 2b** (`web/tests/firebase-identity.test.ts`) : mutations : `getAuth` à la place de `initializeAuth` ; retirer `signOut`.
- **Seam 3** : lancé par l'intégrateur ou l'acceptation : `uv run python scripts/e2e_server.py` puis `node web/e2e/capture.mjs <dossier>`.

Tests verts d'avance attendus (marqueur obligatoire) : fixture du contrat (02) ; non-régression des routes existantes (01) ; `GET /` sans `WEB_DIST` (01).

## Données

Aucune donnée serveur nouvelle. Côté navigateur : rien dans `localStorage`, IndexedDB ni cookie lisible ; `sessionStorage` garde seulement l'adresse du lien e-mail le temps du retour (exception de la spec). Configuration : `FIREBASE_API_KEY` (obligatoire, variable GitHub, non secrète), `FIREBASE_AUTH_DOMAIN` (facultative, hors `.env.example`), `WEB_DIST` (posée par l'image).

## Dépendances épinglées

Versions exactes (aucun `^` ni `~`), relevées sur le registre npm le 2026-11-30, verrouillées par `web/package-lock.json` et installées par `npm ci`.

| Paquet | Version | Rôle |
|--------|---------|------|
| Node | 24.22.3 (`web/.nvmrc`, image `node:24.22.3-slim@sha256:<empreinte relevée au ticket 00>`, CI par `node-version-file`) | build et tests seulement |
| react, react-dom | 19.3.1 | interface |
| motion | 14.14.0 | animation (`LazyMotion`, `domMax`) |
| firebase | 13.4.0 | identité (chargé par `import()`) |
| @radix-ui/react-dialog 1.3.1, react-alert-dialog 1.2.1, react-dropdown-menu 2.2.1, react-collapsible 1.2.1, react-label 2.1.17, react-slot 1.5.0 | — | base des composants shadcn |
| class-variance-authority 0.7.1, clsx 2.1.1, tailwind-merge 3.7.1, lucide-react 1.84.0 | — | utilitaires shadcn, icônes |
| get-nonce | 1.0.1 | nonce des styles injectés |
| typescript | 6.0.3 | `tsc --noEmit` (typescript-eslint 8.74 exige < 6.1 : pas TypeScript 7) |
| vite 8.4.0, @vitejs/plugin-react 6.3.0 | — | build (`build.manifest: true`) |
| tailwindcss 4.3.5, @tailwindcss/vite 4.3.5 | — | styles |
| vitest 5.1.2, jsdom 31.0.1 | — | tests |
| @testing-library/react 16.3.3, dom 10.4.2, user-event 14.6.13, jest-dom 8.0.0 | — | tests |
| eslint 10.16.0, @eslint/js 10.0.1, typescript-eslint 8.74.0, eslint-plugin-react-hooks 7.1.1, globals 17.14.0 | — | lint |
| @types/react 19.3.3, @types/react-dom 19.3.0, @types/node 24.19.4 | — | types |

Écarté : `eslint-plugin-jsx-a11y` (ne déclare pas ESLint 10) ; TanStack Query et react-router (budget) ; Prettier (aucune porte de format pour le front, donc pas de conflit F-011).

ESLint (règles qui échouent) : `dangerouslySetInnerHTML` ; affectation de `innerHTML`/`outerHTML` ; `insertAdjacentHTML` ; `document.write` ; `eval`, `new Function`, `no-implied-eval` ; `localStorage`, `indexedDB`, `document.cookie` partout ; `sessionStorage` hors `src/auth/pendingEmail.ts` ; import statique de `firebase/*` (l'import dynamique reste permis) ; `--max-warnings=0`.

## Outillage

```make
check: lint test build
lint: web-deps      # ruff format, ruff check, mypy, lint-imports, npm run typecheck, npm run lint, gitleaks
test: web-deps      # pytest -n auto, puis npm run test (vitest run --passWithNoTests)
build: web-deps     # npm run build, puis uv run python scripts/web_budget.py web/dist 200000
web-deps: web/node_modules/.package-lock.json   # npm ci --prefix web (--ignore-scripts si le build marche)
```

`scripts/web_budget.py` : `main(argv) -> int`. Lit `web/dist/.vite/manifest.json`, prend l'entrée `index.html` et ses `imports` statiques (récursifs, jamais `dynamicImports`), additionne leur taille gzip (`gzip.compress`, niveau 9), affiche « Paquet principal : N octets gzip (limite 200 000) ». Au-delà : code 1. Manifeste absent : code 2.

Dockerfile : étape `web` (`node:24.22.3-slim@sha256:…`, `npm ci`, `npm run build`), puis l'étape Python actuelle copie seulement `/web/dist` vers `/app/web-dist` (`COPY --from=web --chown=app:app`) et pose `ENV WEB_DIST=/app/web-dist`. L'image finale ne contient ni Node ni `node_modules`. `.dockerignore`, `.gitignore` : `web/node_modules/`, `web/dist/`. `.gitleaks.toml` : `(^|/)web/node_modules/` et `(^|/)web/dist/` seulement.

Développement local : `npm run build` puis `uv run python scripts/e2e_server.py` (HTTPS auto-signé sur `127.0.0.1:8443`, `DOMAIN=127.0.0.1:8443`, `WEB_DIST=web/dist`, faux vérificateur). Il règle la question laissée par `comptes` (cookie `__Host-`, `Origin` en HTTPS).

## Menaces

Modèle de la fonctionnalité (skill security-threat-model). Il complète les comptes (C1 à C30, frontières F11 à F15), qui restent. Le serveur reste l'autorité : l'interface guide.

**Actifs** : session (cookie `HttpOnly`), jeton Firebase (une heure), code du lien e-mail (`oobCode`), texte des cartes et des fils (non fiable : agents, proches), intégrité du code servi, image de production.

**Frontières nouvelles** : F16 navigateur → fichiers construits et `/app-config.json` (sans session) ; F17 front → Firebase et Google (SDK et script tiers) ; F18 texte du serveur → DOM ; F19 dépôt npm → build → image.

| # | Menace | Frontière | Protection | Test |
|---|--------|-----------|------------|------|
| I1 | **XSS par un texte du serveur** (titre, description, commentaire d'agent piégé, `detail`, adresse) | F18 | Rendu JSX échappé seulement ; ESLint interdit les API HTML et `eval` ; CSP des scripts | Seam 2 : charge `<img src=x onerror=…>` et `<script>` affichée en texte, aucun élément créé (04, 06, 08, 09) ; seam 7 : ESLint refuse chaque API (00) |
| I2 | **Jeton ou session dans le stockage du navigateur** | F17 | `initializeAuth` avec `inMemoryPersistence`, `signOut` avant de rendre le jeton ; seule l'adresse en attente dans `sessionStorage`, effacée ; ESLint sur le stockage | Seam 2 : stockages vides après connexion (03) ; seam 2b (03) ; seam 7 (00) |
| I3 | **CSRF, requête vers une autre origine, en-tête d'authentification** | F11 | Chemins relatifs `/api`, `credentials: "same-origin"`, aucun `Authorization` ; `Origin` vérifiée par le serveur (C10) | Seam 2 : journal des requêtes (02) |
| I4 | **Fuite du code du lien e-mail** (Referer, historique) | F16, F17 | `Referrer-Policy: same-origin` ; `history.replaceState` vers `/` après la connexion | Seam 1 (01) ; seam 2 : l'adresse finale n'a plus `oobCode` (03) |
| I5 | **Redirection ouverte par le lien** | F17 | `continueUrl` = `location.origin + "/connexion"`, jamais lu dans l'adresse | Seam 2 : `?continueUrl=https://evil.example` ignoré (03) |
| I6 | **Script injecté** (faille, dépendance) | F16, F18 | CSP : `script-src 'self' https://apis.google.com`, sans `unsafe-inline` ni `unsafe-eval`, `object-src 'none'`, `base-uri 'none'` | Seam 1 (01) ; seam 3 : aucune violation (11) |
| I7 | **Style injecté, nonce prévisible ou réutilisé** | F16 | Nonce de 128 bits par réponse, pour les styles seulement ; même valeur dans la balise et l'en-tête | Seam 1 : deux réponses, deux nonces (01) ; seam 2 : chaque `<style>` injecté porte le nonce (06) |
| I8 | **Clickjacking** | F16 | `frame-ancestors 'none'` | Seam 1 (01) |
| I9 | **Injection dans la CSP par la configuration** | F15, F16 | `FIREBASE_API_KEY` et `FIREBASE_AUTH_DOMAIN` validées ; refus de démarrer, message sans valeur | Seam 1 (01) |
| I10 | **Traversée de chemin ou lien symbolique dans `dist`** | F16 | Segments `..`, `.`, points initiaux, `\`, octet nul refusés ; `O_NOFOLLOW`, `fstat`, `realpath` sous `dist` | Seam 1 (01) |
| I11 | **Le retour sur `index.html` masque une route réservée, ou sert du HTML pour un script** | F16 | Préfixes réservés ; `/assets/*` jamais en retour ; `GET` seul ; `nosniff` | Seam 1, paramétré (01) |
| I12 | **La configuration publique fuit un secret** | F16 | Trois clés exactes ; la clé de l'API Firebase identifie le projet (non secrète) | Seam 1 : clés exactes, aucune autre valeur de l'environnement (01) |
| I13 | **Secret dans le dépôt, le build ou les tests** | F19 | `.gitignore` ; gitleaks ignore seulement `web/node_modules/` et `web/dist/` ; aucune valeur au build (configuration à l'exécution) ; clé de test hors motif `AIza` | Seam 7 : gitleaks détecte un faux secret sous `web/src/`, ignore `web/node_modules/` (00) |
| I14 | **Surface de l'image** (Node, `node_modules` en production) | F19 | Build en plusieurs étapes ; seule `dist` est copiée | Seam 7 : dernière étape sans Node (00) |
| I15 | **Chaîne d'approvisionnement npm** | F19 | Versions exactes, verrou, `npm ci`, Node épinglé (tag et empreinte) | Seam 7 (00) |
| I16 | **Script tiers de Google** | F17 | Limité aux domaines de Firebase ; Firebase chargé à la connexion seulement | Seam 1 : CSP exacte (01). Risque accepté |
| I17 | **Page d'administration chez un proche** | F14 | Lien caché, page « introuvable », aucun appel ; `AdminOnly` du serveur (C14) | Seam 2 (09) ; refus serveur déjà testé (comptes) |
| I18 | **Boucle ou tableau figé après 401** | F11 | 401 → connexion, rafraîchissement arrêté, aucun nouvel essai | Seam 2 (02) |
| I19 | **Tempête de requêtes** (onglet caché, minuteries multiples) | F11 | Une minuterie, visibilité, pas de tick concurrent | Seam 2, temps simulé (04) |
| I20 | **Nom de fichier hostile du livrable** | F18 | Dernier segment, contrôles retirés, défaut `livrable` | Seam 2 (08) |
| I21 | **Le serveur de bout en bout (faux vérificateur) atteint la production** | F19 | Dans `scripts/`, jamais copié dans l'image ; écoute `127.0.0.1` seulement | `tests/test_e2e_server.py` et seam 7 (11) |
| I22 | **Carte d'un autre compte par l'adresse `/cartes/{id}`** | F13 | Isolation du serveur (C12, 404) ; le front affiche « Carte introuvable » | Seam 2 (06) |

**Risques acceptés** : script de `apis.google.com` dans la page de connexion ; `img-src data:` ; la CSP n'est vérifiée dans un vrai navigateur qu'au seam 3 et en production (critère 36) ; Trusted Types non posés (le script de Google n'est pas vérifié compatible) ; les fichiers de configuration du front (`package.json`, `eslint.config.js`, `tsconfig.json`, `vite.config.ts`) ne sont pas dans la liste des portes du garde-fou de l'usine (question ouverte 3).

## Tickets proposés (à écrire par la session principale avec to-tickets)

| # | Titre | Kind | Bloqué par | Stories | Critères | Sécurité | Protections et test |
|---|-------|------|-----------|---------|----------|----------|---------------------|
| 00 | Outillage du front | tooling | — | 60, 61 | 33, 34 (budget), 35 | yes | I1, I2 (ESLint), I13, I14, I15 — seam 7 |
| 01 | Service de l'application | feature | 00 | 1, 2, 3, 57, 60 | 1 à 5 | yes | I4, I6, I7, I8, I9, I10, I11, I12, I16 — seam 1 |
| 02 | Coquille, client de l'API et session | feature | 00 | 1, 6, 7, 8 | 6, 11 | yes | I3, I18 — seam 2 ; fixture du contrat — seam 7 |
| 03 | Connexion par Firebase | feature | 02 | 2, 3, 4, 5, 59 | 7, 8, 9, 10 | yes | I2, I4, I5 — seams 2 et 2b |
| 04 | Tableau et rafraîchissement | feature | 02 | 9 à 14, 18, 19, 20 | 12, 13, 14, 16, 17, 30 (titres) | yes | I1, I19 — seam 2 |
| 05 | Mouvement, agent au travail, annonces | feature | 04 | 15, 16, 17, 56 | 15, 32 (`aria-live`) | no | — seam 2 |
| 06 | Tiroir de détail | feature | 04 | 21 à 27, 55 | 18, 19, 30 (fil) | yes | I1, I7, I22 — seam 2 |
| 07 | Création d'une carte | feature | 06 | 39 à 45 | 25, 26, 27 | no | — seam 2 (refus du formulaire) |
| 08 | Actions sur une carte | feature | 06, 07 | 28 à 38 | 20 à 24 | yes | I1, I20 — seam 2 |
| 09 | Administration | feature | 02 | 46 à 51 | 28, 29 | yes | I1, I17 — seam 2 |
| 10 | Mobile et accessibilité | feature | 03, 05, 08, 09 | 52 à 56 | 31, 32 | no | — seam 2 |
| 11 | Bout en bout léger | tooling | 01, 10 | 57, 60 | 3, 15, 31, 34 (CLS) | yes | I6, I21 — seam 3 et `test_e2e_server.py` |
| 12 | Documentation de l'interface | docs | 11 | 60, 61 | 36 (procédure) | no | — |

Chemin critique : 00 → 02 → 04 → 06 → 07 → 08 → 10 → 11 → 12. Les tickets 01, 03, 05 et 09 se placent en parallèle.

### Détail des tickets

**00 — Outillage du front** (tooling, sécurité : oui). Créer `web/` (fichiers d'outillage de la liste fermée, `src/main.tsx` et `src/App.tsx` minimaux, `tests/setup.ts`), dépendances exactes du tableau ci-dessus, `Makefile` (cibles `web-deps`, `lint`, `test`, `build`, `check: lint test build`), `scripts/web_budget.py` (+ `scripts` dans `[tool.mypy] files`), CI (`actions/setup-node` avec `node-version-file: web/.nvmrc`), Dockerfile en plusieurs étapes, `.dockerignore`, `.gitignore`, `.gitleaks.toml`, `FIREBASE_API_KEY=` dans `.env.example` et dans `deploy.yml` (`vars.FIREBASE_API_KEY`, `ENV_NAMES`). Critères : `make -n check` lance dans l'ordre les portes Python, `typecheck`, `lint` du front, gitleaks, pytest, Vitest, build, budget, sans erreur ignorée ; ESLint échoue sur chaque API interdite (paramétré, le message cite la règle), et accepte `sessionStorage` dans `src/auth/pendingEmail.ts` seulement ; budget : faux `dist` au-dessus de 200 000 octets → code 1 avec la taille, en dessous → 0, import dynamique non compté, manifeste absent → 2 ; `package.json` : versions exactes, verrou présent, `.nvmrc` égal au tag Node du Dockerfile ; dernière étape du Dockerfile sans `node`, `npm` ni `node_modules`, `ENV WEB_DIST=/app/web-dist`, `npm ci` ; gitleaks détecte un faux secret dans un dossier `web/src/` temporaire et ignore `web/node_modules/` ; `.env.example` et `deploy.yml` portent `FIREBASE_API_KEY`. Seam : 7 (`tests/test_web_tooling.py`, `tests/test_web_budget.py`). Notes : le test ESLint vérifie la règle citée dans la sortie, pas seulement le code de retour (sinon un `web/` absent le rend vert, F-016). Essayer `npm ci --ignore-scripts` ; si le build échoue, noter l'écart.

**01 — Service de l'application** (feature, sécurité : oui). `app/web/static.py` et `app/server.py`, selon « Interfaces ». Critères : spec 1 à 5 ; chemins hostiles (I10) et préfixes réservés (I11) paramétrés ; CSP exacte lue directive par directive (I6, I8, I16) ; nonce neuf par réponse, égal à la balise (I7) ; refus de démarrer sans `FIREBASE_API_KEY` ou avec une valeur ou un `FIREBASE_AUTH_DOMAIN` contenant `;`, espace, apostrophe ou saut de ligne, message sans la valeur (I9) ; `WEB_DIST` sans `index.html` ou sans emplacement → refus ; sans `WEB_DIST`, `GET /` → 404 comme avant ; `/app-config.json` à trois clés exactes (I12) ; `Referrer-Policy` (I4) ; routes existantes identiques et sans en-tête nouveau. Seam : 1 (entrée exposée de tous les refus). Notes : mise à jour des aides d'environnement des tests (voir plus haut).

**02 — Coquille, client de l'API et session** (feature, sécurité : oui). `App`, `api/types.ts`, `api/client.ts`, `routing.ts`, `TopBar` (adresse, « Se déconnecter »), `SignInPage` (statique), `BoardPage` (vide), `NotFoundPage`, `main.tsx`, faux `fetch` et fixtures, `tests/test_web_contract.py`. Critères : spec 6 (le tableau n'apparaît jamais pendant `GET /api/me`, ni après un 401) ; spec 11 (déconnexion, 401 → « Session expirée », puis aucune requête pendant 30 s, I18) ; chaque requête a une adresse relative `/api/…`, `credentials: "same-origin"`, aucun `Authorization` (I3) ; chemin inconnu → « Page introuvable » ; `meta.json` égal à `meta()` (vert d'avance justifié). Seam : 2.

**03 — Connexion par Firebase** (feature, sécurité : oui). `identity/types.ts`, `identity/firebase.ts`, `auth/pendingEmail.ts`, `SignInPage`. Critères : spec 7 à 10 ; `continueUrl` = origine + `/connexion` même avec `?continueUrl=` dans l'adresse (I5) ; après connexion par lien, adresse `/` sans `oobCode` (I4) et clé de `sessionStorage` effacée ; `localStorage`, `sessionStorage` et `document.cookie` vides après connexion (I2) ; fenêtre fermée → aucun message ; lien invalide → message ; 401 de `POST /api/session` → « Connexion refusée » ; seam 2b : `initializeAuth` avec `inMemoryPersistence`, jamais `getAuth`, `signOut` appelé avant le jeton, configuration lue à `/app-config.json`, codes Firebase traduits en `IdentityFailure`. Seams : 2, 2b.

**04 — Tableau et rafraîchissement** (feature, sécurité : oui). `Board`, `Column`, `CardTile`, `domain/board.ts`, `domain/labels.ts`, `usePolling`, budget dans `TopBar`. Critères : spec 12, 13, 14, 16, 17 ; titre hostile en texte (I1) ; temps simulé : 4 requêtes en 15 s visible, aucune en 20 s caché, une aussitôt au retour (I19) ; fin de pause en heure locale (`TZ=UTC`). Seam : 2.

**05 — Mouvement, agent au travail, annonces** (feature). `CardTile` (Motion), `AgentWorking`, `LiveRegion`, `MotionConfig` dans `App`. Critères : spec 15 (carte présente une seule fois, dans sa nouvelle colonne, avec et sans `reduce`) ; phase « tri », « travail » ou « relecture » affichée ; barre `progressbar` indéterminée, absente sous `reduce` ; changement de statut annoncé dans la région polie, pas au premier chargement (spec 32). Seam : 2. Notes : budget du paquet à surveiller (`LazyMotion`).

**06 — Tiroir de détail** (feature, sécurité : oui). `CardDrawer`, `Thread`, `RunsPanel`, `sheet.tsx`, `collapsible.tsx`, adresse `/cartes/{id}`, nonce dans `App`. Critères : spec 18 et 19 ; champs vides absents ; auteur de chaque message nommé (Vous, Tri, Agent, Relecteur) ; exécutions repliées (`aria-expanded`) avec le coût total ; détail relu toutes les 5 s, arrêté à la fermeture ; Échap et « Fermer » rendent le focus à la carte et l'adresse revient à `/` ; `/cartes/999` en 404 → « Carte introuvable » (I22) ; description et commentaires hostiles en texte (I1) ; chaque `<style>` injecté porte le nonce de la balise (I7). Seam : 2.

**07 — Création d'une carte** (feature). `CardForm`, `domain/cardForm.ts`, mode création du tiroir. Critères : spec 25, 26, 27 ; une valeur ajoutée à la fixture `meta` apparaît dans la liste (listes venues du serveur) ; longueurs maximales de `meta.limits` ; formulaire incomplet : aucune requête (refus testé par l'entrée exposée, F-014) ; 422 → message sous le champ cité et dans le résumé ; corps de `POST /api/cards` sans clé pour un champ vide ; nouvelle carte annoncée et visible dans « À faire ». Seam : 2.

**08 — Actions sur une carte** (feature, sécurité : oui). `CardActions`, `domain/actions.ts`, `alert-dialog.tsx`, mode modification. Critères : boutons par statut (paramétré : `todo`, `needs_info`, `in_progress` avec et sans exécution, `in_review`, `done`, Échec), tirés de `meta` (une transition retirée de la fixture retire le bouton) ; spec 20 à 24 ; répondre = commentaire puis déplacement, dans cet ordre ; rejet sans commentaire : aucune requête ; téléchargement par `saveFile` avec le nom du serveur, nom hostile nettoyé (I20), 404 → « Aucun livrable pour cette carte » ; suppression : Annuler → aucune requête ; refus 409, 422, 404 : `detail` affiché en texte (I1), tiroir ouvert, saisie gardée ; modification : `PATCH` des seuls champs changés. Seam : 2.

**09 — Administration** (feature, sécurité : oui). `AdminPage` (chargée à la demande), lien dans `TopBar`. Critères : spec 28 (proche : aucun lien, « Page introuvable », zéro requête `/api/admin`, I17) et 29 (inviter, retirer, désactiver, réactiver, plafond d'un compte, plafond de la clé API ; refus affichés) ; adresse hostile en texte (I1). Seam : 2.

**10 — Mobile et accessibilité** (feature). `TopBar`, `AccountMenu`, `useMediaQuery`, `index.css`. Critères : sous 900 px (`matchMedia`), bouton « Compte » avec adresse, Tableau, Administration (admin seulement), Se déconnecter ; au clavier : ouverture, flèches, Échap qui rend le focus ; au-dessus, pas de bouton « Compte » ; chaque bouton du tableau et du tiroir a un nom accessible ; parcours complet au clavier (Tab, Entrée, Échap). Seam : 2. Notes : colonnes à 86 %, aimantation et tiroirs plein écran vérifiés au ticket 11.

**11 — Bout en bout léger** (tooling, sécurité : oui). `scripts/e2e_server.py` (`build_app(work, dist)`, `main(argv)` : faux vérificateur et runner inerte définis dans le script, 30 cartes semées par le cœur dans toutes les colonnes, `needs_info` et Échec compris, HTTPS auto-signé sur `127.0.0.1:8443`) et `web/e2e/capture.mjs`. Critères : `build_app` : `POST /api/session` avec le jeton de test pose le cookie, `GET /api/cards` rend 30 cartes ; `main(["--host", "0.0.0.0"])` refuse (I21) ; le Dockerfile ne copie ni `scripts/` ni `tests/` ; `capture.mjs` (bureau et iPhone 13) sort en échec sur une erreur JavaScript, une violation de CSP (`securitypolicyviolation`, I6), un débordement à 390 px, un CLS ≥ 0,1 avec 30 cartes, une animation sous `reducedMotion: "reduce"` après un déplacement. Seams : 3, `tests/test_e2e_server.py`.

**12 — Documentation** (docs). README, section « L'interface web (étape 5b) » : application Web dans Firebase, variable GitHub `FIREBASE_API_KEY`, domaine autorisé, CSP et domaines Firebase, développement local, capture de bout en bout, procédure du critère 36. Mise à jour du glossaire si besoin.

## Décisions (à valider)

1. Front dans `web/`, construit dans `web/dist/`, servi depuis `WEB_DIST` (posée par l'image ; absente = comportement d'avant).
2. Nonce de style par réponse, plutôt que `style-src 'unsafe-inline'` (Radix et Motion injectent des `<style>`).
3. Seam 2 au niveau de `fetch` (le client de l'API est testé avec l'application) ; troisième adaptateur `saveFile` (jsdom ne télécharge rien).
4. Ni routeur ni bibliothèque de cache ; Firebase et l'administration hors du paquet principal.
5. Connexion Google par fenêtre (`signInWithPopup`), qui marche quand le stockage tiers est bloqué.
6. TypeScript 6.0.3 et non 7 (typescript-eslint).

## Questions ouvertes

1. **Boutons d'action et critère 20.** `meta.transitions` contient des transitions de l'agent (`in_progress → needs_info`, `in_progress → in_review`) et pas l'annulation (`in_progress → todo`, permise seulement pendant une exécution). Un bouton « En revue » laisserait l'utilisateur sauter l'agent. *Recommandation* : `meta` moins ces deux transitions, plus « Annuler » quand une exécution tourne (lue dans le détail). Le critère 20 se lit ainsi ; le serveur tranche toujours.
2. **Domaines exacts de la CSP pour Firebase 13.4.** Non vérifiés dans un navigateur (pas de réseau Google ici). *Recommandation* : garder la CSP ci-dessus ; le seam 3 et le critère 36 la vérifient. Une violation en production ajoute seulement le domaine signalé, par un ticket qui met à jour cette architecture.
3. **Portes du front hors du garde-fou de l'usine.** `factory/guards/config.py` ne protège pas `web/package.json`, `web/eslint.config.js`, `web/tsconfig.json`, `web/vite.config.ts` : un ticket `code` pourrait affaiblir le lint du front sans refus. *Recommandation* : ajouter ces chemins à la liste de l'usine (ticket de l'usine, avant le ticket 02) ; en attendant, le relecteur refuse toute modification de ces fichiers hors ticket `tooling` (F-012).
4. **Tag Docker et empreinte de Node 24.22.3.** Non relevés ici. *Recommandation* : le ticket 00 relève l'empreinte (`docker buildx imagetools inspect node:24.22.3-slim`) et l'épingle ; la version de Node locale passe de 24.22.2 à 24.22.3.
5. **`npm ci --ignore-scripts`.** Non essayé (Vite 8, Tailwind 4 par binaires optionnels). *Recommandation* : l'essayer au ticket 00 ; si le build échoue, l'écart va dans « Changements d'architecture ».
6. **Budget de 200 Ko.** Non mesuré : React + Motion + Radix devraient tenir (estimation 150 à 170 Ko) si Firebase et l'administration sont chargés à la demande. *Recommandation* : garder la limite ; un dépassement se règle par `LazyMotion` et le découpage, jamais en relevant la limite sans l'accord de l'utilisateur.
7. **Fichiers de tickets.** Le rôle d'architecte interdit d'écrire les fichiers de tickets. *Recommandation* : la session principale les écrit avec to-tickets depuis « Détail des tickets ».
8. **`FIREBASE_AUTH_DOMAIN` hors de `.env.example`.** Le pipeline ne pourra pas la poser. *Recommandation* : la garder hors liste (défaut suffisant) ; l'ajouter par un ticket `tooling` si un domaine propre devient nécessaire.

## Changements d'architecture

Écarts entre ce plan et le code, notés par le développeur à chaque ticket.

### Ticket 00 (outillage)

- `scripts/__init__.py` (vide) ajouté : avec `scripts` dans `[tool.mypy] files`, mypy trouvait `scripts/web_budget.py` sous deux noms (`web_budget` et `scripts.web_budget`, importé par les tests). Le paquet lève l'ambiguïté.
- `npm ci --ignore-scripts` suffit : le build Vite 8 et Tailwind 4 réussit (question ouverte 5 réglée). Le `Makefile`, la cible `web-deps` et le Dockerfile l'utilisent.
- Empreinte relevée : `node:24.22.3-slim@sha256:873f586f3794f52281bd039bf02c048a0be08fde619338f9941bad1eb6b34530` (question ouverte 4 réglée).
- Budget mesuré sur l'amorce : 68 Ko gzip (limite 200 000).
- ESLint : `tseslint.config` avec `no-restricted-syntax` (API HTML, `document.cookie`, `localStorage`, `indexedDB`, `sessionStorage` hors `src/auth/pendingEmail.ts`) et `no-restricted-imports` (`firebase`, `firebase/*`) ; l'import dynamique reste permis.
- `web/tsconfig.json` inclut `tests` et `vite.config.ts` ; `vite.config.ts` porte la configuration de Vitest (jsdom, `TZ=UTC`, `tests/setup.ts`).
- `typecheck` et `lint` lancent `tsc` et ESLint par `node node_modules/<paquet>/bin/...` et non par `.bin/` : `tests/test_kanban_contracts.py` copie le dépôt avec `shutil.copytree`, qui transforme les liens de `.bin/` en fichiers dont les `require` relatifs cassent.

### Ticket 01 (service de l'application)

- `create_web_app` rend une instance de classe (`_WebApp`) et non une fonction : Starlette traite une fonction comme un point d'entrée requête-réponse, pas comme une application ASGI.
- `app/server.py` : `_not_found` est supprimée (remplacée par `_WebApp`). `FIREBASE_API_KEY` est contrôlée par `load_public_config`, pas par `_REQUIRED`.
- `_RESERVED` contient `/cards` (et non `/cards/`) : la règle « égal au préfixe ou préfixe suivi de `/` » couvre `/cards` et `/cards/…`. `GET /cards` répond donc 404, comme avant ce ticket (revue 01-1, mineur).

### Ticket 03 (connexion par Firebase)

- `SignInPage` reçoit `api`, `identity` et `onSignedIn` (nouvelles props, passées par `App`). Le retour du lien est détecté par la présence de `oobCode` dans l'adresse ; le lien complet (`location.href`) va à `completeEmailLink`.
- `main.tsx` charge `identity/firebase.ts` par `import()` à la première connexion (la règle ESLint interdit l'import statique de ce module).

### Ticket 04 (tableau et rafraîchissement)

- `BoardPage` reçoit `api` et `onSchedule` ; `App` garde le dernier `Schedule` et le passe à `TopBar` (le budget vit dans la barre du haut, le tick unique dans `BoardPage`).
- `domain/labels.ts` ajoute `money` et `localTime` (montant français, heure locale) ; `domain/board.ts` ne contient pas encore `statusChanges` (ticket 05).
- Balisage fixé par les tests : colonne = `region` nommée par son `h2` (qui contient le compteur), carte = `article`, sous-section = `h3`.

### Ticket 05 (mouvement, agent au travail, annonces)

- `domain/board.ts` ajoute `statusChanges(before, after)` (une carte nouvelle n'est pas un changement). `BoardPage` garde la lecture précédente dans une `ref`, et passe le message d'annonce à `LiveRegion` (`role="status"` et `aria-live="polite"`) ; le message est vidé à la lecture suivante sans changement.
- `App` enveloppe l'interface dans `LazyMotion features={domMax}` et `MotionConfig reducedMotion="user"`. `CardTile` est un `m.article` avec `layout`.
- `AgentWorking` lit `prefers-reduced-motion` par `hooks/useMediaQuery.ts` (`useSyncExternalStore`, faux sans `matchMedia`) et non par `useReducedMotion` de Motion, qui garde la valeur en cache au niveau du module. Barre `role="progressbar"` sans `aria-valuenow`, absente sous `reduce`.
- Paquet principal : 118 249 octets gzip (limite 200 000).

### Ticket 06 (tiroir de détail)

- `CardDrawer` reçoit `api`, `id`, `fallbackTitle` et `onClose` ; il garde sa propre minuterie de 5 s (`usePolling`, monté = actif) et non le tick de `BoardPage`. `BoardPage` le monte quand la route est `/cartes/{id}` ; fermer fait `navigate("/")`.
- `CardTile` : le titre est un `button` (`id=card-open-{id}`) qui navigue vers `/cartes/{id}` ; le tiroir y rend le focus par `onCloseAutoFocus`.
- 404 du détail : le tiroir reste ouvert avec le titre « Carte introuvable ».
- `sheet.tsx` et `collapsible.tsx` enveloppent Radix sans alias `@/` (imports relatifs). `Overlay` obligatoire : c'est lui qui injecte le `<style>` portant le nonce (`setNonce` dans `App`, nonce lu dans `<meta name="csp-nonce">`).

### Ticket 07 (création d'une carte)

- `CardForm` reçoit `api`, `onClose` et `onCreated` ; il est monté par `BoardPage` (état `creating`), pas par `CardDrawer`. Il lit `GET /api/meta` à son ouverture. `BoardPage` garde un bouton « Nouvelle carte » quand le tableau a des cartes (en plus de celui de l'état vide).
- `domain/cardForm.ts` : `toCreatePayload(values, meta)` prend `meta` (le `role` vient de `meta.roles[0]`) ; `fieldErrorsFrom422(detail)` rend `{ fields, other }` ; `validateCardForm` et `EMPTY_VALUES` s'ajoutent. `toPatchPayload` reste pour le ticket 08.
- Après création, `BoardPage` ajoute la carte rendue par le serveur à la liste et l'annonce (« … a été créée dans « À faire » »). La mise en évidence dure 4 s : `BoardPage` garde `highlightedId` (minuterie `HIGHLIGHT_MS`) et le passe à `Board`, `Column`, `CardTile`. La tuile porte `data-highlighted`, le texte « Nouvelle » et, hors `prefers-reduced-motion`, `data-highlight-animated` (classe `animate-pulse`).

### Ticket 08 (actions sur une carte)

- `CardActions` (avec le formulaire de modification `EditForm`, dans le même fichier) reçoit `api`, `card`, `meta`, `saveFile`, `onChanged`, `onDeleted`. `CardDrawer` lit `GET /api/meta` et lui passe `meta` ; `saveFile` descend de `App` par `BoardPage` et `CardDrawer`, et `onChanged` relance le tick du tableau et celui du détail.
- `domain/actions.ts` : `actionsFor` rend `{label, to, comment}` ; une carte en Échec prend `meta.acknowledge`. « Annuler » vient d'une exécution `running` dans le détail. `domain/cardForm.ts` ajoute `valuesFromCard` et `toPatchPayload` (un champ de `params` vidé part à `null`). Le formulaire de modification ne valide ni type ni format (le serveur tranche).
- `components/ui/alert-dialog.tsx` enveloppe Radix (`@radix-ui/react-alert-dialog`, déjà épinglé). Paquet principal : 135 933 octets gzip.

### Ticket 10 (mobile et accessibilité)

- `TopBar` lit `useMediaQuery("(max-width: 899px)")` : sous 900 px, il montre `AccountMenu` à la place du lien « Administration », de l'adresse et de « Se déconnecter ». `AccountMenu` (`components/ui/dropdown-menu.tsx`, Radix) contient l'adresse, Tableau, Administration (admin) et Se déconnecter.
- `web/src/styles/index.css` (importé par `main.tsx`) : import Tailwind, focus visible, sous 900 px colonnes à 86 % avec aimantation, tiroirs plein écran, barre sur une ligne. Le ticket 11 ne fait que le vérifier. Le bouton « Compte » porte l'icône ☰ en `aria-hidden`.
- Paquet principal : 152 779 octets gzip (mesuré par scripts/web_budget.py ; vite build affiche 154,85 kB, arrondi différent).

### Ticket 09 (administration)

- `api.admin.users()` et `api.admin.invitations()` déballent `{users}` et `{invitations}` (forme du serveur).
- `AdminPage` relit les trois listes toutes les 30 s par `usePolling`. `App` ne rend la page et le lien `TopBar` qu'au rôle `admin` ; un proche voit « Page introuvable » sans requête `/api/admin`.

### Ticket 13 (forme des listes du contrat)

- `listCards` déballe `{cards}` et rend un tableau ; un tableau nu n'est plus accepté. Tous les faux serveurs de `GET /api/cards` répondent `{cards: [...]}`.
- Fixtures de forme `web/tests/fakes/contract/{cards,users,invitations}.json`, comparées à la réponse de `create_app` par `tests/test_web_contract.py`.
- `Invitation` porte `invited_by`, `created_at`, `consumed_at`. `AdminPage` affiche « utilisée » à la place de « Retirer » quand `consumed_at` est rempli (story 48).

### Ticket 14 (thème de la maquette v5)

- `index.css` : les jetons de la maquette sont déclarés dans `@theme` sous `--color-<nom>` (classes `bg-panel`, `text-bad`, `ring-accent`…) et `--radius`. Boutons, champs et barre du haut ont un style de base dans ce fichier. Le focus utilise `--color-accent`.
- Le plein écran sous 900 px passe par la classe `.drawer-panel`, posée par `SheetContent` (tiroir de détail et de création) ; `[role="dialog"]` n'est plus visé. `faint` reste réservé au décor (contraste 3:1).
- Styles posés sur tous les composants du ticket : `TopBar` (`px-5`, barre collante translucide), `Board`/`Column` (`.col-body` sur `--panel`, en-têtes `--muted`), `CardTile` (anneau `ring-accent`, pastilles `-soft` choisies par `badge.kind` : `bad`, `warn`, `ok`), `AgentWorking` (`text-agent`), tiroir (tête, corps, pied), formulaires, `AdminPage`, `SignInPage`, `NotFoundPage`, `components/ui/*`.
- `index.css` définit les boutons `button.btn-danger` (Supprimer, Désactiver, Retirer) et `button.btn-ghost` (Annuler, Modifier, Se déconnecter, Compte), en plus du primaire (`type=submit`).

### Ticket 11 (bout en bout léger)

- `web/e2e/capture.mjs` n'est pas dans le bloc `factory-skeleton` (ce n'est pas du Python) : créé à l'étape code. `playwright-core` reste hors du dépôt (`~/.cache/kanban-capture`, variable `KANBAN_CAPTURE_HOME`). Sortie 1 sur erreur JavaScript, violation de CSP, débordement à 390 px, CLS >= 0,1, animation sous `reducedMotion: "reduce"` après un déplacement. Aucun navigateur dans les tests : `tests/test_e2e_server.py` lit le texte du script et lance `node --check`.
- `scripts/e2e_server.py` : jeton de test `e2e-token`, domaine `127.0.0.1:8443` et administrateur `admin@example.org` en dur. `main` refuse tout `--host` autre que `127.0.0.1` (code 2). Il ajoute la racine du dépôt à `sys.path` pour se lancer par `python scripts/e2e_server.py`. Le certificat auto-signé vient de `openssl` (dossier temporaire). Options : `--dist` (défaut `web/dist`), `--work`.
- Cartes semées par le cœur avant `create_app` (même base) : 8 `todo`, 4 `needs_info`, 5 `in_progress`, 5 `in_review`, 6 `done`, 2 en Échec (trois rejets).
- Écart constaté, hors ticket : `app/web/static.py` exige la balise exacte `<meta name="csp-nonce" content="__CSP_NONCE__">`, mais Vite écrit `... />` dans `web/dist/index.html` : le serveur refuse de démarrer avec le vrai `dist`. À corriger par un ticket avec test rouge.

### Ticket 15 (balise du nonce du vrai build)

- `app/web/static.py` : `_NONCE_TAG` devient un motif `<meta name="csp-nonce" content="__CSP_NONCE__"\s*/?>` (barre finale facultative, comme l'écrit Vite). Il doit y avoir une seule occurrence du motif et une seule de `__CSP_NONCE__`. Cela corrige l'écart noté au ticket 11. `tests/test_web_static.py` lit `web/index.html` pour que tout écart futur casse `make check`.
