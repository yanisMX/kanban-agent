Status: clean

Périmètre : le diff du ticket 07, de `a58bac4` à `HEAD` (`fd47e4f`). Fichiers lus : `app/egress/proxy.py`, `app/orchestrator/sdk_runner.py`, `app/orchestrator/reconciler.py`, `docker-compose.yml`, `.github/workflows/ci.yml`, `scripts/server-deploy.sh`, `scripts/egress_probe.py`, `scripts/egress_stack_check.py` et les tests associés.

Modèle de menaces suivi : `/Users/yanismohamed/dev/kanban-agent/docs/features/pare-feu-sortie/architecture.md` (menaces E1 à E15).
- Entrées tracées : les requêtes `CONNECT` de l'agent vers le proxy (lecture des en-têtes, autorité, résolution, tunnel) et l'environnement passé au CLI par `build_options`.
- Configuration de production : Compose et `server-deploy.sh`.
- Chaîne CI : `ci.yml`.

Le diff ne change pas la règle d'adresse, la validation de l'autorité ni le format du log. E1 à E9 restent donc tenues. E11 (saturation) est renforcée par trois contrôles : le plafond `pending`, la résolution bornée et le délai d'inactivité unique.

Tests lancés au premier plan : `tests/test_egress_proxy.py`, `tests/test_egress_runner.py`, `tests/test_egress_app.py`, `tests/test_egress_probe.py`, `tests/test_egress_ci.py`, `tests/test_deploy.py`, `tests/test_egress_stack_check.py` et `tests/test_egress_probe_stack.py`. Résultat : 300 réussis.

Mutations rejouées dans une copie hors du dépôt, supprimée ensuite. Chaque mutation a fait passer au moins un test au rouge :
- `NO_PROXY` et `no_proxy` ne sont plus vidés ;
- `https_proxy` et `http_proxy` en minuscules sont retirés ;
- `asyncio.wait_for` est retiré autour de la résolution ;
- le plafond `pending` est neutralisé ;
- le décrément de `pending` après la résolution est retiré ;
- `activity.set()` est retiré (un seul sens remet le délai à zéro) ;
- `write_eof` est retiré (demi-fermeture) ;
- la fermeture au délai d'inactivité est remplacée par `continue` ;
- `gateway_mode_ipv6: isolated` est retiré ;
- `pids_limit` est retiré ;
- `service_healthy` est remplacé par `service_started` ;
- `persist-credentials: false` est retiré du job `pare-feu` ;
- `permissions: contents: read` est retiré ;
- `timeout 60` est retiré de `server-deploy.sh` ;
- la sonde directe des métadonnées sur le port 443 est retirée ;
- `egress-probe-token` est retiré de `_SECRET` ;
- `_EGRESS_CAUSE` est retiré de `_REVIEW_REASONS`.

Aucune protection du ticket n'est donc sans test (F-016, F-019). Le dépôt n'a pas changé (`git status` vide).

## Sécurité
- [minor] [cost] /Users/yanismohamed/dev/kanban-agent/app/egress/proxy.py:169-175 : les connexions refusées au-delà de 64 en attente ne sont toujours pas comptées. Chacune garde une tâche et lit au plus 64 Kio pendant 0,5 s. L'agent peut en ouvrir un grand nombre en même temps. Cela vise le seul proxy, qui est limité à 128 Mo et à `pids_limit: 64`, et qui reste fermé en cas de panne. C'est la mineure de 07-1 et de 07-2, toujours ouverte. Correctif possible : fermer tout de suite, sans lecture, ou plafonner aussi ces connexions.
- [minor] [cost] /Users/yanismohamed/dev/kanban-agent/app/egress/proxy.py:206 : `asyncio.wait_for` libère la place dans `pending` au bout de 5 s. Mais le `getaddrinfo` de l'exécuteur par défaut continue dans son thread, jusqu'au délai du résolveur système. Une rafale de noms lents, par des `WebFetch` vers un DNS piégé, peut occuper tous les threads de l'exécuteur. Les résolutions légitimes, dont les clés Google de Firebase, échouent alors en `502` le temps de la rafale. L'effet est temporaire et touche la disponibilité seulement, sans fuite ni contournement. Correctif possible : un exécuteur dédié, de taille fixe, avec un compteur de résolutions en cours.

## Open questions
None.
