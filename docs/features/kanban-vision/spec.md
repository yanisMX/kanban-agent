# Spec : Kanban agentique — vision produit

Status: approved

> Document de vision : il fixe le cap et les décisions structurantes du produit complet. Chaque étape de construction aura sa propre spec détaillée, écrite au moment de l'attaquer. L'étape 1 est décrite dans `kanban-etape-1-mcp`.
>
> **Mise à jour (étape 4, 2026-11-26)** : seul l'utilisateur passe une carte « Terminé » ; le relecteur, devenu le **juge**, peaufine la présentation sans jamais valider. Voir `kanban-etape-4-relecteur/spec.md`. Les passages modifiés portent la mention « (étape 4) ».

## Problem Statement

Je délègue déjà des tâches à un agent Claude via l'API `agent-hetzner` (une requête, un agent, un dossier de résultats). Mais :

- chaque demande est isolée : pas de vue d'ensemble de ce qui est à faire, en cours, à relire ou terminé ;
- rien ne vérifie la qualité du résultat avant que je le récupère ;
- une demande floue lance quand même un agent coûteux, qui part dans la mauvaise direction et consomme du budget (incident : ~9 $ sur 10 $ de crédit consommés) ;
- un seul profil d'agent généraliste fait tout, sans consignes ni outils adaptés au type de tâche (code, rapport, mail, diaporama).

## Solution

Un tableau Kanban dont les cartes sont réalisées par des agents spécialisés :

- je crée une carte en choisissant un **rôle** (Rapport, Dev, Mail, Diaporama) puis un **type de tâche** dans des listes fermées ;
- quand je passe une carte « En cours », un **agent de tri** (petit modèle) vérifie qu'elle est assez précise ; sinon elle part en « Besoin de précisions » avec ses questions, auxquelles je réponds en commentaire ;
- si elle est exploitable, l'**agent du rôle** la réalise en suivant le workflow par défaut de son type de tâche, puis la carte passe « En revue » ;
- (étape 4) avant « En revue », un **juge** (agent de relecture, sans outil) critique la présentation du livrable ; l'agent du rôle fait au plus 2 **retouches** ; puis **moi seul** passe la carte « Terminé » ou la rejette avec une justification (retour « En cours », au plus 2 corrections) ;
- ce sont les **orchestrateurs côté serveur**, pas les agents eux-mêmes, qui appliquent ces transitions, ce qui garde le tableau cohérent même si un agent plante ;
- je suis tout dans une interface web : colonnes, fil de commentaires, livrables téléchargeables, coûts par carte.

Le tableau est exposé via le protocole **MCP**, ce qui permet aussi de le piloter depuis Claude Code sur mon Mac.

## User Stories

1. En tant qu'utilisateur, je veux créer une carte en choisissant un rôle puis un type de tâche dans des listes déroulantes, afin d'être guidé et de n'envoyer que des demandes que le système sait traiter.
2. En tant qu'utilisateur, je veux que le formulaire n'affiche que les champs utiles au rôle et au type choisis, afin de savoir exactement quoi renseigner.
3. En tant qu'utilisateur, je veux que le serveur rejette toute valeur hors des listes autorisées, même si elle ne vient pas de l'interface, afin que la validation ne dépende pas du front.
4. En tant qu'utilisateur, je veux voir mes cartes réparties en colonnes À faire, En cours, Besoin de précisions, En revue, Terminé, afin d'avoir une vue d'ensemble.
5. En tant qu'utilisateur, je veux que passer une carte « En cours » déclenche automatiquement le traitement, afin de déléguer d'un simple geste.
6. En tant qu'utilisateur, je veux qu'un agent de tri peu coûteux vérifie la précision d'une carte avant de lancer l'agent du rôle, afin de ne pas payer un gros agent pour une demande floue.
7. En tant qu'utilisateur, je veux qu'une carte trop floue passe en « Besoin de précisions » avec les questions du tri en commentaire, afin de savoir quoi compléter.
8. En tant qu'utilisateur, je veux répondre aux questions d'une carte en « Besoin de précisions » par un commentaire et/ou en modifiant ses paramètres, puis la renvoyer « À faire » ou directement « En cours », afin de relancer le cycle quand je le décide.
9. En tant qu'utilisateur, je veux que chaque type de tâche ait un workflow par défaut (étapes, structure du livrable), afin que l'agent ne perde pas de tours ni de tokens à décider comment procéder.
10. En tant qu'utilisateur, je veux pouvoir remplacer ce workflow sur une carte précise, afin de garder la main sur les cas particuliers.
11. En tant qu'utilisateur, je veux que chaque rôle ait ses propres consignes, outils autorisés, modèle et réglage de réflexion approfondie, afin que chaque agent soit adapté à son travail.
12. En tant qu'utilisateur, je veux qu'un agent relecteur en lecture seule vérifie le livrable selon les critères du rôle, afin de ne récupérer que des résultats contrôlés.
13. En tant qu'utilisateur, je veux qu'un rejet renvoie la carte « En cours » avec la justification du relecteur, afin que l'agent corrige en connaissant le problème.
14. En tant qu'utilisateur, je veux qu'au-delà de 2 corrections la carte soit marquée en Échec, afin que deux agents ne tournent pas en boucle sur mon budget.
15. En tant qu'utilisateur, je veux un badge Échec (avec sa raison) sur toute carte dont l'agent a planté, dépassé son budget, atteint sa limite de tours, trop été rejeté ou été interrompu par un redémarrage, afin que l'interface ne mente jamais sur l'état réel et que je sache quel remède appliquer.
16. En tant qu'utilisateur, je veux fixer un budget maximum par carte, plafonné par la limite du serveur, afin de maîtriser le coût de chaque tâche.
17. En tant qu'utilisateur, je veux voir le coût et la durée de chaque exécution d'agent (tri, réalisation, relecture), afin de savoir où part mon budget.
18. En tant qu'utilisateur, je veux télécharger les livrables d'une carte depuis l'interface, afin de les utiliser directement.
19. En tant qu'utilisateur, je veux qu'un rapport puisse être produit en Markdown, PDF ou Word, afin de l'obtenir dans le format dont j'ai besoin.
20. En tant qu'utilisateur, je veux que l'agent Mail ne puisse que créer des brouillons et jamais envoyer, afin qu'aucun mail ne parte sans moi.
21. En tant qu'utilisateur, je veux que l'agent Dev travaille sur une branche dédiée d'un dépôt Git, afin de relire ses changements avant de les intégrer.
22. En tant qu'utilisateur, je veux piloter le tableau depuis Claude Code sur mon Mac via MCP, afin de créer et suivre des cartes sans ouvrir l'interface.
23. En tant qu'utilisateur, je veux que la suppression d'une carte ne soit possible que depuis l'interface web, afin qu'aucun agent ne puisse détruire de données.
24. En tant qu'utilisateur, je veux que les règles du tableau (transitions autorisées, permissions) soient appliquées par le serveur quelle que soit la porte d'entrée (MCP, HTTP), afin qu'aucun client ne puisse les contourner.
25. En tant qu'utilisateur, je veux que l'identité d'un acteur (moi, tri, agent du rôle, relecteur) soit déterminée par sa connexion et non par ce qu'il déclare, afin qu'un agent manipulé ne puisse pas se faire passer pour un autre.
26. (étape 4) En tant qu'utilisateur, je veux être le seul à pouvoir passer une carte « Terminé » ; le relecteur peaufine la présentation, il ne valide pas, afin qu'aucun agent ne valide un travail, le sien ou celui d'un autre.
27. En tant qu'utilisateur, je veux que l'ensemble soit déployé sur mon serveur Hetzner derrière HTTPS et protégé par token, afin de l'utiliser depuis n'importe où en sécurité.
28. En tant que recruteur, je veux lire un README qui explique l'architecture, les choix techniques et les limites connues, afin d'évaluer le projet rapidement.
29. En tant que recruteur, je veux voir une CI verte qui exécute les tests, afin d'avoir la preuve que le projet est testé.
30. En tant qu'utilisateur, je veux que chaque agent (tri, rôle, relecteur) reçoive les paramètres de la carte et l'intégralité de son fil de commentaires, afin que mes précisions et les retours précédents du relecteur soient toujours pris en compte.
31. En tant qu'utilisateur, je veux qu'une carte en Échec ne déclenche plus aucune exécution automatique, afin qu'un problème ne consomme pas de budget en boucle.
32. En tant qu'utilisateur, je veux être le seul à pouvoir acquitter un Échec, en replaçant la carte « À faire » ou « En cours », ce qui efface le badge et remet le compteur de rejets à zéro, afin de relancer une tentative en connaissance de cause (budget relevé, commentaire ajouté).
33. En tant qu'utilisateur, je veux qu'une carte en cours d'exécution soit verrouillée contre toute transition ou modification, quelle que soit la porte d'entrée, afin qu'un agent ne travaille jamais sur une demande qui change sous ses pieds.
34. En tant qu'utilisateur, je veux qu'une exécution interrompue par un redémarrage du serveur soit marquée en échec au démarrage suivant, afin qu'aucune carte ne reste bloquée « en cours » pour toujours.
35. En tant qu'utilisateur, je veux que les transitions consécutives au travail d'un agent soient appliquées par le serveur à partir d'un résultat structuré, et non par l'agent lui-même, afin que le tableau reste cohérent même si l'agent plante ou atteint sa limite de tours.
36. En tant qu'utilisateur, je veux qu'une correction après rejet soit faite par un agent neuf qui repart des livrables existants, des consignes et du fil de commentaires, afin de ne pas repayer le bruit d'exploration du premier passage.
37. En tant qu'utilisateur, je veux que le coût et la durée réels de chaque exécution soient enregistrés quel que soit son résultat, y compris en échec, afin que mon suivi de budget ne sous-estime jamais la dépense.
38. En tant qu'utilisateur, je veux qu'une exécution qui échoue laisse un commentaire automatique dans le fil (cause, tours consommés, fichiers déjà produits), afin que je comprenne ce qui s'est passé et que la tentative suivante reprenne le travail partiel au lieu de recommencer.

## Acceptance Criteria

Critères de la vision complète ; chaque étape les décline dans sa propre spec.

1. Une carte créée avec un rôle ou un type de tâche hors liste est rejetée par le serveur, quel que soit le client (stories 1, 3).
2. Une carte passée « En cours » est d'abord examinée par l'agent de tri ; une carte jugée floue arrive en « Besoin de précisions » avec au moins un commentaire de questions (stories 5, 6, 7).
3. Une carte jugée exploitable est réalisée par l'agent de son rôle puis arrive « En revue » (stories 5, 9, 11).
4. (étape 4) Seul l'utilisateur fait passer la carte « Terminé » ; le relecteur peaufine : il renvoie la carte en retouche avec ses critiques (2 retouches au plus), puis elle arrive « En revue » (stories 12, 13, 26).
5. Un troisième rejet marque la carte en Échec avec une raison visible (stories 14, 15).
6. Chaque exécution d'agent est visible avec son type, son statut, son coût et sa durée (story 17).
7. Les livrables d'une carte Rapport sont téléchargeables dans le format demandé (md, pdf ou docx) (stories 18, 19).
8. Aucun outil d'envoi de mail n'existe dans la configuration de l'agent Mail (story 20).
9. Une transition interdite (ex. À faire → Terminé) est refusée, via MCP comme via HTTP (stories 24, 26).
10. Un acteur ne peut pas agir sous une autre identité, même si un texte de carte le lui demande (story 25).
11. La suppression de carte n'existe pas parmi les outils MCP (story 23).
12. L'application est accessible en HTTPS sur le serveur Hetzner, et toute requête sans token valide est refusée (story 27).
13. Le README documente l'architecture, les choix et les limites ; la CI exécute les tests à chaque push (stories 28, 29).
14. Depuis « Besoin de précisions », l'utilisateur peut commenter, modifier les paramètres, puis renvoyer la carte « À faire » ou « En cours » ; un renvoi « En cours » relance le tri (story 8).
15. Le contexte transmis à chaque agent contient les paramètres de la carte et tous ses commentaires, y compris ceux de l'utilisateur et du relecteur (story 30).
16. Une carte en Échec ne déclenche aucune exécution ; seul l'utilisateur peut la replacer « À faire » ou « En cours », ce qui efface le badge et remet le compteur de rejets à 0 (stories 31, 32).
17. Tant qu'une carte a une exécution `running`, toute transition ou modification est refusée, via MCP comme via HTTP (story 33).
18. Après un redémarrage, toute exécution restée `running` passe `failed` et sa carte porte le badge « Échec (interrompu) » (stories 15, 34).
19. Un agent qui plante, dépasse son budget ou atteint `MAX_TURNS` laisse une exécution terminée (`failed`, `budget_exceeded` ou `max_turns`) et une carte en Échec avec la raison correspondante, jamais une carte bloquée « En cours » ; ses livrables partiels restent dans le dossier et le compteur de rejets ne change pas (stories 15, 35).
20. Les agents n'ont aucun outil leur permettant de déplacer une carte ; seules les orchestrations côté serveur appliquent les transitions consécutives à leur travail (story 35).
21. Une correction après rejet démarre une nouvelle exécution, sans reprise de session, avec accès au dossier de travail de la carte (story 36).
22. Toute exécution clôturée, quel que soit son statut, porte un coût et une durée renseignés (story 37).
23. Toute exécution qui échoue ajoute au fil de la carte un commentaire de l'orchestrateur indiquant la cause, les tours consommés et les fichiers produits (story 38).

## Implementation Decisions

### Le rôle, unité d'extension

Un **rôle** est un profil de configuration, pas du code dans le moteur. Il regroupe :

- les consignes (prompt système) ;
- les outils autorisés ;
- l'espace de travail (dossier par carte, ou clone de dépôt sur une branche pour Dev) ;
- les critères du relecteur ;
- le modèle utilisé et le réglage de réflexion approfondie (*extended thinking*) ;
- le **modèle de paramètres** (Pydantic) propre au rôle ;
- la liste fermée de ses **types de tâche**, chacun avec son **workflow par défaut**.

Ajouter un rôle = ajouter un profil, sans modifier le moteur (principe ouvert/fermé). Rôles prévus : Rapport, Dev, Mail, Diaporama. Ils sont branchés un par un : **Rapport d'abord, Dev ensuite**, puis Mail et Diaporama.

### Le workflow par défaut

Chaque type de tâche a une procédure par défaut (étapes et structure du livrable) incluse dans les consignes. Une carte peut la remplacer par une consigne explicite (`workflow_override`). But : moins de tours d'exploration et des consignes stables, donc éligibles au cache de prompt.

### Tri à deux niveaux

- **Forme** : listes déroulantes et champs propres au rôle dans le front (confort), **revalidés côté serveur** par Pydantic (sécurité). Principe de liste blanche.
- **Fond** : un agent de tri sur un petit modèle (Haiku) juge si la demande est exploitable (Definition of Ready).

### Cycle de vie d'une carte

```
À faire ──► En cours ──► En revue ──► Terminé
  ▲           │  ▲          │
  │           │  └──────────┘  rejet de l'utilisateur (2 corrections max, étape 4)
  │           ▼
  └──── Besoin de précisions ──► En cours (relance directe)
```

- « Besoin de précisions » est une **colonne** (une action m'attend). J'y réponds par commentaire et/ou en modifiant les paramètres, puis je renvoie la carte « À faire » ou directement « En cours » (ce qui relance le tri).
- **Échec** est un **badge** avec une raison, pas une colonne. Chaque raison appelle un remède différent :

  | Raison | Signification | Remède |
  |---|---|---|
  | `error` | Plantage (bug, réseau, API) | Relancer tel quel |
  | `budget_exceeded` | La tâche coûte plus que prévu | Relever le budget |
  | `max_turns` | Tâche trop grosse ou workflow flou | Découper la carte ou préciser le workflow |
  | `too_many_rejections` | 3ᵉ rejet de l'utilisateur (étape 4) | Clarifier la demande |
  | `interrupted` | Redémarrage du serveur | Relancer tel quel |

  Tant que le badge est actif, **aucune exécution automatique** n'a lieu sur la carte.
- **Acquittement d'un Échec** : seul l'utilisateur peut replacer la carte « À faire » ou « En cours ». Cela efface le badge, remet le compteur de rejets à 0 et autorise une nouvelle tentative (avec, au besoin, un budget relevé ou un commentaire ajouté).

### Contexte transmis aux agents

Chaque agent (tri, rôle, relecteur) reçoit systématiquement :

- les champs de la carte, dont `params` et l'éventuel `workflow_override` ;
- **l'intégralité du fil de commentaires**, dans l'ordre chronologique : questions du tri, réponses de l'utilisateur, critiques du relecteur.

Le fil de commentaires est donc la **mémoire de la carte** entre deux exécutions, plutôt que la session de l'agent.

### Orchestrateurs et agents : qui applique les transitions

- Les **orchestrateurs** côté serveur (déclencheurs des étapes 3–4) pilotent tout le cycle d'une exécution : ils créent le `run`, lancent l'agent, lisent son **résultat structuré** (ex. tri : prête / à préciser + questions ; relecteur : approuvée / rejetée + justification), clôturent le `run` et appliquent la transition dans le cœur Kanban **sous l'identité de l'acteur** concerné (`triage`, `worker`, `reviewer`).
- Les **agents** ne déplacent jamais une carte eux-mêmes : ils n'ont pas d'outil `move_card`. Au plus, des outils de lecture et de commentaire cadrés.
- Conséquence : si un agent plante ou atteint `MAX_TURNS`, l'orchestrateur clôture quand même le `run` et pose le badge Échec. L'état du tableau et de la table `runs` reste toujours cohérent.
- **Clôture d'une exécution échouée**, en une seule transaction : statut final du `run` (`failed`, `budget_exceeded` ou `max_turns`), **coût et durée réels toujours enregistrés** (un échec n'est pas gratuit, et un suivi qui ne compte que les réussites sous-estime la dépense), badge Échec avec la raison correspondante, verrou libéré. La carte reste dans sa colonne, les livrables partiels restent dans le dossier, le compteur de rejets ne change pas.
- **Commentaire automatique** : l'orchestrateur ajoute au fil la cause, les tours consommés et les fichiers déjà produits. L'agent neuf de la tentative suivante lit ce fil et reprend le travail partiel au lieu de recommencer.
- Le **serveur MCP** sert d'interface de pilotage pour l'utilisateur (Claude Code).

### Exécutions : verrou et tolérance aux pannes

- **Exclusivité** : une carte qui a un `run` au statut `running` est **verrouillée** contre toute transition et toute modification de paramètres. Le cœur rejette toute tentative concurrente, quelle que soit la porte d'entrée. La vérification et l'écriture se font dans une même transaction, pour qu'il n'y ait pas de course entre deux appels simultanés.
- **Nettoyage au démarrage** : au lancement du serveur, tout `run` resté `running` passe `failed`, et sa carte reçoit le badge « Échec (interrompu) ».
- **Correction après rejet** : un **agent neuf** est lancé, avec le dossier de travail existant (livrables déjà produits), les consignes du rôle et le fil de commentaires (dont la critique du relecteur). Pas de `resume=session_id` : on ne repaie pas en tokens le bruit d'exploration du premier passage.

### Données

Base SQLite, trois tables :

- `cards` : champs communs + `params` JSON validé par Pydantic ;
- `comments` : fil de discussion, auteur = acteur ;
- `runs` : télémétrie de chaque exécution (type, statut `running` / `success` / `failed` / `budget_exceeded` / `max_turns`, coût, durée, `session_id`).

Le **mode WAL** de SQLite (`PRAGMA journal_mode=WAL`) est activé **dès l'étape 1**, pour que l'interface, le serveur MCP et les exécutions en arrière-plan puissent lire pendant qu'une écriture a lieu. Les livrables sont des fichiers dans un dossier par carte. Détail dans la spec de l'étape 1.

### Déploiement : un seul conteneur

Un **seul service** regroupe le cœur SQLite, l'adaptateur MCP HTTP, l'API web FastAPI et l'orchestrateur d'agents. On évite ainsi de partager la base SQLite et les dossiers de livrables entre plusieurs conteneurs (volumes communs, verrous de fichiers entre processus).

### Architecture hexagonale

Un **cœur Kanban** indépendant porte toutes les règles métier (validation, machine à états, limite de corrections, verrou d'exécution, permissions par acteur). Il ne connaît ni MCP ni HTTP. Des **adaptateurs** fins traduisent les appels :

- adaptateur **MCP** (Claude Code) — stdio à l'étape 1, HTTP à l'étape 2 ;
- adaptateur **FastAPI** pour l'interface web (étape 5) ;
- les **orchestrateurs** d'agents (étapes 3–4) appellent aussi le cœur.

L'API `agent-hetzner` existante (exécution d'agent, streaming SSE, dossier par job, garde-fous budget et tours) devient le **moteur d'exécution** des agents.

### Sécurité

- **Identité par la connexion** : variable d'environnement en stdio, token propre à chaque acteur en HTTP. Jamais un argument déclaré par l'appelant.
- **Permissions par acteur** dans le cœur : seul le tri envoie en « Besoin de précisions », seul l'utilisateur passe en « Terminé » (étape 4), seul l'utilisateur acquitte un Échec ; l'utilisateur peut toute transition autorisée.
- **Sécurité par construction** : les capacités dangereuses n'existent pas pour l'agent (pas d'envoi de mail, pas de déplacement de carte, pas de suppression via MCP), plutôt que d'être interdites par consigne.
- **Injection de prompt** : la validation garantit la structure, pas le contenu des champs texte ni des commentaires transmis aux agents ; la défense est la limitation des outils et des permissions de chaque agent.
- Garde-fous existants conservés : token Bearer, `MAX_TURNS`, `MAX_BUDGET_USD`, conteneur non-root, un dossier par tâche.

### Rôle Rapport (v1)

- Types de tâche : `create_report`, `benchmark`, `market_study`, `case_study`.
- Formats de sortie : `md`, `pdf`, `docx`. L'agent écrit toujours du Markdown ; la conversion est faite de façon déterministe par pandoc (zéro token).
- Réflexion approfondie activable pour les recherches web.

### Étapes de construction

1. Serveur MCP Kanban en stdio + SQLite, testé avec MCP Inspector et branché sur Claude Code.
2. Passage sur Hetzner en HTTP + authentification.
3. Déclencheur « En cours » → tri puis agent du rôle en arrière-plan.
4. Relecteur « En revue ».
5. Interface web.

Puis : rôle Dev, rôle Mail, rôle Diaporama.

## Testing Decisions

- On teste le **comportement externe** du cœur Kanban (ce qu'on peut faire ou non avec une carte), jamais ses détails internes.
- Seam principal : l'interface publique du **cœur Kanban**, testée avec `pytest` sur une base SQLite en mémoire. Les adaptateurs étant sans logique métier, ils sont vérifiés par des scénarios de bout en bout (MCP Inspector, Claude Code, puis HTTP).
- Le verrou d'exécution, l'acquittement d'Échec et le nettoyage au démarrage se testent au niveau du cœur, en créant des `runs` à la main, sans lancer de vrai agent.
- Les orchestrateurs seront testés à leur étape avec des agents simulés renvoyant un résultat structuré (succès, plantage, `MAX_TURNS`), pour vérifier la cohérence de `runs` et de la carte sans payer d'appel LLM.
- CI GitHub Actions qui exécute les tests à chaque push, dès l'étape 1.
- Prior art : aucun test dans le dépôt aujourd'hui.

## Out of Scope

- **Multi-utilisateur** (comptes, droits, isolation, budget par personne) : la v1 est mono-utilisateur, assumé et documenté comme limite connue.
- **Envoi réel de mails** : jamais, uniquement des brouillons.
- **Résumé de document fourni** (`summarize_document`) : demande le téléversement de fichiers, reporté.
- **`.pptx` dans le rôle Rapport** : réservé au futur rôle Diaporama.
- **Resources et prompts MCP** : uniquement des outils en v1.
- **Plusieurs conteneurs** : un seul service tant qu'il n'y a qu'un utilisateur.

## Further Notes

Questions tranchées depuis la première version :

- **Correction après rejet** : agent neuf avec dossier, consignes et fil de commentaires, sans `resume=session_id` (voir *Exécutions*).
- **Conteneurisation** : un seul service (voir *Déploiement*).

Questions encore ouvertes, à trancher dans la spec de l'étape concernée :

- **Budget global** quotidien ou mensuel toutes cartes confondues — étape 3. `MAX_BUDGET_USD` plafonne une tâche, pas le nombre de tâches ; la table `runs` permet de calculer le cumul.
- **Annulation d'une exécution** : une carte verrouillée pendant un `run` ne peut pas être modifiée ; il faudra un moyen pour l'utilisateur d'arrêter une exécution en cours (et une durée maximale par `run`, pour qu'un agent bloqué sans plantage ne verrouille pas la carte jusqu'au prochain redémarrage) — étape 3.
- **Nom du dépôt** : à renommer, `agent-hetzner` ne décrira plus le produit.

Décisions répercutées dans la spec `kanban-etape-1-mcp` : transition `needs_info → in_progress`, acquittement d'Échec vers « En cours », verrou d'exécution, nettoyage au démarrage, mode WAL, statuts `failed` et `max_turns` dans `runs`, raison d'Échec `max_turns`.
