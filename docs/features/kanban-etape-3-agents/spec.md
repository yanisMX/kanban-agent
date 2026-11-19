# Spec : Kanban agentique — étape 3 : orchestrateur, tri et agent Rapport

Status: approved

> Jusqu'ici, le tableau enregistre des cartes mais rien ne les réalise. Cette étape branche les agents : passer une carte « En cours » lance le tri (Haiku), puis l'agent Rapport (Sonnet), et la carte arrive « En revue » avec son livrable en Markdown, PDF ou Word. Le relecteur viendra à l'étape 4. Source des choix : `decisions.md` (Q1 à Q17).

## Problem Statement

Le tableau est en ligne, mais c'est une simple liste. Je dois encore lancer chaque tâche à la main avec l'ancienne API `/run`, qui pose plusieurs problèmes :

- **Une carte « En cours » ne déclenche rien.** Le geste qui devait suffire à déléguer un travail n'a aucun effet.
- **Une demande floue part quand même.** Aucun contrôle ne précède le lancement d'un agent coûteux.
- **L'ancienne API est le maillon faible.** Son agent a `Bash`, tourne sous le même utilisateur que le serveur et peut donc écrire dans la base du tableau sans passer par ses règles, ou lire le jeton Claude.
- **Aucune limite globale.** Le budget est plafonné par tâche, pas par jour. Le serveur utilise mon abonnement Claude : une dérive épuiserait le quota que je partage avec Claude Code sur mon Mac.
- **Pas de reprise en main.** Une exécution bloquée verrouille sa carte jusqu'au prochain redémarrage, et je ne peux pas arrêter un agent qui part dans la mauvaise direction.

## Solution

Un **orchestrateur**, du code déterministe tournant dans le serveur, observe le tableau et fait converger chaque carte « En cours » vers son étape suivante :

- il lance d'abord le **tri**, un agent Haiku sans outil, qui juge la carte prête ou pose ses questions (la carte part alors en « Besoin de précisions ») ;
- si la carte est prête, il lance l'**agent Rapport** (Sonnet), qui recherche sur le web et écrit `rapport.md` dans le dossier de la carte, sans `Bash` et sans pouvoir sortir de ce dossier ;
- il convertit le rapport dans le format demandé par une conversion isolée (pandoc et Typst), publie le résumé de l'agent en commentaire et passe la carte « En revue » ;
- les agents n'ont **aucun accès au tableau** : ils reçoivent la carte et son fil dans leur prompt et rendent un résultat structuré, que l'orchestrateur revalide avant d'agir ;
- le **prompt système** de chaque agent vient uniquement de fichiers versionnés : rien de ce que contient une carte n'y entre ;
- des garde-fous bornent chaque exécution : tours, budget et durée par agent, plafond de dépense quotidien, pause automatique quand le quota de l'abonnement est atteint ;
- je peux **annuler** une exécution en remettant la carte « À faire » ;
- je télécharge le livrable par une route HTTP protégée par mon jeton.

L'ancienne API `/run`, son agent avec `Bash` et son jeton sont retirés.

## User Stories

### Déclenchement et cycle

1. En tant qu'utilisateur, je veux que passer une carte « En cours » lance automatiquement son traitement, afin de déléguer d'un seul geste.
2. En tant qu'utilisateur, je veux que le déclenchement fonctionne quelle que soit la porte d'entrée du déplacement (MCP aujourd'hui, interface web demain), afin de n'avoir qu'un comportement à connaître.
3. En tant qu'utilisateur, je veux qu'une carte passée « En cours » juste avant un redémarrage du serveur soit traitée après le redémarrage, afin qu'aucune demande ne se perde.
4. En tant qu'utilisateur, je veux qu'une carte « En cours » passe d'abord par le tri, puis par l'agent Rapport, afin de ne payer un gros agent que pour une demande exploitable.
5. En tant qu'utilisateur, je veux voir à quelle étape se trouve une carte « En cours » (tri ou réalisation), afin de savoir ce qui se passe.
6. En tant qu'utilisateur, je veux que renvoyer « En cours » une carte venue de « À faire » ou de « Besoin de précisions » relance le tri, afin que mes précisions soient jugées.
7. En tant qu'utilisateur, je veux qu'acquitter un Échec vers « En cours » relance le tri, afin que mes modifications (paramètres, budget) soient jugées.
8. En tant qu'utilisateur, je veux qu'une seule exécution tourne à la fois et que les autres cartes attendent leur tour, afin que la dépense et la mémoire du serveur restent prévisibles.
9. En tant qu'utilisateur, je veux que les cartes en attente soient traitées dans leur ordre d'arrivée, afin qu'aucune ne reste oubliée.
10. En tant qu'utilisateur, je veux qu'une carte en Échec ne soit jamais lancée, afin qu'un problème ne consomme pas de budget en boucle.

### Tri

11. En tant qu'utilisateur, je veux qu'un agent de tri sur Haiku juge si ma carte est assez précise, selon des critères fixés pour le rôle Rapport, afin de ne pas lancer un agent coûteux sur une demande floue.
12. En tant qu'utilisateur, je veux qu'une carte jugée floue passe en « Besoin de précisions » avec les questions du tri en commentaire (une à cinq), afin de savoir quoi compléter.
13. En tant qu'utilisateur, je veux qu'une carte jugée prête reste « En cours » et passe à la réalisation, afin que le travail enchaîne sans moi.
14. En tant qu'utilisateur, je veux que seul le tri puisse déclarer une carte prête, afin que les permissions par acteur restent cohérentes.
15. En tant qu'utilisateur, je veux que le tri n'ait aucun outil, afin qu'il ne puisse rien faire d'autre que rendre son verdict.

### Agent Rapport

16. En tant qu'utilisateur, je veux que l'agent Rapport réalise ma carte en suivant le workflow par défaut de son type de tâche, afin de ne pas payer des tours d'exploration.
17. En tant qu'utilisateur, je veux qu'une surcharge de workflow sur ma carte remplace le workflow par défaut sans jamais lever les règles du rôle, afin de garder la main sur les cas particuliers sans casser le livrable.
18. En tant qu'utilisateur, je veux que l'agent Rapport puisse chercher et lire des pages web, afin de produire benchmarks et études de marché.
19. En tant qu'utilisateur, je veux que la profondeur « approfondie » active la réflexion adaptative du modèle et que la profondeur « résumé » ne l'active pas, afin que le paramètre que je remplis déjà règle le coût.
20. En tant qu'utilisateur, je veux que les rapports soient en français par défaut, sauf si la carte demande une autre langue.
21. En tant qu'utilisateur, je veux que l'agent Rapport n'ait pas `Bash` et ne puisse lire ni écrire aucun fichier hors du dossier de sa carte, afin qu'une page web piégée ne puisse atteindre ni la base ni les secrets.
22. En tant qu'utilisateur, je veux que l'agent Rapport n'ait aucun moyen de lire ou de modifier le tableau, afin qu'une injection de consigne ne puisse pas fausser mes cartes.
23. En tant qu'utilisateur, je veux que la réalisation terminée passe la carte « En revue » avec le résumé de l'agent en commentaire, afin de savoir que le livrable est prêt.
24. En tant qu'utilisateur, je veux qu'une réalisation qui ne produit pas `rapport.md` finisse en Échec `error`, afin que la carte ne prétende jamais avoir un livrable qu'elle n'a pas.

### Consignes et prompts

25. En tant qu'utilisateur, je veux que le prompt système de chaque agent ne dépende que du rôle et du type de tâche, et jamais du contenu de la carte, de mes commentaires ou des questions du tri, afin que les règles que j'ai relues ne puissent pas être réécrites.
26. En tant qu'utilisateur, je veux que la carte, sa surcharge de workflow et tout son fil de commentaires soient transmis à l'agent comme des données délimitées, afin qu'il distingue ma demande d'un texte qui prétend en être une.
27. En tant qu'utilisateur, je veux que chaque type de tâche ait son workflow par défaut versionné dans le dépôt, et que l'absence d'un workflow fasse échouer les contrôles, afin qu'un type ne soit jamais servi sans procédure.
28. En tant qu'utilisateur, je veux relire le contenu des workflows avant leur fusion, afin que la qualité des rapports reste sous mon jugement.

### Résultats structurés

29. En tant qu'utilisateur, je veux que le verdict du tri et le résumé de l'agent Rapport soient obtenus sous forme structurée puis revalidés par le serveur, afin que l'orchestrateur ne décide jamais sur un texte libre.
30. En tant qu'utilisateur, je veux qu'un résultat absent ou invalide finisse en Échec `error`, afin qu'une réponse malformée ne fasse jamais avancer une carte.
31. En tant qu'utilisateur, je veux qu'aucun chemin de fichier fourni par un agent ne soit réutilisé par le serveur, afin d'exclure toute traversée de répertoire.

### Livrables et conversion

32. En tant qu'utilisateur, je veux que chaque carte ait son propre dossier de travail, conservé entre deux tentatives, afin qu'une nouvelle tentative reprenne le travail partiel.
33. En tant qu'utilisateur, je veux recevoir le rapport en Markdown, PDF ou Word selon le format de la carte, afin de l'utiliser directement.
34. En tant qu'utilisateur, je veux que la conversion ne puisse ni lire un fichier hors du dossier de la carte, ni joindre le réseau, ni embarquer du contenu brut (HTML, LaTeX), afin qu'un rapport piégé ne fasse pas fuir la base par notre propre outil.
35. En tant qu'utilisateur, je veux qu'une conversion qui échoue ou dépasse sa durée finisse en Échec `error`, afin que la carte ne reste pas bloquée.
36. En tant qu'utilisateur, je veux télécharger le livrable d'une carte par une route HTTP protégée par mon jeton, afin de le récupérer depuis mon Mac avant l'interface web.
37. En tant qu'utilisateur, je veux que cette route ne prenne aucun chemin en paramètre et serve le fichier en téléchargement avec son type, afin qu'elle ne puisse servir que le livrable de la carte.

### Garde-fous d'exécution

38. En tant qu'utilisateur, je veux que chaque agent ait ses propres limites de tours, de budget et de durée, plafonnées par les limites du serveur, afin qu'un agent rapide ne dispose pas de la marge d'un agent lent.
39. En tant qu'utilisateur, je veux que le budget de ma carte ne puisse que baisser celui de l'agent Rapport, afin de garder la main sans dépasser le plafond du serveur.
40. En tant qu'utilisateur, je veux qu'une exécution qui dépasse sa durée maximale soit arrêtée et marque la carte en Échec `timeout`, afin qu'un agent bloqué ne verrouille ni la carte ni la file d'attente.
41. En tant qu'utilisateur, je veux qu'aucune exécution ne démarre si la dépense du jour, ajoutée au budget de l'agent à lancer, dépasse le plafond quotidien, afin que ma consommation reste bornée quelle que soit la cause d'une dérive.
42. En tant qu'utilisateur, je veux qu'une carte retenue par le plafond quotidien attende sans badge, avec un seul commentaire, puis reparte d'elle-même le lendemain, afin de ne rien avoir à acquitter.
43. En tant qu'utilisateur, je veux que le plafond quotidien soit réglable sans livrer de code, afin de l'ajuster à mon usage.
44. En tant qu'utilisateur, je veux qu'une limite d'usage de l'abonnement atteinte mette l'orchestrateur en pause jusqu'à sa remise à zéro, sans badge sur la carte concernée et avec un seul commentaire qui donne l'heure de reprise, afin de ne pas accumuler des Échecs pour une cause passagère.
45. En tant qu'utilisateur, je veux que le coût et la durée de chaque exécution soient toujours enregistrés, au pire cas et signalés comme estimés quand le coût réel est inconnu, afin que le plafond quotidien ne sous-estime jamais la dépense.
46. En tant qu'utilisateur, je veux qu'une exécution qui échoue ajoute un commentaire automatique avec la cause, les tours consommés, le coût et les fichiers déjà produits, afin de comprendre ce qui s'est passé.

### Annulation

47. En tant qu'utilisateur, je veux annuler une exécution en cours en remettant sa carte « À faire », afin d'arrêter un agent qui part dans la mauvaise direction.
48. En tant qu'utilisateur, je veux que l'annulation garde la carte, son fil et ses fichiers, sans badge Échec, afin de corriger puis relancer.
49. En tant qu'utilisateur, je veux que seul `user` puisse faire ce retour pendant une exécution, et que tout autre déplacement ou modification reste refusé par le verrou, afin que l'exception reste étroite.
50. En tant qu'utilisateur, je veux qu'un agent qui termine au moment même où j'annule ne fasse pas passer la carte « En revue », afin que mon annulation l'emporte toujours.
51. En tant qu'utilisateur, je veux que remettre « En cours » une carte dont l'annulation n'est pas encore traitée soit refusé, afin que deux exécutions ne se chevauchent jamais.

### Surface d'attaque

52. En tant qu'utilisateur, je veux que l'ancienne API (`/run`, `/run/stream`, `/jobs/…`, sa page web) et son jeton disparaissent, afin qu'aucun agent doté de `Bash` ne reste exposé.
53. En tant qu'utilisateur, je veux que `/mcp` n'accepte plus que mon jeton, et que les jetons HTTP du tri, du réalisateur et du relecteur soient supprimés, afin qu'aucun privilège ne reste sans propriétaire.
54. En tant qu'utilisateur, je veux que l'orchestrateur agisse sur le tableau sous l'identité de l'acteur concerné (`triage`, `worker`), afin que le fil dise qui a fait quoi et que les permissions par acteur s'appliquent.
55. En tant qu'utilisateur, je veux que le serveur MCP stdio de mon Mac ne lance jamais d'agent, afin qu'il reste un simple accès au tableau.

### Production et présentation

56. En tant qu'utilisateur, je veux que la base de production existante (cartes, commentaires, exécutions) soit conservée et mise à niveau automatiquement au déploiement, afin de ne rien perdre.
57. En tant qu'utilisateur, je veux qu'une vraie carte Rapport aille de « En cours » à « En revue » en production, avec un PDF téléchargeable, afin de vérifier la chaîne de bout en bout.
58. En tant que recruteur, je veux lire dans le README comment l'orchestrateur, les agents et les garde-fous s'articulent, et quelles limites sont assumées (dont l'usage personnel du jeton d'abonnement), afin d'évaluer les choix.

## Acceptance Criteria

1. Une carte passée « En cours » par MCP déclenche un tri, sans autre action, en quelques secondes (stories 1, 2, 4).
2. Une carte passée « En cours » alors que l'orchestrateur est arrêté est traitée à son redémarrage (story 3).
3. Une carte « En cours » montre son étape : `triage` à l'entrée par `user` (depuis « À faire », « Besoin de précisions » ou un acquittement), `work` après un tri « prête » ; `update_card` refuse de la modifier (stories 5, 6, 7, 13).
4. Avec deux cartes « En cours », une seule exécution est `running` à la fois ; la plus ancienne passe d'abord (stories 8, 9).
5. Une carte en Échec ne reçoit aucune exécution, quel que soit le nombre de passages de l'orchestrateur (story 10).
6. Un tri « à préciser » fait passer la carte « Besoin de précisions » avec un commentaire de questions signé `triage` ; un tri « prête » laisse la carte « En cours » à l'étape `work` (stories 11, 12, 13, 14).
7. Les options données au tri ne contiennent aucun outil ; celles de l'agent Rapport contiennent exactement `Read, Write, Edit, Glob, Grep, WebSearch, WebFetch` et pas `Bash` (stories 15, 18, 21).
8. Le garde de chemins refuse tout chemin qui sort du dossier de la carte, y compris par `..`, chemin absolu ou lien symbolique, pour chaque outil de fichier, et l'accepte dans le dossier (story 21).
9. Les options de l'agent Rapport ne contiennent aucun serveur MCP ni jeton du tableau (story 22).
10. Pour un même rôle et un même type de tâche, le prompt système est identique quels que soient la carte, sa surcharge de workflow et ses commentaires ; la surcharge et les commentaires figurent dans le message utilisateur (stories 17, 25, 26).
11. Chaque type de tâche du rôle Rapport a un workflow par défaut ; un type sans workflow fait échouer `make check` (story 27).
12. `depth = in_depth` active la réflexion adaptative ; `depth = summary` ne l'active pas (story 19).
13. Une réalisation réussie produit `rapport.md` et le livrable au format demandé, ajoute le résumé de l'agent en commentaire signé `worker` et fait passer la carte « En revue » (stories 16, 23, 33, 54).
14. Une réalisation sans `rapport.md`, un résultat structuré absent ou invalide, ou une conversion en échec, donne une exécution `failed` et un Échec `error`, sans déplacement (stories 24, 30, 35).
15. Aucun chemin renvoyé par un agent n'est utilisé par le serveur ; le résultat de l'agent Rapport ne contient aucun champ de chemin (story 31).
16. Une conversion d'un Markdown hostile (LaTeX `\input`, HTML brut, image pointant hors du dossier) produit un fichier sans le contenu visé et sans accès réseau, en PDF comme en Word (story 34).
17. `GET /cards/{id}/deliverable` sans jeton `user` valide reçoit 401 ; avec, il renvoie le livrable en pièce jointe avec son type, ou 404 s'il n'existe pas ; la route n'accepte aucun chemin (stories 36, 37).
18. Une deuxième tentative sur une carte retrouve les fichiers de la première dans son dossier (story 32).
19. Les limites de tours, de budget et de durée passées à chaque agent sont celles de son profil, plafonnées par `MAX_TURNS` et `MAX_BUDGET_USD` ; le budget de la carte ne peut que baisser celui de l'agent Rapport (stories 38, 39).
20. Une exécution qui dépasse sa durée maximale est arrêtée, clôturée `timeout` au coût du budget de l'agent, et sa carte porte l'Échec `timeout` (stories 40, 45).
21. Quand la dépense du jour plus le budget de l'agent à lancer dépasse `DAILY_BUDGET_USD`, aucune exécution ne démarre ; la carte reste sans badge, reçoit un seul commentaire, et repart après minuit UTC (stories 41, 42, 43).
22. Une limite d'usage refusée clôture l'exécution `rate_limited`, laisse la carte « En cours » sans badge avec un seul commentaire donnant l'heure de reprise, et aucune exécution ne démarre avant `resets_at` (story 44).
23. Toute exécution clôturée porte un coût et une durée ; un coût au pire cas est signalé comme estimé dans le commentaire (story 45).
24. Toute exécution en échec ajoute un commentaire de l'orchestrateur avec la cause, les tours, le coût et la liste des fichiers du dossier (story 46).
25. Pendant une exécution, `user` peut déplacer la carte « En cours » → « À faire » ; l'exécution est ensuite clôturée `cancelled`, la carte n'a pas de badge et garde fil et fichiers ; tout autre déplacement ou modification, et tout déplacement par un autre acteur, reste refusé (stories 47, 48, 49).
26. Un agent qui finit après une demande d'annulation ne fait pas passer la carte « En revue » (story 50).
27. Remettre « En cours » une carte dont l'exécution annulée est encore `running` est refusé (story 51).
28. `/run`, `/run/stream` et `/jobs/…` n'existent plus ; `AGENT_TOKEN` n'est plus lu ni requis (story 52).
29. `/mcp` refuse en 401 les anciens jetons `triage`, `worker` et `reviewer` ; le serveur démarre avec le seul jeton `user` (story 53).
30. Le serveur MCP stdio ne démarre aucun orchestrateur (story 55).
31. Une base au schéma de l'étape 2 est mise à niveau au démarrage sans perte de cartes, de commentaires ni d'exécutions (story 56).
32. En production, une vraie carte Rapport au format PDF passe de « En cours » à « En revue », et son PDF se télécharge par la route du livrable (story 57).
33. Le README décrit l'orchestrateur, les agents, les garde-fous et les limites assumées, dont l'usage personnel du jeton d'abonnement (story 58).

## Implementation Decisions

### Orchestrateur

- **Réconciliation** : une boucle appelle `reconcile_once()` environ toutes les 2 s. Chaque passage :
  1. traite les annulations demandées ;
  2. vérifie la pause de limite d'usage ;
  3. choisit la plus ancienne carte « En cours », sans badge et sans exécution `running` ;
  4. vérifie le plafond quotidien ;
  5. lance l'agent de son étape (`triage` → tri, `work` → Rapport).
- **Dans le processus** de l'application HTTP, démarré et arrêté par son cycle de vie ; `MAX_CONCURRENT_RUNS=1` par défaut ; uvicorn reste à un seul worker. Le serveur stdio ne démarre pas d'orchestrateur.
- **Appels directs au cœur** sous l'identité de l'acteur (`triage` pour le verdict, `worker` pour la réalisation) : ouverture et clôture d'exécution, commentaires, déplacements. Pas de MCP entre l'orchestrateur et le cœur.
- Les refus de `start_run` et `finish_run` se testent aussi par l'orchestrateur (règle F-014).

### Port `AgentRunner`

- L'orchestrateur passe un **profil** et un **contexte** (prompt système, message utilisateur, dossier de travail, limites). Il reçoit un **résultat normalisé** : statut (`success`, `failed`, `budget_exceeded`, `max_turns`, `timeout`, `rate_limited`, `cancelled`), coût, coût estimé ou non, tours, durée, sortie structurée, heure de remise à zéro du quota.
- Adaptateur de production sur le Claude Agent SDK : `output_format` (schéma JSON), lecture de `structured_output`, de `RateLimitEvent` et de `AssistantMessage.error`, durée maximale par `asyncio.timeout`, annulation de la tâche, qui tue le CLI.
- L'orchestrateur et le cœur n'importent pas `claude_agent_sdk` (contrat import-linter).

### Profils d'agent

Configuration en code, une par agent, plafonnée par le serveur :

| Profil | Modèle | Outils | `max_run_seconds` | `max_turns` | `max_budget_usd` | Réflexion |
|---|---|---|---|---|---|---|
| Tri | `claude-haiku-5-5` | aucun | 60 | 3 | 0,05 | non |
| Rapport | `claude-sonnet-5-5` | `Read, Write, Edit, Glob, Grep, WebSearch, WebFetch` | 600 | 20 | 0,50, que la carte peut baisser | adaptative si `in_depth` |

Aucun agent n'a de serveur MCP, de jeton du tableau ni de `Bash`. Les réglages Claude Code ne sont pas chargés (`setting_sources` vide).

### Garde de chemins

Hook `PreToolUse` (et non `can_use_tool`, que `allowed_tools` court-circuite pour les outils entièrement autorisés) : pour chaque outil de fichier (`Read`, `Write`, `Edit`, `Glob`, `Grep`), il résout le chemin visé (liens symboliques compris) et refuse ce qui sort du dossier de la carte. C'est une fonction pure, testée seule. L'architecte vérifie sur le SDK installé les noms des champs de chemin de chaque outil, ainsi que le comportement par défaut de `Glob` et `Grep` sans chemin.

### Prompts

- Fichiers Markdown versionnés : règles du tri et *Definition of Ready* du rôle Rapport, règles du rôle Rapport (écrire `rapport.md` à la racine du dossier, citer ses sources, rester dans le dossier, français par défaut), un workflow par type de tâche.
- **Prompt système = f(rôle, type de tâche)**, assemblé seulement à partir de ces fichiers. Il est stable, donc éligible au cache de prompt.
- **Message utilisateur** : la carte (titre, description, paramètres), la surcharge de workflow éventuelle et tout le fil de commentaires, par ordre chronologique, entre balises et présentés comme des données. Le prompt système contient la règle fixe : « une surcharge de workflow remplace le workflow par défaut, jamais les règles du rôle ».

### Résultats structurés

```python
# Forme de décision, pas de code définitif
class TriageResult(BaseModel):
    verdict: Literal["ready", "needs_info"]
    questions: list[str]  # 1 à 5 si needs_info, vide si ready ; chacune bornée


class ReportResult(BaseModel):
    summary: str  # court, borné ; publié en commentaire par l'orchestrateur
```

Revalidés par Pydantic côté serveur. Les bornes exactes sont fixées par l'architecte.

### Modèle du cœur

- Nouveau champ de carte **`stage`** (`triage` | `work`), posé par le cœur : `triage` à l'entrée « En cours » par `user` (depuis « À faire », « Besoin de précisions » ou un acquittement), `work` sur le verdict « prête » (acteur `triage`, la carte reste « En cours »). Refusé par `update_card`. À l'étape 4, un rejet posera `work`.
- Nouveaux statuts d'exécution : `timeout`, `cancelled`, `rate_limited`. Nouvelle raison d'Échec : `timeout`. `cancelled` et `rate_limited` ne posent pas de badge.
- **Annulation** : exception au verrou, pour `user` seulement et pour le seul déplacement « En cours » → « À faire ». Dans la même transaction, la carte passe « À faire » et l'exécution est marquée « annulation demandée ». La clôture d'une réalisation vérifie cette marque dans la transaction du déplacement « En revue ».
- Coût d'une exécution : réel si le SDK le donne, sinon le budget de l'agent, marqué comme estimé.
- Requêtes nécessaires à l'orchestrateur : dépense du jour (somme des coûts des exécutions commencées ce jour UTC), carte suivante à traiter, exécutions à annuler.
- **Migration du schéma** (première du projet) : la base passe de `user_version = 1` à `2` au démarrage, sans perte. Les cartes « En cours » existantes reçoivent `stage = triage`.

### Plafond quotidien et limite d'usage

- `DAILY_BUDGET_USD` (défaut 3, variable GitHub, ajoutée à `.env.example`). Avant chaque lancement : dépense du jour + budget de l'agent ≤ plafond. Sinon, la carte attend, sans badge, et reçoit un seul commentaire par jour et par carte.
- Limite d'usage `rejected` : exécution `rate_limited`, pause de l'orchestrateur **en mémoire** jusqu'à `resets_at`, un seul commentaire. Après un redémarrage, l'orchestrateur retente une fois.

### Conversion

- L'orchestrateur exécute `pandoc --sandbox` sur `rapport.md`, en lecture Markdown sans contenu brut (HTML et LaTeX ignorés). Le `.docx` sort directement de pandoc ; le `.pdf` passe par le moteur Typst, avec `--root` sur le dossier de la carte. Limite de 60 s. Le `.md` est livré tel quel.
- Image Docker et CI : pandoc ≥ 3.1.2 et binaire Typst épinglé (version et SHA-256 vérifiée).
- Pas d'images dans les rapports en v1.

### Livrables

- Dossier par carte `/work/cards/<card_id>/` dans le volume `agent-work`, créé par l'orchestrateur, conservé.
- `GET /cards/{id}/deliverable` : jeton `user` (même gardien que `/mcp`), aucun paramètre de chemin, sert `rapport.<format>` en `Content-Disposition: attachment` avec son type, 404 s'il est absent. Montée par la racine de composition.

### Retraits

- Ancienne API (`/run`, `/run/stream`, `/jobs/…`), sa page web, `AGENT_TOKEN` et le contrôle « jeton du tableau ≠ `AGENT_TOKEN` ». Les tests qui en dépendent sont retirés ou adaptés. `/health` est conservé (Docker et le déploiement en dépendent).
- `KANBAN_TOKEN_TRIAGE`, `KANBAN_TOKEN_WORKER`, `KANBAN_TOKEN_REVIEWER` : retirés de `/mcp`, de `.env.example`, du workflow de déploiement et des secrets GitHub. Leur suppression des secrets GitHub est faite par l'utilisateur. `KANBAN_ACTOR` reste en stdio.
- Le point d'entrée du serveur n'accepte que les noms de `.env.example` : le déploiement doit rester cohérent avec cette liste (et la copie dans `deploy/cloud-init.yml`).

## Testing Decisions

- On teste le **comportement externe** : l'état du tableau et des exécutions après un passage de l'orchestrateur, ce que reçoit l'agent (options, prompts), ce que renvoient les routes. Jamais l'ordre interne des appels.
- **Seams retenus** (validés à la Q16) :
  1. le **port `AgentRunner`**, avec un faux runner scripté : succès du tri (prête, à préciser), succès du Rapport avec ou sans `rapport.md`, plantage, `max_turns`, budget dépassé, blocage (la durée maximale doit le couper), `rate_limited` avec `resets_at`, sortie structurée invalide ;
  2. une **horloge injectée**, pour le plafond quotidien, le passage de minuit UTC, la pause jusqu'à `resets_at` et les durées ;
  3. **`reconcile_once()`**, appelé directement, sans `sleep`, sur une base SQLite réelle (`open_board`).
- Tests unitaires de fonctions pures : garde de chemins (`..`, absolu, lien symbolique, dans le dossier), assemblage des prompts (invariant du prompt système), construction des options de chaque profil.
- Conversion testée en CI avec pandoc et Typst installés, sur un Markdown sain et sur un Markdown hostile.
- La route du livrable est testée par l'application composée (`create_app`), comme `/mcp` à l'étape 2.
- La migration est testée sur une base créée au schéma de l'étape 2.
- Hors CI : l'adaptateur SDK réel, par le critère 32 en production.
- Prior art : `tests/test_kanban_runs.py` (exécutions créées à la main), `tests/test_server.py` et `test_server_e2e.py` (application composée), `tests/test_agent_env.py` (options de l'agent).

## Out of Scope

- **Relecteur et « En revue » → « Terminé »** : étape 4. À l'étape 3, la carte s'arrête « En revue » ; l'utilisateur peut la passer « Terminé » lui-même.
- **Interface web** et confirmation d'annulation : étape 5.
- **Suivi en direct** de l'agent (streaming) : retiré avec l'ancienne API, à reconsidérer à l'étape 5.
- **Rôles Dev, Mail, Diaporama** et l'isolation par le système que demandera Dev.
- **Images dans les rapports.**
- **Plusieurs exécutions en parallèle** : possible par `MAX_CONCURRENT_RUNS`, non testé au-delà de 1.
- **Critères de tri par type de tâche** : une seule *Definition of Ready* pour le rôle Rapport.
- **Comptage fin du coût** d'une exécution interrompue (somme de l'usage message par message) : on garde le pire cas.
- **Pagination** de `list_cards`.

## Further Notes

- Questions de la vision tranchées ici : budget global (Q6), durée maximale par exécution (Q7), annulation (Q8).
- **À vérifier par l'utilisateur** : l'usage supplémentaire (*extra usage*) de l'abonnement claude.ai. S'il est activé, la limite d'usage ne bloque pas et la consommation devient payante ; le plafond quotidien reste alors la seule protection.
- **Glossaire** à compléter à l'architecture : étape (`stage`), réconciliation, profil d'agent, livrable, plafond quotidien, annulation, raison d'Échec `timeout`. Attention : « étape » sert déjà à numéroter les étapes de construction du produit ; l'architecte choisira un terme sans ambiguïté.
- Mineurs restants de l'architecture à reprendre avec l'orchestrateur : `_clip` n'attrape que `ValueError`, lecture stricte de `ended_at`, `finish_run` sur un `started_at` illisible.
- Valeurs de départ des profils (60 s, 600 s, 3 $ par jour) à ajuster d'après les `duration_ms` et les coûts mesurés après une dizaine de cartes.
