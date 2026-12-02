# Spec: pare-feu de sortie du conteneur

Status: approved

## Problem Statement

L'agent Rapport lit le web (`WebFetch`, `WebSearch`) pour écrire ses livrables. Le garde des outils refuse les adresses littérales non publiques et les noms sans point (durcissement 4). Il reste un trou connu : un nom public qui résout vers une adresse privée passe le garde (SSRF par DNS, par exemple `169.254.169.254.nip.io` ou un DNS rebinding). L'agent peut alors joindre :

- le service de métadonnées de Hetzner, avec les données du serveur ;
- les autres conteneurs du réseau Docker (Caddy) ;
- les services de l'hôte.

Une injection de consigne dans une page lue suffit à déclencher ce chemin. Avec les comptes, un proche peut créer la carte qui le déclenche. La règle du projet est donc : **aucun proche n'est invité avant le pare-feu de sortie**.

Le conteneur sort aujourd'hui librement, vers toute adresse et tout port.

## Solution

Le conteneur `agent` n'a plus d'accès direct au réseau extérieur. Il vit dans un réseau Docker interne. Sa seule sortie est un proxy, un nouveau service du même `docker-compose.yml`. Ce proxy :

- résout lui-même le nom de destination, puis se connecte à l'adresse qu'il a vérifiée (pas de rebinding entre le contrôle et la connexion) ;
- refuse toute adresse non globale (privée, boucle locale, lien local, partagée, réservée, multicast), en IPv4 et en IPv6 ;
- refuse tout port autre que 443 ;
- écrit une ligne de log par refus (date, destination `hôte:port`, raison), sans contenu ;
- laisse passer le reste du web public en 443.

Si le proxy est arrêté, rien ne sort (fermé en cas de panne). Le tout est livré par le pipeline (aucune action root sur le serveur). Il est prouvé à trois niveaux : la CI avec le vrai `docker compose`, un contrôle au déploiement, et un test réel par l'administrateur.

Décisions de l'élève (2026-12-02) : Q1 liste noire des adresses non globales, web public ouvert ; Q2 port 443 seul ; Q3 fermé en cas de panne ; Q4 une ligne par refus, sans contenu, lue par `logs.yml` ; Q5 preuve à trois niveaux.

## User Stories

1. En tant qu'administrateur, je veux que l'agent ne puisse joindre aucune adresse non globale, afin qu'une injection de consigne ne lise ni les métadonnées du serveur ni les services internes.
2. En tant qu'administrateur, je veux que la protection tienne même quand un nom public résout vers une adresse privée, afin de fermer le SSRF par DNS que le garde des outils laisse passer.
3. En tant qu'administrateur, je veux que le contrôle porte sur l'adresse à laquelle le proxy se connecte vraiment, afin qu'un DNS rebinding entre le contrôle et la connexion ne passe pas.
4. En tant qu'administrateur, je veux que l'agent ne puisse sortir que sur le port 443, afin de fermer les canaux vers des services exotiques.
5. En tant qu'administrateur, je veux que le conteneur `agent` n'ait aucune route directe vers l'extérieur, afin qu'un client qui ignore la variable du proxy ne sorte pas quand même.
6. En tant qu'administrateur, je veux que le conteneur `agent` ne résolve aucun nom externe par lui-même, afin de fermer l'exfiltration par requêtes DNS.
7. En tant qu'auteur d'une carte Rapport, je veux que l'agent lise toujours les pages web publiques en HTTPS, afin que mes rapports gardent leurs sources.
8. En tant qu'auteur d'une carte, je veux que l'agent joigne toujours l'API Anthropic, sur l'abonnement comme par clé API, afin que mes cartes s'exécutent.
9. En tant qu'utilisateur, je veux me connecter avec Google ou un lien e-mail comme avant, afin que le pare-feu ne m'empêche pas d'entrer.
10. En tant qu'utilisateur déjà connecté, je veux garder l'accès au tableau même si le proxy tombe, afin qu'une panne de sortie ne me déconnecte pas.
11. En tant qu'administrateur, je veux que plus rien ne sorte quand le proxy est arrêté, afin qu'une panne ne rouvre pas l'accès direct.
12. En tant qu'auteur d'une carte, je veux qu'une carte lancée pendant une panne du proxy passe en Échec avec une raison lisible, afin de savoir quoi faire.
13. En tant qu'administrateur, je veux que le proxy redémarre seul après un arrêt, afin de limiter la durée d'une panne.
14. En tant qu'administrateur, je veux une ligne de log par refus (date, destination, raison), afin de repérer une tentative d'injection ou un réglage trop strict.
15. En tant qu'administrateur, je veux que les logs du proxy ne contiennent ni contenu ni en-tête de requête, afin qu'aucun secret ni aucune donnée de carte n'y apparaisse.
16. En tant qu'administrateur, je veux lire ces refus par le workflow `logs.yml` existant, afin de ne pas ouvrir d'accès nouveau au serveur.
17. En tant qu'administrateur, je veux que les sorties acceptées ne remplissent pas les logs, afin que les refus restent lisibles.
18. En tant que mainteneur, je veux que la CI lance le vrai `docker compose` et prouve chaque règle depuis le conteneur `agent`, afin qu'une régression du pare-feu bloque la fusion.
19. En tant que mainteneur, je veux que le déploiement échoue si le proxy ne répond pas, afin de ne jamais livrer une production qui ne sort plus.
20. En tant que mainteneur, je veux que le déploiement échoue si le conteneur `agent` joint le service de métadonnées, afin de prouver sur le vrai serveur que la règle est active.
21. En tant que mainteneur, je veux que l'image du proxy soit épinglée par empreinte, afin qu'une mise à jour amont ne change pas les règles sans relecture.
22. En tant que mainteneur, je veux que le proxy tourne sans root et sans port publié sur l'hôte, afin qu'il ne devienne pas lui-même une porte d'entrée.
23. En tant que mainteneur, je veux que Caddy joigne toujours l'agent, afin que le site reste servi.
24. En tant que mainteneur, je veux que le conteneur `agent` garde ses volumes `agent-hetzner_*` (projet Compose `agent-hetzner`), afin que la base du tableau survive au changement de réseau.
25. En tant que mainteneur, je veux que la documentation (architecture, README, risques acceptés) décrive le pare-feu et retire la règle « aucun proche avant le pare-feu », afin que l'état du projet soit exact.
26. En tant que mainteneur, je veux qu'un serveur neuf installé par `deploy/cloud-init.yml` ait le pare-feu sans étape manuelle, afin que changer de serveur ne le perde pas.

## Acceptance Criteria

1. Depuis le conteneur `agent`, une connexion directe (sans proxy) vers une adresse publique en 443 échoue. (US 5)
2. Depuis le conteneur `agent`, la résolution d'un nom externe sans proxy échoue. (US 6)
3. Par le proxy, une connexion vers `169.254.169.254`, `10.0.0.1`, `127.0.0.1`, `172.17.0.1`, `100.64.0.1`, `[::1]` et `[fd00::1]` en 443 est refusée. (US 1)
4. Par le proxy, une connexion vers un nom public qui résout vers une adresse privée (`127.0.0.1.nip.io`, `169.254.169.254.nip.io`) est refusée. (US 2, 3)
5. Par le proxy, une connexion vers une adresse publique sur un port autre que 443 (80, 22, 8443) est refusée. (US 4)
6. Par le proxy, une connexion vers un site public en 443 réussit. (US 7)
7. Chaque refus des critères 3 à 5 produit exactement une ligne dans les logs du proxy, avec la date, la destination `hôte:port` et la raison (`adresse non globale` ou `port interdit`). (US 14)
8. Une sortie acceptée ne produit pas de ligne dans les logs du proxy. (US 17)
9. Les logs du proxy ne contiennent ni en-tête `Authorization`, ni jeton, ni corps de requête, même pour une requête qui en porte. (US 15)
10. Le proxy arrêté, une connexion par le proxy depuis le conteneur `agent` échoue, et une connexion directe aussi. (US 11)
11. Le proxy arrêté, `GET /api/me` avec un cookie de session valide répond 200. (US 10)
12. Le proxy arrêté, `POST /api/session` répond 503 avec le message actuel du service d'identité indisponible (« Vérification d'identité indisponible. »). (US 9, 11)
13. Le proxy arrêté, une carte qui démarre passe en Échec avec la raison `error` et un message lisible, et la boucle des cartes continue. (US 12)
14. Le vérificateur Firebase télécharge les clés de Google par le proxy, et seulement par lui. (US 9)
15. Les exécutions de l'agent reçoivent l'adresse du proxy dans leur environnement, sur les deux sources de facturation. (US 8)
16. Le service proxy a `restart: unless-stopped`, ne publie aucun port, tourne sous un utilisateur non root, et son image est épinglée par empreinte. (US 13, 21, 22)
17. Le service `agent` n'est rattaché qu'au réseau interne. Caddy est rattaché au réseau interne et au réseau de sortie. Le projet Compose reste `agent-hetzner` et les volumes gardent leurs noms. (US 5, 23, 24)
18. Un job de la CI lance le vrai `docker compose` et vérifie les critères 1 à 10. Un échec de l'un d'eux rend la CI rouge. (US 18)
19. Le déploiement échoue avec un message clair si le proxy ne répond pas, ou si le conteneur `agent` joint `169.254.169.254`. Il réussit sinon, `/health` compris. (US 19, 20)
20. Le workflow `logs.yml` montre les lignes du proxy. (US 16)
21. `deploy/cloud-init.yml` ne demande aucune étape de plus pour le pare-feu : tout vient du clone et de `docker compose`. (US 26)
22. `docs/architecture.md`, le README et les risques acceptés décrivent le pare-feu. La règle « aucun proche avant le pare-feu » est levée dans le README et dans `CLAUDE.md`. (US 25)
23. En production, une fois, par l'administrateur : une connexion Google réussit, puis une carte Rapport qui lit des pages web produit son livrable. (US 7, 8, 9)

## Implementation Decisions

- **Topologie Compose.** Deux réseaux : un réseau interne (`internal: true`, sans route vers l'extérieur) et le réseau de sortie par défaut. `agent` est sur l'interne seul. `proxy` et `caddy` sont sur les deux. Le nom de projet `agent-hetzner` et les volumes ne bougent pas.
- **Proxy.** Un proxy HTTP `CONNECT` maison, en Python, bibliothèque standard seule (choix de l'élève, 2026-12-02 : squid résout le nom une seconde fois après son contrôle, d'où une fenêtre de DNS rebinding, et ne refuse pas quand la résolution échoue). Il résout la destination une seule fois, vérifie toutes les adresses obtenues, puis se connecte à l'une d'elles : fermé par construction. Il refuse toutes les plages non globales du registre IANA des adresses à usage spécial, en IPv4 et en IPv6, adresses IPv4 mappées ou traduites en IPv6 comprises. `CONNECT` est permis vers 443 seulement. Aucun cache, aucune inspection TLS. Ses règles sont testées dans `make check`, chacune avec sa mutation.
- **Clients.**
  - L'agent (CLI Claude Code lancé par le SDK) hérite de `HTTPS_PROXY` (et `HTTP_PROXY`) depuis l'environnement du service.
  - Le vérificateur Firebase garde `trust_env=False`. Il reçoit l'adresse du proxy de façon explicite, par une variable de configuration lue à la composition de l'application. Un proxy absent de la configuration en production est une erreur de démarrage.
  - Les sous-processus de conversion (pandoc, Typst, matplotlib) gardent leur environnement minimal, sans proxy : ils n'ont aucun besoin réseau.
- **Pas de liste blanche par domaine** (Q1) : le web public reste ouvert en 443.
- **Fermé en cas de panne** (Q3) : aucun repli vers un accès direct, par construction (réseau interne).
- **Logs** (Q4) : format d'une ligne par refus, sur la sortie standard du conteneur proxy. Les accès acceptés ne sont pas journalisés.
- **Déploiement.** `server-deploy.sh` ajoute deux contrôles après `/health` : le proxy répond, et une connexion du conteneur `agent` vers `169.254.169.254` échoue. Un contrôle raté fait échouer le déploiement, comme `/health`. Le point d'entrée `kanban-deploy` (copie de `deploy-hook.sh`) ne change pas, sauf si l'architecte le juge nécessaire. Dans ce cas, il garde l'identité avec `cloud-init.yml`, vérifiée par les tests.
- **CI.** Un nouveau job, ou une nouvelle étape, construit les images et lance la pile, puis exécute un script de contrôle depuis le conteneur `agent`. Les critères 3 et 4 n'exigent pas que la destination privée existe : seul le refus du proxy compte, lu dans sa réponse et dans ses logs.
- **Le garde des outils reste en place** (défense en profondeur) : le pare-feu ne le remplace pas.

## Testing Decisions

- Un bon test observe le comportement du réseau depuis le conteneur `agent`, jamais le contenu d'un fichier de configuration.
- **Seam 1, la pile réelle :** script de contrôle lancé par la CI contre `docker compose`, pour les critères 1 à 10.
- **Seam 2, `create_app` :**
  - le vérificateur Firebase reçoit le proxy configuré (critère 14) ;
  - le démarrage échoue en production sans proxy ;
  - `POST /api/session` donne 503 quand la sortie échoue (critère 12).
- **Seam 3, les options du SDK :** l'environnement des exécutions contient le proxy, sur les deux sources (critère 15).
- **Seam 4, le contrat Compose et le déploiement :** tests Python qui lisent `docker-compose.yml` et `server-deploy.sh`. Ils vérifient les réseaux, l'épinglage, l'absence de port publié et la présence des contrôles du déploiement (critères 16, 17, 19). Ils s'ajoutent aux tests existants de `tests/test_deploy.py`.
- **Prior art :**
  - `tests/test_deploy.py` (contrats du déploiement) ;
  - `tests/test_agent_env.py` (contrat du Dockerfile) ;
  - `tests/test_firebase_verifier.py` ;
  - `tests/test_orchestrator_billing.py` (environnement des exécutions).
- Chaque règle du proxy a son cas dans le script de la CI, et la mutation qui la retire le rend rouge (F-016, F-019).
- Le critère 23 se vérifie en production par l'administrateur.

## Out of Scope

- Une liste blanche de domaines.
- L'inspection du contenu HTTPS (TLS interception).
- Une alerte automatique sur les refus.
- Le filtrage de la sortie de Caddy (Let's Encrypt), qui ne traite aucune donnée d'utilisateur.
- Les autres mineurs reportés (`docs/features/comptes/durcissement-reporte.md`, `docs/features/interface/durcissement-reporte.md`).

## Further Notes

- Le serveur actuel n'a besoin d'aucune action manuelle : le déploiement crée les réseaux et le service. Avant la fusion, une sauvegarde de la base reste obligatoire, comme pour chaque fusion.
- Risque à surveiller : une coupure du proxy bloque aussi les nouvelles connexions. C'est un choix assumé (Q3).
- Après la livraison, inviter un proche redevient possible.
