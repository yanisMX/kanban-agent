# Spec : Kanban agentique — étape 1 : serveur MCP Kanban (stdio + SQLite)

Status: approved

> Première étape de construction du produit décrit dans `kanban-vision`. Aucun agent n'est déclenché ici : on construit le tableau, ses règles et sa porte d'entrée MCP.

## Problem Statement

Pour que des agents puissent réaliser des cartes, il faut d'abord un tableau Kanban fiable qu'ils peuvent manipuler. Aujourd'hui il n'existe rien : pas de cartes, pas de colonnes, pas de règles. Si ces règles (transitions autorisées, validation des demandes, limite de corrections, verrou d'exécution) ne sont pas posées dès le départ dans un cœur unique, chaque porte d'entrée future (MCP, interface web, orchestrateurs) risque de les réimplémenter différemment.

## Solution

Un serveur MCP local, lancé en stdio par Claude Code sur mon Mac, qui expose un tableau Kanban stocké dans SQLite. Depuis Claude Code, je peux créer une carte Rapport, la lister, la consulter, la compléter, la déplacer et la commenter. Les règles du tableau sont appliquées par le serveur : une demande hors liste, une transition interdite ou une action sur une carte verrouillée est refusée avec un message clair.

## User Stories

1. En tant qu'utilisateur, je veux créer une carte Rapport depuis Claude Code en donnant un type de tâche, un titre, une description et les paramètres du rapport, afin d'enregistrer une demande.
2. En tant qu'utilisateur, je veux que le type de tâche soit limité à `create_report`, `benchmark`, `market_study` ou `case_study`, afin de n'enregistrer que des demandes que le système saura traiter.
3. En tant qu'utilisateur, je veux que le format de sortie soit limité à `md`, `pdf` ou `docx`, afin que le livrable soit toujours productible.
4. En tant qu'utilisateur, je veux qu'une carte invalide (rôle, type, format inconnus, champ obligatoire manquant, texte trop long) soit refusée avec un message qui explique le problème, afin de savoir quoi corriger.
5. En tant qu'utilisateur, je veux qu'une carte nouvellement créée soit dans la colonne « À faire », afin que le cycle commence toujours au même endroit.
6. En tant qu'utilisateur, je veux lister mes cartes, éventuellement filtrées par statut et par rôle, afin de voir l'état du tableau.
7. En tant qu'utilisateur, je veux consulter une carte avec tous ses champs et son fil de commentaires, afin d'en connaître tout l'historique.
8. En tant qu'utilisateur, je veux modifier le titre, la description, les paramètres, la surcharge de workflow ou le budget d'une carte, afin de la compléter ou la corriger.
9. En tant qu'utilisateur, je veux que les modifications d'une carte soient revalidées comme à la création, afin qu'une mise à jour ne puisse pas introduire de valeurs interdites.
10. En tant qu'utilisateur, je veux que le statut d'une carte ne change que via le déplacement, et jamais via la modification, afin que la machine à états ne soit pas contournable.
11. En tant qu'utilisateur, je veux déplacer une carte vers une autre colonne, afin de faire avancer son cycle de vie.
12. En tant qu'utilisateur, je veux que seules les transitions du cycle de vie soient acceptées (ex. « À faire » → « Terminé » refusé), afin qu'une carte ne soit jamais terminée sans être passée par la relecture.
13. En tant qu'utilisateur, je veux qu'un renvoi de « En revue » vers « En cours » compte comme une correction, afin d'appliquer la limite de 2 corrections.
14. En tant qu'utilisateur, je veux qu'un troisième renvoi marque la carte en Échec avec sa raison, afin que la boucle s'arrête.
15. En tant qu'utilisateur, je veux ajouter un commentaire à une carte, afin de garder un fil de discussion (questions, réponses, justifications).
16. En tant qu'utilisateur, je veux que l'auteur d'un commentaire soit déterminé par la connexion et non par un argument, afin que personne ne puisse écrire sous une autre identité.
17. En tant qu'utilisateur, je veux pouvoir indiquer un budget maximum par carte, ou le laisser vide pour utiliser la limite du serveur, afin de préparer le plafonnement des futures exécutions.
18. En tant qu'utilisateur, je veux qu'aucun outil MCP ne permette de supprimer une carte, afin qu'aucun client ou agent ne puisse détruire de données.
19. En tant qu'utilisateur, je veux voir les 6 outils et leurs descriptions dans MCP Inspector, afin de vérifier ce que le serveur expose.
20. En tant qu'utilisateur, je veux brancher le serveur sur Claude Code et le piloter en langage naturel, afin de l'utiliser vraiment au quotidien.
21. En tant qu'utilisateur, je veux que mes cartes persistent entre deux lancements du serveur, afin de ne rien perdre.
22. En tant que développeur, je veux que les règles du tableau vivent dans un cœur indépendant de MCP, afin de les réutiliser telles quelles en HTTP et dans l'interface web.
23. En tant que développeur, je veux que le cœur reçoive l'acteur à chaque action dès cette étape, afin d'ajouter les permissions par acteur plus tard sans changer son interface.
24. En tant que développeur, je veux que le schéma contienne déjà la table `runs`, afin que les étapes 3 et 4 n'aient pas à migrer la base pour tracer les exécutions.
25. En tant que développeur, je veux des tests automatisés du cœur exécutés à chaque push par une CI, afin de garder les règles vérifiées en continu.
26. En tant que recruteur, je veux voir un badge de CI verte et une section du README qui explique le serveur MCP, afin de comprendre ce qui est construit et testé.
27. En tant qu'utilisateur, je veux renvoyer une carte de « Besoin de précisions » directement « En cours », et pas seulement « À faire », afin de relancer le traitement sans étape inutile.
28. En tant qu'utilisateur, je veux qu'une carte en Échec refuse toute transition sauf mon acquittement vers « À faire » ou « En cours », qui efface le badge et remet le compteur de corrections à 0, afin de décider moi-même d'une nouvelle tentative.
29. En tant qu'utilisateur, je veux pouvoir relever le budget ou corriger les paramètres d'une carte en Échec avant de l'acquitter, afin que la nouvelle tentative ait une chance de réussir.
30. En tant qu'utilisateur, je veux qu'une carte ayant une exécution en cours refuse toute transition et toute modification, afin qu'aucun changement ne survienne pendant qu'un agent travaille.
31. En tant qu'utilisateur, je veux qu'au démarrage du serveur toute exécution restée en cours passe en échec et que sa carte porte le badge « Échec (interrompu) », afin qu'aucune carte ne reste verrouillée pour toujours.
32. En tant que développeur, je veux que le cœur expose dès maintenant l'ouverture et la clôture d'une exécution (sans les exposer en MCP), afin que les orchestrateurs de l'étape 3 s'y branchent sans changer le cœur.
33. En tant que développeur, je veux que la base fonctionne en mode WAL, afin que l'interface, le serveur MCP et les exécutions en arrière-plan puissent lire pendant une écriture.

## Acceptance Criteria

1. Créer une carte Rapport valide la place en « À faire » avec `revision_count` = 0 et sans badge Échec (stories 1, 5).
2. Créer ou modifier une carte avec un rôle, un type de tâche ou un format hors liste, un champ obligatoire manquant ou un texte trop long est refusé avec un message explicite ; rien n'est écrit en base (stories 2, 3, 4, 9).
3. `list_cards` renvoie toutes les cartes, et filtre correctement par statut et par rôle (story 6).
4. `get_card` renvoie la carte et ses commentaires dans l'ordre chronologique ; un identifiant inconnu donne une erreur claire (story 7).
5. `update_card` modifie les champs éditables et ne permet pas de changer le statut, le compteur de corrections ni le badge Échec (stories 8, 10).
6. `move_card` accepte exactement les transitions de la machine à états et refuse toutes les autres avec un message indiquant les transitions possibles (stories 11, 12, 27).
7. Deux renvois « En revue » → « En cours » sont acceptés et incrémentent le compteur ; le troisième est accepté lui aussi (la carte passe « En cours », `revision_count` = 3) et marque la carte en Échec avec la raison `too_many_rejections` (stories 13, 14).
8. Un commentaire ajouté porte comme auteur l'acteur de la connexion ; aucun outil n'accepte d'argument d'auteur (stories 15, 16).
9. Le serveur refuse de démarrer si l'identité de la connexion n'est pas fournie ou n'est pas reconnue (story 16).
10. MCP Inspector liste exactement les 6 outils `list_cards`, `get_card`, `create_card`, `update_card`, `move_card`, `add_comment`, chacun avec une description ; aucun outil de suppression ni de gestion des exécutions (stories 18, 19, 32).
11. Scénario de bout en bout dans Claude Code : créer une carte benchmark « hébergeurs VPS européens » au format PDF → la lister → la passer « En cours » → la commenter → tenter de la passer « Terminé » : refusé, et Claude Code explique pourquoi (stories 12, 20).
12. Après arrêt et relance du serveur, les cartes et commentaires créés sont toujours présents (story 21).
13. Le schéma de base contient les tables `cards`, `comments` et `runs` (story 24).
14. `pytest` passe localement et dans une CI GitHub Actions déclenchée à chaque push ; le README affiche le badge et documente le branchement du serveur sur Claude Code (stories 25, 26).
15. Une carte en Échec refuse toute transition autre que « À faire » ou « En cours » ; ces deux transitions effacent le badge et remettent le compteur à 0 (story 28).
16. Une carte en Échec, sans exécution en cours, accepte une modification de ses paramètres et de son budget (story 29).
17. Tant qu'une exécution `running` existe sur une carte, `move_card` et `update_card` sont refusés avec un message indiquant que la carte est verrouillée ; deux tentatives d'ouverture d'exécution simultanées sur la même carte n'en créent qu'une seule (story 30).
18. Au démarrage, toute exécution `running` passe `failed` et sa carte porte le badge Échec avec la raison `interrupted` (story 31).
19. Une base fichier ouverte par le cœur est en mode WAL (story 33).

## Implementation Decisions

### Architecture hexagonale

- **Cœur Kanban** : module Python pur qui porte toutes les règles (validation Pydantic, machine à états, limite de corrections, gestion de l'Échec, verrou d'exécution, acteur de chaque action). Il ne dépend ni de MCP ni de HTTP. Son interface publique expose :
  - les opérations du tableau : créer, lister, lire, modifier, déplacer, commenter ;
  - les opérations d'exécution : **ouvrir** une exécution (crée un `run` `running`, refusé si la carte en a déjà une ou est en Échec), **clôturer** une exécution (statut final, coût, durée), et **nettoyer** les exécutions interrompues ;
  - chacune reçoit l'**acteur** en paramètre et signale les refus par des erreurs métier explicites (validation, transition interdite, carte introuvable, carte verrouillée, carte en Échec).
- **Dépôt SQLite** : module `sqlite3` de la bibliothèque standard, sans ORM, SQL écrit à la main. Chemin de la base configurable par `KANBAN_DB` (facultatif), par défaut `~/.kanban-agent/kanban.db` : absolu, hors du dépôt, dossier créé s'il manque. Base en mémoire pour les tests. À l'ouverture d'une base fichier : `PRAGMA journal_mode=WAL` et clés étrangères activées.
- **Atomicité** : toute règle qui *vérifie puis écrit* (verrou d'exécution, transition, compteur de corrections) s'exécute dans **une seule transaction** d'écriture, ouverte d'emblée en écriture (`BEGIN IMMEDIATE`), pour qu'aucun autre appel ne s'intercale entre la vérification et l'écriture.
- **Adaptateur MCP** : SDK `mcp` officiel (API `FastMCP`), transport stdio. Au démarrage, il lit l'identité de la connexion puis appelle le nettoyage des exécutions interrompues. Il traduit chaque appel d'outil en appel au cœur et convertit les erreurs métier en erreurs d'outil lisibles par le modèle. Il ne contient **aucune règle métier** et n'expose **pas** les opérations d'exécution.
- Le cœur et l'adaptateur vivent dans le dépôt existant, à côté de l'API `agent-hetzner`, sans la modifier à cette étape.

### Identité

- L'acteur est fixé **au lancement** du serveur par une variable d'environnement (`KANBAN_ACTOR`), déclarée dans la configuration MCP de Claude Code.
- Acteurs connus du cœur : `user`, `triage`, `worker`, `reviewer`. À cette étape, seul `user` est utilisé en pratique.
- Les **permissions par acteur** (qui a le droit de faire quelle transition, dont « seul l'utilisateur acquitte un Échec ») sont définies dans la vision et appliquées à l'étape 3 ; l'interface du cœur les permet déjà puisqu'elle reçoit l'acteur.

### Modèle de carte

Champs communs de la table `cards` :

| Champ | Description |
|---|---|
| `id` | Identifiant entier |
| `title` | Titre court |
| `description` | Demande en langage naturel |
| `role` | `report` (seul rôle à cette étape) |
| `status` | `todo`, `in_progress`, `needs_info`, `in_review`, `done` |
| `failed`, `failure_reason` | Badge Échec et sa raison : `error`, `budget_exceeded`, `max_turns`, `too_many_rejections`, `interrupted` |
| `revision_count` | Nombre de renvois « En revue » → « En cours » depuis le dernier acquittement |
| `workflow_override` | Surcharge du workflow par défaut, ou vide |
| `max_budget_usd` | Budget maximum de la carte, ou vide (= limite du serveur) ; strictement positif s'il est fourni |
| `params` | JSON des champs propres au rôle |
| `created_at`, `updated_at` | Horodatages |

Champs `params` du rôle Rapport — forme issue de la discussion, à affiner au codage :

```python
# prototype : forme de la validation, pas le code final
class ReportParams(BaseModel):
    task_type: Literal["create_report", "benchmark", "market_study", "case_study"]
    subject: str            # sujet précis
    goal: str               # à quoi servira le rapport
    audience: str           # pour qui
    depth: Literal["summary", "in_depth"]
    output_format: Literal["md", "pdf", "docx"]

# union discriminée sur `role` : un modèle de paramètres par rôle
CardParams = Annotated[Union[ReportParams, ...], Field(discriminator="role")]
```

Les champs texte ont une longueur maximale. SQLite stocke `params` tel quel ; c'est le cœur qui garantit sa structure en validant à **chaque écriture** (création et modification).

### Autres tables

- `comments` : `id`, `card_id`, `author` (acteur), `body`, `created_at`.
- `runs` : `id`, `card_id`, `kind` (`triage`, `work`, `review`), `status` (`running`, `success`, `failed`, `budget_exceeded`, `max_turns`), `cost_usd`, `duration_ms`, `session_id`, `started_at`, `ended_at`. Aucun agent ne l'alimente à cette étape ; elle n'est écrite que par les opérations d'exécution du cœur (tests, nettoyage).

### Machine à états

```
# prototype : transitions autorisées (carte sans badge Échec)
todo         -> in_progress
in_progress  -> needs_info     # tri : demande trop floue
needs_info   -> todo           # après complément
needs_info   -> in_progress    # relance directe
in_progress  -> in_review
in_review    -> done           # approbation
in_review    -> in_progress    # rejet : revision_count += 1
                               # au 3e rejet : déplacement accepté (revision_count = 3), failed = true, raison too_many_rejections

# carte avec badge Échec : seules transitions possibles
<tout statut> -> todo          # acquittement : failed = false, revision_count = 0
<tout statut> -> in_progress   # idem
```

Toute autre transition est refusée. `done` est terminal. Une carte ayant une exécution `running` refuse **toute** transition et **toute** modification.

### Règles de modification

`update_card` est accepté si la carte n'a pas d'exécution `running` **et** si elle est en « À faire », en « Besoin de précisions » ou en Échec. Il ne touche jamais `status`, `revision_count`, `failed` ni `failure_reason`. Les `params` envoyés sont fusionnés champ par champ avec les `params` existants, puis l'ensemble est revalidé par Pydantic ; si le résultat est invalide, rien n'est modifié.

### Outils MCP

| Outil | Rôle |
|---|---|
| `list_cards(status?, role?)` | Lister, avec filtres optionnels |
| `get_card(id)` | Lire une carte et ses commentaires |
| `create_card(role, title, description, params, workflow_override?, max_budget_usd?)` | Créer une carte (statut `todo`) |
| `update_card(id, …)` | Modifier les champs éditables |
| `move_card(id, status)` | Déplacer selon la machine à états |
| `add_comment(id, body)` | Commenter ; l'auteur vient de la connexion |

Pas d'outil de suppression, ni d'ouverture ou de clôture d'exécution. Pas de resources ni de prompts MCP. Les descriptions d'outils sont rédigées pour un modèle : elles disent quand utiliser l'outil et quelles valeurs sont permises.

## Testing Decisions

- **Ce qu'est un bon test ici** : il vérifie un comportement observable du tableau (« une transition interdite est refusée », « le 3ᵉ rejet marque l'Échec »), jamais la structure interne (requêtes SQL, noms de fonctions privées).
- **Seam unique automatisé** : l'interface publique du **cœur Kanban**, testée avec `pytest`. Une base neuve par test, **en mémoire** par défaut. Comportements couverts au minimum :
  - création valide → « À faire » ;
  - type de tâche, format ou rôle hors liste → refus ; champ manquant ou trop long → refus ;
  - modification revalidée, incapable de toucher au statut, refusée hors des colonnes autorisées ;
  - chaque transition autorisée acceptée, un échantillon de transitions interdites refusé ;
  - deux rejets acceptés, le troisième → Échec ;
  - carte en Échec : transitions refusées sauf acquittement ; l'acquittement efface le badge et le compteur ; modification acceptée ;
  - exécution ouverte → `move_card` et `update_card` refusés ; deuxième ouverture refusée ;
  - nettoyage : une exécution `running` passe `failed` et la carte prend le badge `interrupted` ;
  - un commentaire porte l'acteur fourni au cœur.
- **Tests sur base fichier** (dossier temporaire de `pytest`) pour ce que la base en mémoire ne peut pas montrer : persistance après réouverture, mode WAL (une base en mémoire ne passe pas en WAL), et ouverture concurrente d'exécution depuis deux connexions.
- **Adaptateur MCP** : pas de logique métier, donc pas de tests des règles du tableau à ce niveau. En revanche, ses protections de sécurité sont testées automatiquement via `create_server(env)` puis `list_tools` / `call_tool` en mémoire : refus de démarrer sans `KANBAN_ACTOR`, liste d'outils fermée, traduction des erreurs métier en erreurs MCP. Le reste est vérifié par MCP Inspector et par le scénario de bout en bout dans Claude Code (critères 10 et 11). *(Décision du 2026-11-18, revue d'architecture.)*
- **CI** : GitHub Actions exécute `pytest` à chaque push.
- **Prior art** : aucun test dans le dépôt actuellement ; cette étape pose la convention.

## Out of Scope

- Transport HTTP et authentification par token (étape 2).
- Déploiement sur Hetzner (étape 2).
- Orchestrateurs et agents : tri, réalisation, relecture (étapes 3 et 4) ; aucune exécution réelle n'est lancée.
- Permissions par acteur appliquées (étape 3).
- Ouverture d'une exécution sur une carte « Terminé » : aucune règle à l'étape 1, question reportée à l'étape 3 avec les permissions par acteur (décision du 2026-11-18).
- Annulation d'une exécution en cours et durée maximale par exécution (étape 3).
- Interface web et suppression de carte (étape 5).
- Génération des livrables et conversion pandoc (étape 3).
- Rôles autres que Rapport ; `summarize_document` ; `.pptx`.
- Resources et prompts MCP.

## Further Notes

Décisions **ajoutées à la rédaction**, validées par l'utilisateur le 2026-11-17 :

1. **Démarrage refusé sans identité** : si `KANBAN_ACTOR` est absente ou inconnue, le serveur ne démarre pas (on échoue fermé plutôt que de prendre une identité par défaut).
2. **Colonnes où la modification est permise** : « À faire », « Besoin de précisions » et cartes en Échec (ajoutées pour pouvoir relever le budget avant un acquittement).
3. **Opérations d'exécution dans le cœur dès l'étape 1** : ouvrir, clôturer, nettoyer. Elles servent aux tests du verrou et du nettoyage, et préparent l'étape 3. Elles ne sont pas exposées en MCP.
4. **Raisons d'Échec codifiées** : `error`, `budget_exceeded`, `max_turns`, `too_many_rejections`, `interrupted`, pour que l'interface et les statistiques puissent les distinguer. Chaque raison appelle un remède différent (voir la vision). La clôture d'exécution du cœur enregistre toujours le coût et la durée, quel que soit le statut.

Décisions tranchées par la mise à jour de la vision : sortie d'Échec vers « À faire » ou « En cours » ; « 2 corrections au maximum » = le 3ᵉ rejet marque l'Échec.

À reprendre à l'étape 2 : en stdio, **chaque session Claude Code lance son propre processus** serveur, et chacun nettoie les exécutions au démarrage. C'est sans risque ici (aucune exécution réelle), mais quand des exécutions tourneront, une session qui démarre ne doit pas marquer « interrompue » l'exécution vivante d'un autre processus. Le passage à un serveur HTTP unique règle ce cas.
