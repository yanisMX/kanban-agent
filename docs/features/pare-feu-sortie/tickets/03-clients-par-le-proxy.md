# 03: Clients par le proxy

Status: in-progress
Blocked by: 00
Spec stories: 8, 9, 10, 12
Security boundary: yes

## What to build
`create_app` lit `EGRESS_PROXY_URL` (validée par motif) et refuse de démarrer si `EGRESS_PROXY_REQUIRED=1` et le proxy manque, ou si la valeur est invalide, sans citer la valeur. Le vérificateur Firebase télécharge les clés de Google par ce proxy, passé en argument, `trust_env=False` gardé. Les options du SDK posent `HTTPS_PROXY` et `HTTP_PROXY` sur les deux sources de facturation. Avant chaque exécution, le runner vérifie que le proxy répond ; sinon il lève `EgressUnavailable`, et la carte passe en Échec `error` avec une cause lisible, la boucle continuant.

## Acceptance criteria
- [ ] Avec `EGRESS_PROXY_REQUIRED=1` et sans proxy, ou avec une valeur invalide, `create_app` refuse de démarrer, sans citer la valeur
- [ ] Le vérificateur Firebase envoie son `CONNECT www.googleapis.com:443` au proxy configuré, et pas à un autre proxy posé dans `HTTPS_PROXY` (critère 14)
- [ ] Proxy injoignable : `POST /api/session` répond 503 « Vérification d'identité indisponible. » (critère 12)
- [ ] Proxy injoignable : `GET /api/me` avec un cookie valide répond 200 (critère 11)
- [ ] L'environnement des exécutions contient le proxy, sur l'abonnement comme par clé API ; sans proxy, aucune de ces clés (critère 15)
- [ ] Proxy injoignable : une carte qui démarre passe en Échec `error` avec la cause « sortie réseau indisponible », sans appel au SDK, et la carte suivante est traitée (critère 13)
- [ ] Sans `EGRESS_PROXY_REQUIRED`, les tests et `scripts/e2e_server.py` démarrent comme avant

## Seams under test
Seam 2 : `create_app` avec un faux proxy local ou un port fermé. Seam 3 : `build_options`, `SdkRunner` avec un faux `query`, `Orchestrator.reconcile_once` (F-014).

## Notes
Architecture, « Interfaces » (`server.py`, `firebase.py`, `sdk_runner.py`, `ports.py`, `reconciler`) et menace E13.
