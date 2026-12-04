# Architecture : pare-feu de sortie du conteneur

Status: approved

Spec : `docs/features/pare-feu-sortie/spec.md` (approuvée, 26 histoires, 23 critères).

## Plan

Le conteneur `agent` perd tout accès direct au réseau. Il vit sur un réseau Docker `interne` (`internal: true`, passerelle `isolated`). Sa seule sortie est un nouveau service `proxy`, sur les réseaux `interne` et `default`. Caddy rejoint les deux réseaux. Le proxy est un petit module Python de la bibliothèque standard (`app/egress/proxy.py`), lancé dans une image `python:3.12-slim` épinglée par empreinte, non root, sans port publié.

L'application lit une seule variable, `EGRESS_PROXY_URL`, dans `create_app`. Elle la passe au vérificateur Firebase (proxy explicite, `trust_env=False` gardé) et au runner du SDK (`HTTPS_PROXY` et `HTTP_PROXY` posés dans `ClaudeAgentOptions.env`). L'image pose `EGRESS_PROXY_REQUIRED=1` : dans l'image, un proxy absent est une erreur de démarrage.

Trois niveaux de preuve :
1. `make check` : le proxy par son seam TCP, `create_app`, `SdkRunner`, le contrat Compose et le déploiement.
2. Un job CI `pare-feu` lance le vrai `docker compose` et vérifie les critères 1 à 10 depuis le conteneur `agent`.
3. `server-deploy.sh` vérifie, après `/health`, que le proxy sort, que l'agent ne joint pas `169.254.169.254` et qu'il ne résout aucun nom externe.

## Vérifications faites (points à trancher)

### 1. Choix du proxy : un proxy Python maison, stdlib seule

Candidats examinés dans leur documentation ou leur code source :

- **tinyproxy** : rejeté. `Allow`/`Deny` filtrent les **clients**, `Filter` filtre des noms ou des URL par expression régulière. Aucune règle ne porte sur l'adresse résolue de la destination (`docs/man5/tinyproxy.conf.txt.in`, dépôt `tinyproxy/tinyproxy`).
- **squid** (`ubuntu/squid`) : possible, mais deux défauts lus dans le code (`src/acl/DestinationIp.cc`, `src/ipcache.cc`, branche `master`) :
  - l'ACL `dst` résout le nom par le cache `ipcache`, puis le transfert résout de nouveau. La durée d'une entrée est bornée par `negative_dns_ttl` (1 min par défaut). Une entrée qui expire entre le contrôle et la connexion rouvre la fenêtre du DNS rebinding. Le critère « décide sur l'adresse résolue **et s'y connecte** » n'est pas tenu par construction ;
  - si la résolution échoue pendant le contrôle, l'ACL rend « pas de correspondance » (commentaire `XXX` du code). Une règle `deny` ne s'applique donc pas : c'est une ouverture en cas de panne.
  - En plus : format de log par `annotate_transaction` et `note`, démarrage en root puis changement d'utilisateur, aucun test dans `make check`.
- **Proxy Python maison** : retenu. Il résout le nom, vérifie **toutes** les adresses, puis se connecte à l'une de ces adresses numériques. Pas de deuxième résolution, donc pas de rebinding possible. Les règles sont testées dans `make check` par le seam TCP, avec un résolveur et une connexion injectés (F-016, F-019). Le log a exactement le format de la spec.

Écart avec la spec : elle demande un proxy « éprouvé » et cite squid en exemple. Voir la question ouverte Q1.

**Règle d'adresse** (vérifiée avec `ipaddress` de Python 3.12.12). `is_global` seul ne suffit pas : il rend `True` pour `224.0.0.1`, `ff02::1`, `64:ff9b::7f00:1` (NAT64 vers la boucle locale), `::ffff:0:7f00:1` (SIIT), `::7f00:1` (IPv4 compatible), `fec0::1` et `5f00::1`. La règle est donc :

- IPv4 : permise si `is_global`, pas `is_multicast`, hors de `192.0.0.0/24`.
- IPv6 : permise seulement dans `2000::/3` **et** `is_global`, hors de `2002::/16` (6to4) et `2001::/32` (Teredo). Cela exclut les adresses mappées `::ffff:0:0/96`, SIIT, compatibles, NAT64, `fc00::/7`, `fe80::/10`, `fec0::/10`, `ff00::/8`, `5f00::/16` et `3fff::/20`.
- Un nom qui résout vers **au moins une** adresse refusée est refusé en entier.

**Image** : `python:3.12-slim@sha256:5b5fe805d367f8f5a359ded6ab2652b7f9a206453ee6ee789c0045ba6ec15016`. C'est l'empreinte de l'index multi-architecture, lue le 2026-12-02 par `docker buildx imagetools inspect python:3.12-slim`. Le ticket 02 la relit par la même commande et l'écrit dans `docker-compose.yml`.

### 2. Proxy dans le CLI

- `claude-agent-sdk==0.2.183` (épinglé dans `requirements.txt`) embarque le CLI `2.1.326`. Dans `claude_agent_sdk/_internal/transport/subprocess_cli.py`, l'environnement du processus vaut `{**os.environ (sans CLAUDECODE), "CLAUDE_CODE_ENTRYPOINT": ..., **options.env, ...}`. `ClaudeAgentOptions.env` **fusionne** donc avec l'environnement du processus, et ses valeurs gagnent.
- Les chaînes du CLI embarqué montrent :
  - le client de l'API lit `https_proxy`, `HTTPS_PROXY`, `http_proxy`, `HTTP_PROXY` et `NO_PROXY` ;
  - `WebFetch` fait un contrôle préalable vers `https://api.anthropic.com/api/web/domain_info`, puis télécharge avec un proxy tiré de `https_proxy`/`HTTPS_PROXY` (le message `EGRESS_BLOCKED` existe) ;
  - `WebSearch` s'exécute côté Anthropic, par l'API.
- Le contrôle de résolution DNS locale (`CLAUDE_CODE_PROXY_RESOLVES_HOSTS`) ne concerne que l'outil `Monitor` (WebSocket). Cet outil n'est pas dans la liste blanche de l'agent.
- Preuve d'exécution réelle : critère 23 (production). Le CI ne peut pas lancer le CLI sans identifiants.

Choix : `build_options` pose `HTTPS_PROXY` et `HTTP_PROXY` de façon explicite, depuis `EGRESS_PROXY_URL`. On ne compte pas sur l'héritage. Le seam 3 le prouve.

### 3. Firebase

- Variable : `EGRESS_PROXY_URL`. Valeur en production : `http://proxy:3128`. Elle est posée dans `docker-compose.yml` (`environment:` du service `agent`), **pas** dans `.env`. `.env.example`, `deploy.yml` et la liste de `deploy-hook.sh` ne changent donc pas.
- Elle est lue par `create_app`. Elle est validée par `^http://[A-Za-z0-9.-]{1,253}:[0-9]{1,5}$`. Sinon : `ConfigError("EGRESS_PROXY_URL est invalide.")`, sans la valeur.
- Marqueur de production : `ENV EGRESS_PROXY_REQUIRED=1` dans le `Dockerfile`. Avec ce marqueur et sans proxy, `create_app` lève `ConfigError("EGRESS_PROXY_URL est obligatoire.")`. Sans le marqueur, le proxy reste facultatif. Les tests, `scripts/e2e_server.py` et le lancement local hors Docker ne changent pas.
- `httpx` 0.28.1 accepte `proxy=` dans `AsyncClient` (vérifié). `fetch_google_keys(proxy=...)` garde `trust_env=False` : seul le proxy passé en argument est utilisé, jamais `HTTPS_PROXY` de l'environnement.

### 4. DNS sur un réseau `internal: true`

- Advisory GHSA-mq39-4gv4-mvpx (CVE-2024-29018) : avant Moby 25.0.5 et 26.0.0, le DNS intégré transmettait les requêtes externes d'un réseau interne par l'espace réseau de l'hôte. C'était une fuite par DNS. Depuis le correctif, un conteneur rattaché **seulement** à des réseaux internes ne résout que les noms des conteneurs. Le critère 2 tient donc avec un Docker à jour. Docker Desktop n'est pas concerné.
- Parade si un serveur avait un Docker ancien : le contrôle DNS du déploiement échoue (contrôle 3 de `server-deploy.sh`). Ne jamais poser `dns:` sur `agent`.
- Hôte : sur un réseau interne, le pont a une adresse sur l'hôte. L'agent joindrait alors tout service de l'hôte qui écoute sur `0.0.0.0`. L'option `com.docker.network.bridge.gateway_mode_ipv4: isolated` retire cette adresse (documentation Docker, « Port publishing », section « Gateway modes »). Elle existe depuis Docker 28.0.0 (moby#49262). Docker local : 28.4.0.

### 5. Contrôles

- `scripts/deploy-hook.sh` et `deploy/cloud-init.yml` ne changent pas :
  - la commande `logs` lance déjà `docker compose logs --tail 300`, qui inclut le service `proxy` (critère 20) ;
  - les contrôles vivent dans `scripts/server-deploy.sh`, lu depuis le commit visé ;
  - le réseau et le service viennent du clone et de `docker compose` (critère 21) ;
  - l'identité des deux fichiers reste vérifiée par `tests/test_deploy.py`.
- `docker compose logs --help` dit « Number of lines to show from the end of the logs », sans préciser « par conteneur ». À vérifier au ticket 00 (Q4).

### 6. Documentation

Voir le ticket 06 : README, `docs/architecture.md`, `CLAUDE.md`.

## Modules et fichiers touchés

Liste complète. Le garde refuse un fichier source absent de cette liste.

| Fichier | Créé / modifié | Rôle |
|---------|----------------|------|
| `app/egress/__init__.py` | créé | Paquet vide. |
| `app/egress/proxy.py` | créé | Proxy `CONNECT` autonome, stdlib seule, aucun import de `app`. Lancé par `python -I /opt/egress/proxy.py`. |
| `app/server.py` | modifié | Lit `EGRESS_PROXY_URL` et `EGRESS_PROXY_REQUIRED`, passe le proxy au vérificateur et au runner. |
| `app/identity/firebase.py` | modifié | `fetch_google_keys(proxy=)`, `FirebaseVerifier(..., proxy=)`. |
| `app/orchestrator/sdk_runner.py` | modifié | `SdkRunner(..., proxy=)`, `build_options(..., proxy=)`, contrôle préalable du proxy. |
| `app/orchestrator/ports.py` | modifié | `EgressUnavailable` (exception, sans entrée-sortie). |
| `app/orchestrator/reconciler.py` | modifié | `EgressUnavailable` → Échec `error`, cause lisible. |
| `scripts/egress_probe.py` | créé | Sondes lancées **dans** le conteneur `agent` (`python -I -`, script sur stdin), résultat en JSON. Modes `stack` et `deploy`. |
| `scripts/egress_stack_check.py` | créé | Pilote CI sur l'hôte : `docker compose exec`, `logs`, `stop`/`start` ; vérifie les critères 1 à 10. |
| `scripts/server-deploy.sh` | modifié | Trois contrôles après `/health`. |
| `docker-compose.yml` | modifié | Réseaux `interne` et `default`, service `proxy`, `EGRESS_PROXY_URL` sur `agent`. |
| `Dockerfile` | modifié | `ENV EGRESS_PROXY_REQUIRED=1`. |
| `.github/workflows/ci.yml` | modifié | Job `pare-feu`. |
| `pyproject.toml`, `uv.lock` | modifiés | Dev : `pyyaml`, `types-pyyaml` (lecture du Compose par les tests). |
| `README.md`, `docs/architecture.md`, `CLAUDE.md` | modifiés | Critère 22. |
| `tests/test_egress_proxy.py` | créé | Seam 1 bis (proxy par TCP). |
| `tests/test_egress_app.py` | créé | Seam 2 (`create_app`). |
| `tests/test_egress_runner.py` | créé | Seam 3 (`build_options`, `SdkRunner`, `reconcile_once`). |
| `tests/test_deploy.py` | modifié | Seam 4 (Compose, image, `server-deploy.sh`). |

Inchangés, par décision : `scripts/deploy-hook.sh`, `deploy/cloud-init.yml`, `.github/workflows/deploy.yml`, `.github/workflows/logs.yml`, `.env.example`, `Caddyfile`, `scripts/e2e_server.py`.

```factory-skeleton
app/egress/__init__.py
app/egress/proxy.py
scripts/egress_probe.py
scripts/egress_stack_check.py
```

## Interfaces

### `app/egress/proxy.py` (module profond)

```python
Resolver = Callable[[str, int], Awaitable[list[str]]]  # nom -> adresses numériques
Connector = Callable[[str, int], Awaitable[tuple[asyncio.StreamReader, asyncio.StreamWriter]]]


async def start_proxy(
    host: str,
    port: int,
    *,
    resolve: Resolver | None = None,
    connect: Connector | None = None,
    log: Callable[[str], None] | None = None,
    clock: Callable[[], datetime] | None = None,
) -> asyncio.Server: ...
def main() -> None: ...  # écoute 0.0.0.0:3128, log sur stdout
```

Comportement (contrat) :

- Lit la ligne de requête et les en-têtes jusqu'à `\r\n\r\n`, 8 Kio au plus, en 10 s au plus. Les en-têtes sont lus puis jetés, jamais journalisés.
- Seule la méthode `CONNECT` est acceptée. Autre méthode : `405`, raison `requête refusée`.
- L'autorité doit être `nom:port` ou `[ipv6]:port`. Le nom suit `[A-Za-z0-9.-]{1,253}` et le port `[0-9]{1,5}`. Sinon : `400`, raison `requête invalide`, destination remplacée par `-`.
- Port différent de 443 : `403`, raison `port interdit`. Aucune résolution.
- Résolution par `resolve`. Échec ou liste vide : `502`, raison `nom introuvable`.
- Une adresse refusée par la règle d'adresse : `403`, raison `adresse non globale`.
- Sinon, connexion à une adresse **vérifiée** (IPv4 d'abord, 10 s chacune), réponse `200 Connection established`, puis copie des octets dans les deux sens. La copie est coupée après 15 min sans trafic dans aucun sens : un seul délai pour les deux sens, remis à zéro par le trafic dans l'un ou l'autre. Au plus 64 connexions en attente d'en-têtes complets ou de résolution ; au-delà, la connexion est fermée sans réponse ni log. La résolution est bornée à 5 s (un nom trop lent donne `502`). 64 tunnels au plus en même temps (`503` au-delà, raison `trop de connexions`).
- Une ligne de log par refus, et rien d'autre sur stdout : `<date ISO 8601 UTC> refus <hôte:port> <raison>`. Une sortie acceptée ne produit aucune ligne.

### `app/server.py`

`create_app(env=None, *, runner=None, clock=None, verifier=None)` : signature inchangée.
- `EGRESS_PROXY_REQUIRED=1` et proxy absent : `ConfigError("EGRESS_PROXY_URL est obligatoire.")`.
- Proxy invalide : `ConfigError("EGRESS_PROXY_URL est invalide.")`.
- Proxy valide : `FirebaseVerifier(project_id, clock=clock, proxy=url)` et `SdkRunner(credentials=..., proxy=url)`.

### `app/identity/firebase.py`

- `fetch_google_keys(proxy: str | None = None)` : `httpx.AsyncClient(timeout=5.0, follow_redirects=False, trust_env=False, proxy=proxy)`.
- `FirebaseVerifier(project_id, *, fetch_keys=None, clock=None, proxy=None)` : sans `fetch_keys`, il télécharge avec `fetch_google_keys(proxy=proxy)`.
- Proxy injoignable ou `403` du proxy : `IdentityUnavailable`, donc `503` (comportement existant).

### `app/orchestrator/sdk_runner.py` et `ports.py`

- `build_options(request, *, credentials, proxy=None)` : avec `proxy`, `env` contient `HTTPS_PROXY` et `HTTP_PROXY` égaux à `proxy`, sur les deux sources de facturation. Sans proxy, aucune de ces clés.
- `SdkRunner(*, credentials, proxy=None, query=...)` : avec `proxy`, `run` ouvre d'abord une connexion TCP vers l'hôte et le port du proxy (2 s), puis la ferme. En cas d'échec, `run` lève `EgressUnavailable` sans appeler `query`.
- `ports.EgressUnavailable(Exception)`.
- `reconciler` : `except EgressUnavailable` → `_close(..., "failed", None, _EGRESS_CAUSE)`. Raison de l'Échec : `error`. Cause : « sortie réseau indisponible (proxy arrêté), relancer la carte plus tard ». La boucle continue (comportement existant).

### `scripts/egress_probe.py` et `scripts/egress_stack_check.py`

- `egress_probe.py`, stdlib seule, lancé par `docker compose exec -T agent python -I - <mode> < scripts/egress_probe.py`. Il écrit un JSON `{"<sonde>": {"ok": bool, "detail": str}}`.
  - Mode `deploy` : `sortie` (CONNECT `www.googleapis.com:443` puis HTTPS 200 sur l'URL des clés Google), `metadonnees` (TCP direct `169.254.169.254:80` en échec, et CONNECT `169.254.169.254:443` en `403`), `dns` (`getaddrinfo("example.com")` en échec). Code de sortie 0 seulement si toutes passent.
  - Mode `stack` : toutes les sondes des critères 1 à 6 et 9, chacune avec une destination unique.
- `egress_stack_check.py` : pilote sur l'hôte de la CI. Il lance les sondes, lit `docker compose logs --no-log-prefix proxy`, compte les lignes par destination (critères 7 à 9), puis arrête le proxy, sonde (critère 10) et le relance. Message clair et code non nul au premier écart.

## Seams sous test

| Seam | Interface | Critères |
|------|-----------|----------|
| 1 bis | `start_proxy("127.0.0.1", 0, resolve=faux, connect=faux, log=liste, clock=fixe)` et un client TCP | 3, 4, 5, 6, 7, 8, 9 (règles et log) ; F-014 : le refus passe par l'entrée exposée (le socket) |
| 1 | Pile réelle : `scripts/egress_stack_check.py` dans le job CI `pare-feu` | 1 à 10 |
| 2 | `create_app(env, verifier=None)` avec un faux proxy local (serveur asyncio qui note les `CONNECT` et répond `502`), ou un port fermé | 11, 12, 14, démarrage refusé |
| 3 | `build_options(..., proxy=)`, `SdkRunner(proxy=port fermé, query=faux)`, `Orchestrator.reconcile_once()` avec un faux runner qui lève `EgressUnavailable` | 13, 15 |
| 4 | `tests/test_deploy.py` : lecture YAML de `docker-compose.yml`, du `Dockerfile` et de `server-deploy.sh` | 16, 17, 19, 21 |

Notes de test :

- Critère 14 « seulement par lui » : le test pose `HTTPS_PROXY` vers un **autre** faux proxy dans `os.environ` (`monkeypatch`). Seul le proxy de `EGRESS_PROXY_URL` reçoit le `CONNECT www.googleapis.com:443`.
- Critère 12 : `POST /api/session` avec un jeton RS256 au `kid` quelconque et le proxy sur un port fermé donne `503` et `identity_unavailable`.
- Critère 11 : caractérisation (`factory_green_ok`), proxy sur un port fermé, cookie valide, `GET /api/me` → 200.
- F-018 : les tests lisent l'empreinte, les réseaux et `EGRESS_PROXY_URL` dans les vrais fichiers. Ils vérifient aussi que le `EGRESS_PROXY_URL` de `docker-compose.yml` pointe vers le nom et le port du service `proxy`.
- Proxy autonome : un test copie `app/egress/proxy.py` **seul** dans un dossier vide, le lance par `python -I`, et constate qu'il répond (aucun import de `app`).

## Données et configuration

- `docker-compose.yml` :
  - `networks: interne: {internal: true, driver_opts: {com.docker.network.bridge.gateway_mode_ipv4: isolated}}` et `default` ;
  - `agent` : `networks: [interne]`, `EGRESS_PROXY_URL: http://proxy:3128` ;
  - `caddy` : `networks: [interne, default]` ;
  - `proxy` : `image: python:3.12-slim@sha256:...`, `command: ["python", "-I", "/opt/egress/proxy.py"]`, `volumes: ["./app/egress/proxy.py:/opt/egress/proxy.py:ro"]`, `user: "65534:65534"`, `read_only: true`, `cap_drop: [ALL]`, `security_opt: ["no-new-privileges:true"]`, `networks: [interne, default]`, `restart: unless-stopped`, pas de `ports:`, `mem_limit: 128m`, `healthcheck` par connexion TCP locale sur 3128 ;
  - `name: agent-hetzner` et volumes inchangés ; `agent` dépend de `proxy` (`depends_on`).
- `Dockerfile` : `ENV EGRESS_PROXY_REQUIRED=1`.
- Les sous-processus de conversion (pandoc, Typst, `chart_draw`) gardent leur environnement minimal, sans proxy.

## Menaces

| Id | Menace | Protection | Preuve |
|----|--------|------------|--------|
| E1 | SSRF par DNS : un nom public résout vers une adresse privée (`169.254.169.254.nip.io`). | Le proxy résout et vérifie toutes les adresses. | Seam 1 bis, critère 4 en CI. |
| E2 | DNS rebinding entre le contrôle et la connexion. | Connexion à l'adresse numérique vérifiée, sans deuxième résolution. | Seam 1 bis : le faux résolveur répond public puis privé ; la connexion part vers l'adresse publique, ou rien. |
| E3 | Formes d'adresse détournées : mappée, SIIT, NAT64, 6to4, Teredo, compatible, multicast. | Règle d'adresse (IPv6 seulement dans `2000::/3`). | Seam 1 bis, un cas par plage (F-019). |
| E4 | Client qui ignore le proxy (outil, bibliothèque). | `agent` seulement sur `interne`, sans route. | Critère 1 en CI, contrôle `metadonnees` au déploiement. |
| E5 | Exfiltration par requêtes DNS. | Réseau interne seul ; Docker corrigé (CVE-2024-29018). | Critère 2 en CI, contrôle `dns` au déploiement. |
| E6 | Services de l'hôte joints par la passerelle du pont interne. | `gateway_mode_ipv4: isolated`. | Contrat Compose (seam 4). Risque résiduel si Docker < 28 : l'option y est probablement ignorée sans erreur, et `agent` joindrait alors les services de l'hôte sur l'adresse du pont. La garantie vient de Docker ≥ 28, installé par `deploy/cloud-init.yml` (`docker-ce` depuis download.docker.com) ; le serveur actuel tourne en 29.10.0. Aucune sonde ne le prouve (Q3). |
| E7 | Canal vers un port exotique (SSH, SMTP). | `CONNECT` vers 443 seulement ; autre méthode refusée. | Critère 5. |
| E8 | Secrets dans les logs (`Authorization`, jeton, corps). | En-têtes jetés sans lecture de valeur ; contenu du tunnel jamais lu ; une ligne fixe par refus. | Critère 9, seam 1 bis. |
| E9 | Injection dans les logs par un nom d'hôte piégé. | Nom validé par motif strict avant tout log ; sinon `-`. | Seam 1 bis. |
| E10 | Le proxy devient une porte d'entrée. | Aucun port publié, non root, `read_only`, `cap_drop: ALL`, image épinglée. | Critère 16, seam 4. |
| E11 | Saturation du proxy par l'agent. | 64 tunnels au plus, délais d'en-têtes et d'inactivité, 128 Mo. | Seam 1 bis (délai d'en-têtes, plafond). |
| E12 | Panne du proxy qui rouvre l'accès direct. | Fermé par construction (réseau interne). | Critère 10. |
| E13 | Le vérificateur Firebase suit un proxy de l'environnement. | `trust_env=False` gardé, proxy passé en argument. | Critère 14. |
| E14 | Agent qui rejoint Caddy, sur le réseau interne. | Caddy ne sert que le site (`reverse_proxy agent:8000`), aucun proxy de transfert ; le proxy refuse les adresses privées. | Revue. |
| E15 | Mise à jour amont de l'image du proxy. | Empreinte épinglée, relue à chaque changement. | Seam 4. |

Frontières franchies : agent → proxy → Internet ; serveur → Google (Firebase) par le proxy ; configuration de production (`docker-compose.yml`, `Dockerfile`) ; chaîne de déploiement (`server-deploy.sh`) et CI.

## Risques acceptés

- Le web public reste ouvert en 443 (Q1 de la spec). Une injection peut toujours exfiltrer vers un site public. Le pare-feu ferme le SSRF, pas l'exfiltration.
- Le proxy est du code maison (environ 200 lignes). Sa surface est petite, mais il n'a pas l'âge de squid (Q1).
- Critère 4 en CI : il dépend du service public `nip.io`. Une panne de `nip.io` rend la CI rouge (échec fermé, pas une fausse réussite).
- Caddy garde une sortie libre (Let's Encrypt), hors périmètre.
- Une coupure du proxy bloque les nouvelles connexions et les cartes (Q3 de la spec). Les clés Google déjà en cache (24 h au plus) gardent la connexion possible un temps.
- Un déploiement dont un contrôle échoue laisse tourner la nouvelle version. Aucun retour arrière automatique, comme pour `/health`.
- Le comportement réel du CLI derrière le proxy (API et `WebFetch`) n'est prouvé qu'en production (critère 23).

## Changements d'architecture

<!-- Rempli par le développeur, à l'étape code (F-009). -->

Ticket 05 :

- `scripts/egress_probe.py` a un troisième mode, `arret` : le proxy arrêté, un CONNECT par le proxy et une connexion directe échouent (critère 10). Le mode `stack` couvre les critères 1 à 6 et 9 ; il envoie 12 refus, un par destination unique (les 9 destinations des critères 3 et 4, puis `example.com` sur les ports 80, 22 et 8443).
- Chaque CONNECT des sondes porte un en-tête `Authorization: Bearer ...` factice. Les logs du proxy ne doivent jamais le contenir (critère 9).
- `scripts/egress_stack_check.py` : `ComposeStack` (commandes `docker compose`), `check_stack` (sondes `stack`, logs, arrêt, sondes `arret`, relance toujours faite) et `main`. Il compte une ligne de refus par destination, avec sa raison, et refuse toute autre ligne ou tout secret.
- Job CI `pare-feu` : `.env` de test écrit par le job (jeton généré par `openssl rand`), `docker compose up -d --build --wait agent proxy`, puis le pilote. Caddy n'est pas lancé.

Ticket 07 :

- `app/egress/proxy.py` : constantes `_MAX_PENDING = 64` et `_RESOLVE_TIMEOUT = 5.0`. Un seul délai d'inactivité pour le tunnel (`_IDLE_TIMEOUT`), remis à zéro par le trafic dans un sens ou dans l'autre ; la demi-fermeture est transmise. Une connexion au-delà de 64 en attente d'en-têtes ou de résolution est fermée sans log. Une résolution trop lente donne le 502 « nom introuvable ».
- `docker-compose.yml` : `agent` attend `proxy` en `service_healthy` ; le proxy a `pids_limit: 64` et `cpus: 0.5` ; le réseau `interne` isole aussi la passerelle IPv6.
- `scripts/egress_probe.py` : `_open_proxy` n'a plus de branche réservée aux tests ; la socket TLS est fermée ; la sonde `metadonnees` essaie aussi le port 443 en direct.
- `scripts/server-deploy.sh` : `timeout 60` autour des sondes. `.github/workflows/ci.yml` : `permissions: {contents: read}` et `persist-credentials: false`.

## Découpage en tickets proposé

L'ordre suit F-012 : la porte de contrôle qui ne dépend de rien passe d'abord. Le job CI arrive après le proxy, sinon il serait rouge.

| # | Titre | Kind | Bloqué par | Critères | Security boundary |
|---|-------|------|------------|----------|-------------------|
| 00 | Dépendances de test YAML et vérifications de l'environnement | tooling | — | — | no |
| 01 | Proxy de sortie (`app/egress/proxy.py`) | feature | 00 | 3, 4, 5, 6, 7, 8, 9 (seam 1 bis) | **yes** (reçoit une entrée non fiable : requêtes de l'agent) |
| 02 | Topologie Compose et image | feature | 01 | 16, 17, 21 | **yes** (configuration de production) |
| 03 | Clients : `create_app`, Firebase, SDK, Échec lisible | feature | 00 | 11, 12, 13, 14, 15 | **yes** (configuration et sortie serveur → Google) |
| 04 | Contrôles du déploiement (`egress_probe.py`, `server-deploy.sh`) | feature | 02 | 19, 20 | **yes** (chaîne de déploiement) |
| 05 | Job CI `pare-feu` (`egress_stack_check.py`, `ci.yml`) | tooling | 02, 04 | 1 à 10, 18 | **yes** (CI) |
| 06 | Documentation et levée de la règle « aucun proche » | docs | 05 | 22 (23 se vérifie en production) | no |

Détail du ticket 00 : ajoute `pyyaml` et `types-pyyaml` au groupe `dev`, puis `uv lock`. Il vérifie aussi, et note dans son rapport :
- la version de Docker du runner `ubuntu-24.04` (au moins 28.0 pour `isolated`) ;
- l'empreinte de `python:3.12-slim` ;
- si `--tail` de `docker compose logs` compte par conteneur (Q4).
