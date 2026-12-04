# 07: Durcissement du pare-feu

Status: in-progress
Kind: tooling
Blocked by: 05
Spec stories: 11, 12, 13, 16, 18, 19
Security boundary: yes

## What to build
Ce ticket corrige les mineures des revues des tickets 01 à 05 avant le premier déploiement réel. Il ne change ni la règle d'adresse ni le contrat de log.

- **Démarrage et déploiement.**
  - `agent` attend un proxy sain : `depends_on: proxy: condition: service_healthy` (04-1 Q1).
  - Les sondes du déploiement sont bornées par `timeout 60` autour de `docker compose exec` (04-security-1 Q2).
- **Proxy (`app/egress/proxy.py`).**
  - Un seul délai d'inactivité de 15 min pour le tunnel, remis à zéro par le trafic dans un sens ou dans l'autre. Une demi-fermeture du client ne coupe plus la réponse en cours (01-4).
  - Un plafond sur les connexions en cours de lecture des en-têtes ou de résolution (64). La résolution est bornée par `asyncio.wait_for` (01-security-2).
- **Compose.**
  - Le proxy a `pids_limit: 64` et `cpus: 0.5`.
  - Le réseau `interne` isole aussi la passerelle IPv6 (`com.docker.network.bridge.gateway_mode_ipv6: isolated`) (02-security-1).
- **Clients.**
  - `build_options` pose aussi `https_proxy` et `http_proxy`, et vide `NO_PROXY` et `no_proxy` (03-security-1).
  - Pendant une relecture, `EgressUnavailable` donne la cause lisible « sortie réseau indisponible » (03-1, 03-2).
- **Sondes et CI.**
  - La socket TLS de `probe_sortie` est fermée.
  - La sonde des métadonnées essaie aussi le port 443 en direct (04-1).
  - `_open_proxy` n'a plus de branche réservée aux tests. Le faux `getaddrinfo` des tests laisse passer l'adresse du faux proxy (05-1, 05-2).
  - `_SECRET` cherche aussi `egress-probe-token` (05-1).
  - `ci.yml` déclare `permissions: {contents: read}` au niveau du fichier, et `persist-credentials: false` sur chaque `actions/checkout` (05-security-1 Q2).

## Acceptance criteria
- [ ] Le Compose fait attendre à `agent` un `proxy` sain, et `server-deploy.sh` borne les sondes à 60 s
- [ ] Un tunnel avec du trafic dans un seul sens reste ouvert au-delà du délai d'inactivité ; un tunnel sans trafic dans aucun sens est fermé
- [ ] Une demi-fermeture du client laisse arriver la fin de la réponse du serveur
- [ ] Au-delà de 64 connexions sans en-têtes complets, une nouvelle connexion est fermée sans ligne de log ; une résolution trop lente donne `502`
- [ ] Les tests prouvent l'ordre « IPv4 d'abord », le `502` « nom introuvable » et le délai d'inactivité ; le test du 400 mesure son temps juste avant l'envoi
- [ ] Le proxy a `pids_limit` et `cpus` ; le réseau `interne` isole la passerelle IPv6
- [ ] `build_options` pose les quatre variables de proxy et vide `NO_PROXY` et `no_proxy`, sur les deux sources de facturation
- [ ] Une sortie réseau indisponible pendant une relecture laisse un commentaire « sortie réseau indisponible »
- [ ] Un test compose `create_app` avec les lignes du `.env` écrit par le job `pare-feu`, lues dans `ci.yml`
- [ ] `ci.yml` déclare `permissions: {contents: read}` ; chaque `actions/checkout` a `persist-credentials: false`
- [ ] Le test de câblage du ticket 03 n'attend plus par pas fixes de 0,1 s sans borne claire

## Seams under test
- Seam 1 : le proxy par de vraies sockets.
- Seam 2 : `create_app`.
- Seam 4 : le Compose, `ci.yml` et `server-deploy.sh` lus par `yaml.safe_load` ou lancés avec de faux binaires.

## Notes
- Mineures reportées des revues `01-4`, `01-security-2`, `02-security-1`, `03-1`, `03-2`, `03-security-1`, `04-1`, `04-security-1`, `05-1`, `05-2` et `05-security-1`.
- Reste hors de ce ticket, à noter dans les durcissements reportés :
  - la sonde des métadonnées lancée dans un conteneur jetable ;
  - les actions épinglées par empreinte.
