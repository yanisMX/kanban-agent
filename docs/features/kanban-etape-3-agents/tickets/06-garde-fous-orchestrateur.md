# 06: Les garde-fous de l'orchestrateur : durée, plafond, limite d'usage, annulation

Status: in-progress
Blocked by: 05
Spec stories: 40, 41, 42, 43, 44, 45, 50
Security boundary: yes

## What to build
L'orchestrateur du ticket 05 reçoit ses protections (section `reconciler.py` de l'architecture, étapes 2, 3 et 6 d'un passage et traitement des exceptions de `_execute`) :
- chaque exécution est coupée à la durée maximale de son profil et close `timeout` au coût de son budget, marqué estimé ;
- avant chaque lancement, la dépense du jour (UTC) plus le budget de l'agent ne doit pas dépasser `DAILY_BUDGET_USD`, lu par `load_limits` ; sinon la carte attend, sans badge, avec un seul commentaire par carte et par jour ;
- une limite d'usage refusée clôt l'exécution `rate_limited` et met la boucle en pause, en mémoire, jusqu'à l'heure de reprise, ou 15 minutes sans heure, avec un seul commentaire ;
- une annulation demandée par le tableau arrête la tâche de l'agent et clôt l'exécution `cancelled` ; une exécution annulée sans tâche est close directement ; si l'agent finit pendant l'annulation, la carte ne passe pas « En revue » et un commentaire « Exécution annulée » est ajouté.

## Acceptance criteria
- [ ] Un agent bloqué est coupé à sa durée maximale : exécution `timeout` au coût de son budget, estimé, carte en Échec `timeout`
- [ ] Au-delà du plafond quotidien, rien ne démarre, la carte reçoit un seul commentaire et repart après minuit UTC ; à égalité, elle démarre ; une exécution ouverte aujourd'hui compte pour son budget
- [ ] `load_limits` refuse une valeur non finie ou négative en nommant la variable ; une valeur vide prend le défaut
- [ ] Une limite d'usage met en pause jusqu'à l'heure de reprise (15 min sans heure), avec un seul commentaire ; pendant la pause, aucun passage n'ouvre d'exécution ; un nouvel orchestrateur retente une fois
- [ ] Une annulation arrête l'agent et clôt l'exécution `cancelled`, sans badge ; un agent qui finit après l'annulation ne fait pas passer la carte « En revue »
- [ ] Le coût enregistré est réel quand l'agent le donne, sinon le budget marqué estimé

## Seams under test
Seam 3 de l'architecture : `reconcile_once()` et `wait_idle()` avec un faux runner bloquant, une durée maximale courte passée par `profiles=`, et l'horloge réglable pour minuit UTC et l'heure de reprise.

## Notes
Critères 20, 21, 22, 23, 25, 26 de la spec. Deuxième moitié de l'ancien ticket 05. Menaces M11, M12.
