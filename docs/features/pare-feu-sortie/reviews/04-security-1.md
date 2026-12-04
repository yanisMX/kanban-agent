Status: clean

## Sécurité
- [minor] [hardening] `scripts/server-deploy.sh:34` : les sondes tournent dans le conteneur `agent`, sous le même utilisateur `app` que les agents. Leur verdict est donc autodéclaré par un conteneur qui exécute du contenu non fiable. Un agent compromis qui fausserait la sonde n'ouvrirait aucune sortie, car le réseau `interne` ne dépend pas du conteneur. Il masquerait seulement une erreur de configuration. Piste, pour plus tard : lancer la sonde `metadonnees` dans un conteneur jetable rattaché au réseau `interne` (`docker compose run --rm --no-deps`).
- [minor] [cost] `scripts/server-deploy.sh:34` : `docker compose exec` n'a pas de délai global. Les sockets sont bornées (5 s et 3 s) mais `getaddrinfo` ne l'est pas. Seul le `timeout-minutes: 15` du workflow de déploiement borne l'attente. Rien n'est exploitable de l'extérieur. Piste : `timeout 60 docker compose exec ...`.
- [minor] [injection] `scripts/server-deploy.sh:35` : j'ai vérifié le constat de la revue 04-1. `json.dumps` échappe chaque `"` d'un `detail`, donc le motif `grep` ne peut pas désigner une sonde forgée. De plus, seuls des noms en `[A-Za-z_]+` arrivent dans le message. Rien à corriger.

## Open questions
1. Faut-il sortir la sonde `metadonnees` du conteneur `agent` (conteneur jetable sur `interne`) pour que son verdict ne dépende pas d'un conteneur qui exécute du contenu non fiable ? Recommandation : non pour ce ticket. Le noter dans les durcissements reportés de la fonctionnalité.
2. Faut-il borner les sondes du déploiement par un `timeout` ? Recommandation : oui, en même temps que l'attente du proxy sain (question 1 de la revue 04-1), au ticket 05 ou dans un ticket tooling.
