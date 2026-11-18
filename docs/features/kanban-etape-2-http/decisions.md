# Étape 2 du Kanban : HTTP et authentification — décisions du questionnement

Notes de travail, prises au fil du questionnement. Elles servent de source à `spec.md`.

## Q1 — Où vit le serveur MCP HTTP ? → C

Une **nouvelle racine de composition** (par exemple `app/server.py`) monte l'API existante (`app.main:app`) et l'application MCP HTTP du Kanban (sous `/mcp`) dans **un seul processus uvicorn**, derrière Caddy.

Pourquoi :
- les contrats import-linter restent vrais (`app.main` ↛ `app.kanban` et l'inverse) : seule la racine connaît les deux ;
- un seul processus écrit dans SQLite, et `recover_interrupted_runs` au démarrage reste correct (il suppose qu'un seul processus possède la base) ;
- un seul service à déployer (spec de vision, l.183).

## Q2 — Stockage et vérification des jetons → A

Une variable par acteur dans `.env` : `KANBAN_TOKEN_USER`, `KANBAN_TOKEN_TRIAGE`, `KANBAN_TOKEN_WORKER`, `KANBAN_TOKEN_REVIEWER`.

- L'acteur d'une requête est **déduit du jeton Bearer**, jamais d'un argument déclaré (spec de vision, l.197).
- Comparaison en temps constant (`hmac.compare_digest`).
- Le serveur **refuse de démarrer** si un jeton manque, fait moins de 32 caractères, ou est identique à un autre.

Pourquoi : mono-utilisateur, 4 identités fixes ; pas besoin d'émission ni de révocation en base. La rotation se fait en changeant `.env` puis en redémarrant. OAuth 2.1 (prévu par MCP pour HTTP) est hors de portée et noté comme évolution possible.

## Q3 — Périmètre de l'étape → A

L'étape 2 se limite à : **MCP en HTTP sous `/mcp`**, authentification par acteur, déploiement sur Hetzner. **Pas d'API REST du Kanban** : elle viendra à l'étape 5 avec l'interface web, son premier client réel.

Pourquoi : plus petite tranche verticale déployable (YAGNI). La story 24 (mêmes règles par MCP et HTTP) est garantie par le cœur hexagonal : les règles vivent dans `board`, les adaptateurs ne font que traduire.

## Q4 — Où vérifier le jeton, comment l'acteur arrive à l'outil → A

Un **middleware ASGI maison** devant `/mcp` :
- il lit `Authorization: Bearer …` et le compare aux 4 jetons avec `compare_digest` ;
- si le jeton est absent ou inconnu, il répond **401 avant la couche MCP** ;
- s'il est reconnu, il dépose l'acteur dans le `scope` de la requête, et l'outil le relit via le **contexte de requête MCP**, jamais par une `contextvar` (la tâche de session du SDK peut ne pas en hériter) ;
- le transport HTTP MCP tourne en mode **sans état** (`stateless_http=True`) : chaque requête est authentifiée seule.

Pourquoi : il n'y a qu'un gardien, qu'aucun outil ne peut contourner ni oublier, et une requête anonyme n'atteint jamais le code du protocole. Le middleware se teste sans MCP et se réutilisera pour l'API REST de l'étape 5. Le `TokenVerifier` du SDK est écarté : il est pensé pour OAuth 2.1 (`issuer_url`), et son API est instable.

À vérifier par l'architecte, sur le SDK installé : le chemin exact du `scope` jusqu'au contexte de l'outil, et le comportement de `stateless_http`.

## Q5 — Le mode stdio reste-t-il ? → A

Les deux modes restent. Les six outils sont écrits **une seule fois** et ne capturent plus `actor` dans une fermeture : ils obtiennent l'acteur par un **fournisseur injecté**.
- En stdio, le fournisseur renvoie toujours la valeur de `KANBAN_ACTOR`.
- En HTTP, il lit l'acteur que le middleware a déposé dans le contexte de la requête.
- Au démarrage en HTTP, `recover_interrupted_runs` est appelé avec l'acteur `"user"`. C'est une action du système pour le compte du propriétaire du tableau, et aucune requête n'est encore arrivée.

Pourquoi :
- le stdio reste utile en local avec Claude Code, sans réseau ni jeton ;
- les tests de l'étape 1 continuent de le couvrir ;
- garder la fermeture en HTTP figerait un seul acteur pour toutes les requêtes, ce qui serait une usurpation d'identité ;
- deux serveurs séparés dupliqueraient les outils.

À vérifier par l'architecte : `board` accepte bien `"user"` pour `recover_interrupted_runs`.

## Q6 — Comment les agents de l'étape 3 parleront au tableau → A

Les agents passeront par **MCP en HTTP local** (`http://127.0.0.1:8000/mcp`). Chacun enverra son propre jeton Bearer dans les en-têtes de `mcp_servers` (`KANBAN_TOKEN_WORKER`, `KANBAN_TOKEN_REVIEWER`, `KANBAN_TOKEN_TRIAGE`). Rien n'est codé pour l'étape 3 maintenant : on fige seulement le principe.

Conséquence pour l'étape 2 : le middleware ne fait **aucune exception pour localhost** ni pour une adresse d'origine. Une requête sans jeton valide reçoit 401, d'où qu'elle vienne.

Pourquoi :
- il n'y a qu'un seul gardien, testé une fois ;
- l'identité vient toujours de la connexion ;
- les quatre jetons ont chacun un vrai usage ;
- un agent détourné par une injection de prompt ne peut faire que ce que son jeton autorise, sans privilège de plus qu'un client extérieur ;
- faire confiance à `127.0.0.1` ouvrirait la porte à tout processus du conteneur et à toute SSRF (le serveur piégé pour appeler sa propre adresse locale), c'est-à-dire au problème du « député confus ».

Écartés :
- MCP en processus avec un acteur fixe : ce serait une deuxième porte d'entrée qui contourne le middleware ;
- appels directs à `board` : les agents perdraient MCP.

## Q7 — Où vit la base SQLite en production → A

Un **volume Docker dédié** `kanban-data:/data`, avec `KANBAN_DB=/data/kanban.db` dans `docker-compose.yml`. Le `Dockerfile` crée `/data`, qui appartient à l'utilisateur `app` (comme `/work`).

- La sauvegarde se fait par `sqlite3 /data/kanban.db ".backup <copie>"`, qui donne une copie cohérente même en WAL. Elle est documentée dans le README et n'est pas automatisée à cette étape.
- Le `CMD` du `Dockerfile` lance `app.server:app` (découle de Q1).
- Le `Caddyfile` ne change pas : il transmet déjà tous les chemins, `/mcp` compris.

Pourquoi :
- aujourd'hui, la base irait dans `/home/app/.kanban-agent/`, qu'aucun volume ne couvre ; un rebuild l'effacerait sans erreur ;
- un volume à part donne à l'état durable un cycle de vie séparé du code jetable, et dit clairement quoi sauvegarder.

Écartés :
- sous `/work` : les agents y écrivent ; un agent détourné toucherait la base en contournant `board` et le middleware ;
- un dossier de l'hôte monté (bind mount) : permissions à aligner sur l'UID de `app`, moins portable, sans gain réel.

## Q8 — Comment Claude Code, sur le Mac, se branche sur le tableau en production → A

Configuration **utilisateur** de Claude Code, lancée sur le Mac :
`claude mcp add --transport http --scope user kanban https://2-29-182-174.sslip.io/mcp --header "Authorization: Bearer <jeton user>"`.

- Le jeton est rangé dans `~/.claude.json`, en clair, mais hors de tout dépôt. Pour un outil mono-utilisateur, le risque est accepté. En cas de fuite, on change le jeton dans `.env` sur le serveur, puis on redémarre (Q2).
- Le README documente aussi la variante sans secret : un `.mcp.json` (ou `.mcp.json.example`) avec `"Authorization": "Bearer ${KANBAN_TOKEN_USER}"`, que Claude Code remplace au démarrage.
- Le jeton `user` donne à Claude Code tous les droits du propriétaire du tableau : Claude Code agit en son nom.

Pourquoi : c'est la voie la plus simple pour l'usage quotidien, et elle garde le secret hors de Git. Un jeton commité resterait dans l'historique même après suppression du fichier. Il voyagerait avec chaque clone, chaque CI et chaque passage du dépôt en public. gitleaks bloquerait d'ailleurs le commit.

Écartée : le stdio seul en local, qui ne teste jamais le vrai chemin HTTPS + jeton.

## Q9 — Comment tester l'authentification → B

Deux niveaux de tests :
- **En processus** (`httpx.ASGITransport` ou `TestClient` de Starlette, lifespan compris) :
  - le middleware seul, sans MCP ;
  - 401 sans jeton ;
  - 401 avec un jeton inconnu ;
  - refus de démarrer si un jeton manque, fait moins de 32 caractères ou est en double.
- **Un test de bout en bout** :
  - il lance un vrai uvicorn sur un port libre, avec une base temporaire ;
  - il se connecte avec le client MCP officiel (`streamablehttp_client`) et le jeton `worker` ;
  - il appelle `add_comment`, puis vérifie que `author == "worker"`.

Pourquoi : c'est la pyramide de tests. Beaucoup de tests rapides couvrent la règle. Un seul test lent prouve que les pièces s'assemblent vraiment : le lifespan MCP lancé par l'app parente, le transport HTTP réel et l'acteur relu depuis le contexte de requête. Un test qui ne démarre pas l'application comme en production peut manquer un lifespan oublié. Le socle l'a déjà montré : un import cassé n'avait été vu que par le smoke test.

Écartées :
- A, en processus seulement : on ne prouve jamais le vrai client par le vrai transport ;
- C, uvicorn réel seulement : tout serait lent et fragile, et le middleware ne pourrait pas être testé seul.

## Q10 — Protection DNS rebinding du SDK MCP → A

La spec pose l'exigence ; l'architecte choisit comment l'obtenir. Le serveur MCP HTTP accepte l'en-tête `Host` public (`2-29-182-174.sslip.io`) et `127.0.0.1:8000` (agents de l'étape 3), et refuse tout autre Host.

Pourquoi : la question porte sur le *comment* (la configuration du SDK installé), pas sur le *quoi*. Sans cette exigence, la protection par défaut du SDK pourrait refuser le Host public derrière Caddy, et les tests locaux passeraient quand même. Le test de bout en bout et le smoke test de production doivent donc passer par un Host réel.
