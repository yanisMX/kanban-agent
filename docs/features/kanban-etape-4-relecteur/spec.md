# Spec : Kanban agentique — étape 4 : le relecteur

Status: approved

> À l'étape 3, la réalisation dépose le livrable « En revue » tel que l'agent Rapport l'a écrit. Cette étape ajoute la **relecture** : un juge LLM (Sonnet, sans outil) regarde le rendu du livrable et renvoie des critiques de présentation ; le réalisateur fait au plus deux **retouches** ; la carte arrive ensuite « En revue », où **moi seul** la passe « Terminé ». Les rapports peuvent contenir des **graphiques**, décrits par l'agent et dessinés par le serveur. Source des choix : `decisions.md` (Q1 à Q11).

## Problem Statement

Le premier vrai rapport produit en production (carte 2, PDF) avait un bon contenu mais une présentation défaillante : un tableau de 20 lignes débordait de la page et devenait illisible, et une page restait presque blanche. Rien ne m'a prévenu avant que j'ouvre le PDF. D'où plusieurs problèmes :

- **Personne ne regarde le rendu.** L'agent écrit du Markdown, la conversion le met en page, et aucun maillon ne voit le résultat final avant moi.
- **Un rapport chiffré reste du texte.** L'agent n'a pas `Bash`, par choix de sécurité : il ne peut tracer aucun graphique, même quand des données en appellent un.
- **La validation n'est pas garantie.** La vision prévoyait qu'un relecteur LLM puisse passer une carte « Terminé ». Or un juge LLM est complaisant et ignore mon intention : il ne doit pas valider à ma place. Et le cœur, aujourd'hui, ne vérifie même pas qui passe une carte « Terminé ».

## Solution

- Quand la réalisation livre, la carte reste « En cours » en phase de **relecture**. L'orchestrateur lance le **juge** : il reçoit la carte, son fil, `rapport.md` et, pour un livrable PDF ou Word, les premières pages du rendu en images.
- Le juge rend un **verdict** : satisfaisant, ou à retoucher avec 1 à 5 critiques précises (endroit, problème, correction attendue). L'orchestrateur publie ces critiques en commentaire signé `reviewer`.
- À retoucher : un réalisateur neuf repart du dossier de la carte et du fil, critiques comprises, et réécrit `rapport.md`. Au plus **2 retouches** par cycle.
- La carte passe « En revue » quand le juge est satisfait, quand le plafond de retouches est atteint (avec les critiques restantes en commentaire) ou quand le juge lui-même échoue (avec un commentaire « relecture impossible »). Aucun de ces cas ne pose d'Échec.
- **Je suis le seul à passer une carte « Terminé »**, et le cœur le garantit. Mon renvoi « En revue » → « En cours » reste un **rejet**, qui ouvre un nouveau cycle de réalisation et de relecture.
- L'agent peut écrire des **blocs de graphique** dans `rapport.md` : des données décrites (barres, courbe, camembert), validées puis dessinées par le serveur, en image dans un PDF ou un Word, en tableau dans un Markdown.

## User Stories

### Relecture

1. En tant qu'utilisateur, je veux qu'un livrable soit relu par un juge avant d'arriver « En revue », afin de ne recevoir que des résultats dont la présentation a été contrôlée.
2. En tant qu'utilisateur, je veux que le juge évalue la présentation (mise en page, structure, lisibilité, pertinence des visuels) et non qu'il refasse le travail, afin que chaque agent ait une seule responsabilité.
3. En tant qu'utilisateur, je veux que le juge voie le rendu réel d'un livrable PDF ou Word, et pas seulement le Markdown, afin qu'un débordement ou une page blanche soient repérés.
4. En tant qu'utilisateur, je veux que, pour un livrable Word, le juge regarde le rendu PDF du même rapport, afin de ne pas ajouter LibreOffice à l'image du serveur.
5. En tant qu'utilisateur, je veux que, pour un livrable Markdown, le juge ne lise que le Markdown, afin qu'il ne réclame pas une mise en page que ce format n'a pas.
6. En tant qu'utilisateur, je veux que le juge reçoive la carte et tout son fil de commentaires, afin qu'il juge selon ma demande et mes précisions.
7. En tant qu'utilisateur, je veux que le nombre de pages et la résolution des images envoyées au juge soient plafonnés, afin qu'un long rapport ne fasse pas exploser le coût d'un jugement.
8. En tant qu'utilisateur, je veux que le juge rende un verdict « satisfaisant » ou « à retoucher » avec 1 à 5 critiques précises, et non des notes chiffrées, afin que la décision soit stable et que la critique soit directement utilisable.
9. En tant qu'utilisateur, je veux que chaque critique dise où se trouve le problème, en quoi il consiste et quelle correction est attendue, afin que la retouche soit ciblée.
10. En tant qu'utilisateur, je veux qu'un verdict incohérent (à retoucher sans critique, satisfaisant avec critiques) soit traité comme une sortie invalide, afin que l'orchestrateur n'agisse jamais sur une réponse ambiguë.
11. En tant qu'utilisateur, je veux que le juge n'ait aucun outil, afin qu'une injection cachée dans le rapport ne trouve rien à détourner.
12. En tant qu'utilisateur, je veux que le juge soit Sonnet, avec un profil fixe (durée, tours, budget) dans le code, afin que son coût soit prévisible.
13. En tant qu'utilisateur, je veux que le prompt système du juge ne dépende que du rôle et du type de tâche, afin que rien de ce que contient une carte n'y entre.

### Retouches

14. En tant qu'utilisateur, je veux que les critiques du juge soient publiées en commentaire signé `reviewer`, afin de lire toute l'histoire de la carte et de repérer un juge qui renvoie à tort.
15. En tant qu'utilisateur, je veux que ce commentaire soit composé par l'orchestrateur à partir du résultat validé, afin que le juge n'écrive jamais de texte libre dans le fil.
16. En tant qu'utilisateur, je veux qu'une relecture satisfaisante soit aussi notée dans le fil, afin de savoir que le livrable a été relu.
17. En tant qu'utilisateur, je veux qu'un verdict « à retoucher » relance un réalisateur neuf avec le dossier de la carte et le fil, critiques comprises, afin qu'il corrige en connaissant le problème.
18. En tant qu'utilisateur, je veux qu'une retouche réécrive `rapport.md` et que le livrable soit reconverti, afin que le juge suivant voie la nouvelle version.
19. En tant qu'utilisateur, je veux au plus 2 retouches par cycle, afin que le peaufinage ne coûte pas plus de 3 réalisations et 3 jugements.
20. En tant qu'utilisateur, je veux qu'au plafond de retouches la carte passe « En revue » avec les critiques restantes, sans Échec, afin de recevoir un livrable utilisable plutôt qu'une carte bloquée.
21. En tant qu'utilisateur, je veux que le plafond de retouches soit appliqué par le cœur, afin qu'il soit vrai quelle que soit la porte d'entrée et testable sans LLM.
22. En tant qu'utilisateur, je veux que le compteur de retouches soit distinct de celui des rejets et remis à zéro à chacun de mes rejets, afin que chaque cycle ait droit à son peaufinage.
23. En tant qu'utilisateur, je veux que le budget de la carte plafonne chaque réalisation, retouche comprise, comme à l'étape 3, afin que la règle du budget reste la même.

### Échecs, annulation et limites

24. En tant qu'utilisateur, je veux qu'un juge qui plante, rend une sortie invalide, dépasse sa durée, ses tours ou son budget fasse passer la carte « En revue » avec un commentaire « relecture impossible : <cause> », sans Échec, afin qu'une panne du juge ne bloque pas un livrable déjà payé.
25. En tant qu'utilisateur, je veux que l'exécution du juge garde son statut et son coût réels même quand elle échoue, afin que le suivi de la dépense reste juste.
26. En tant qu'utilisateur, je veux qu'une retouche qui échoue pose un Échec normal, afin de ne pas recevoir un livrable à moitié modifié.
27. En tant qu'utilisateur, je veux pouvoir annuler pendant une relecture en remettant la carte « À faire », comme pendant le tri ou la réalisation, afin de garder la main.
28. En tant qu'utilisateur, je veux qu'un juge qui finit au moment où j'annule ne déplace pas la carte, afin que mon annulation l'emporte toujours.
29. En tant qu'utilisateur, je veux qu'une relecture interrompue par un redémarrage fasse passer la carte « En revue » avec un commentaire « relecture interrompue », sans badge `interrupted`, afin de traiter ce cas comme un échec du juge.
30. En tant qu'utilisateur, je veux que le plafond quotidien soit vérifié avant chaque relecture et chaque retouche, afin que le peaufinage ne dépasse pas la dépense du jour.
31. En tant qu'utilisateur, je veux qu'une limite d'usage atteinte pendant une relecture fasse attendre la carte puis reprendre la relecture, comme pour les autres agents, afin qu'un quota vide ne soit pas pris pour une panne.

### Validation humaine

32. En tant qu'utilisateur, je veux être le seul acteur à pouvoir passer une carte « Terminé », par toutes les entrées (HTTP, stdio, orchestrateur), afin qu'aucun agent ne valide un travail.
33. En tant qu'utilisateur, je veux que « En revue » signifie « prêt pour moi », afin que la colonne ne contienne que des livrables relus ou dont la relecture a été tentée.
34. En tant qu'utilisateur, je veux que mon rejet (« En revue » → « En cours », avec mon commentaire) relance la réalisation puis la relecture, afin que ma critique passe elle aussi par le peaufinage.
35. En tant qu'utilisateur, je veux qu'au 3ᵉ rejet de ma part la carte passe en Échec `too_many_rejections`, comme aujourd'hui, afin qu'une demande mal posée soit signalée.

### Graphiques

36. En tant qu'utilisateur, je veux que l'agent Rapport puisse décrire un graphique (barres, courbe, camembert) par ses données dans `rapport.md`, afin qu'un rapport chiffré soit lisible d'un coup d'œil.
37. En tant qu'utilisateur, je veux que le graphique soit dessiné par le serveur et non par l'agent, afin que l'agent n'exécute jamais de code.
38. En tant qu'utilisateur, je veux qu'un graphique apparaisse en image dans un livrable PDF ou Word, et en tableau des mêmes données dans un livrable Markdown, afin que chaque format reste lisible et tienne en un seul fichier.
39. En tant qu'utilisateur, je veux qu'une description de graphique invalide ou hors bornes produise une erreur visible à son emplacement dans le rendu, et non un Échec, afin que le juge la fasse corriger.
40. En tant qu'utilisateur, je veux que les descriptions de graphique soient bornées (types, séries, points, longueur des libellés, nombre de graphiques), afin qu'un rapport ne puisse pas épuiser le serveur.
41. En tant qu'utilisateur, je veux que seules les images dessinées par le serveur entrent dans un livrable, et que toute image écrite par l'agent (lien, fichier déposé dans le dossier) reste retirée, afin de garder la protection de l'étape 3.
42. En tant qu'utilisateur, je veux qu'aucune image externe (web) ne soit téléchargée ni insérée, afin d'éviter la SSRF, les droits incertains et les injections cachées dans une image.
43. En tant qu'utilisateur, je veux que le prompt du rôle Rapport décrive la syntaxe des graphiques et dise qu'une retouche réécrit `rapport.md` en entier, afin que l'agent ne perde pas de tours à le deviner.

### Production et présentation

44. En tant qu'utilisateur, je veux qu'une vraie carte Rapport en PDF, avec des données chiffrées, produise en production au moins un graphique, au moins un commentaire du juge, arrive « En revue », puis que je la passe « Terminé », afin de vérifier la chaîne de bout en bout.
45. En tant que recruteur, je veux lire dans la documentation pourquoi le juge n'est ni l'orchestrateur ni le valideur final, afin de comprendre le partage entre code déterministe et jugement délégué au LLM.

## Acceptance Criteria

1. Une réalisation réussie laisse la carte « En cours » en phase de relecture, puis l'orchestrateur lance un jugement ; la carte n'arrive pas « En revue » directement (stories 1, 33).
2. Pour un livrable PDF ou Word, le jugement reçoit `rapport.md` et des images des pages du rendu Typst, au plus le nombre de pages plafonné ; pour un livrable Markdown, il ne reçoit aucune image (stories 3, 4, 5, 7).
3. Le jugement reçoit la carte et tout son fil, et son prompt système est identique pour deux cartes de même rôle et type au contenu différent (stories 6, 13).
4. Le profil du juge est Sonnet, sans aucun outil, sans serveur MCP ni réglages chargés, avec une durée, des tours et un budget fixés dans le code (stories 11, 12).
5. Un résultat du juge absent, invalide ou incohérent (`needs_fixes` sans critique, `satisfied` avec critiques, plus de 5 critiques, critique hors bornes) est traité comme un échec du juge (stories 8, 9, 10).
6. Chaque jugement réussi ajoute au fil un commentaire signé `reviewer`, composé par l'orchestrateur : les critiques numérotées, ou une mention « relecture satisfaisante » (stories 14, 15, 16).
7. Un verdict `needs_fixes` avec moins de 2 retouches dans le cycle repasse la carte en phase de réalisation, incrémente le compteur de retouches et lance une réalisation neuve, qui reçoit le fil avec les critiques (stories 17, 21).
8. Une retouche réussie réécrit le livrable, puis un nouveau jugement porte sur le nouveau rendu (story 18).
9. Un verdict `satisfied` fait passer la carte « En revue » ; un verdict `needs_fixes` après 2 retouches la fait passer « En revue » avec les critiques en commentaire ; aucun des deux ne pose d'Échec (stories 19, 20).
10. Un rejet de l'utilisateur remet le compteur de retouches à 0, incrémente le compteur de rejets et relance réalisation puis relecture ; le 3ᵉ rejet pose l'Échec `too_many_rejections` (stories 22, 34, 35).
11. Le budget de la carte plafonne chaque réalisation et chaque retouche ; le juge garde son budget fixe (story 23).
12. Un juge qui plante, rend une sortie invalide, dépasse sa durée, ses tours ou son budget clôt son exécution avec son statut et son coût, et fait passer la carte « En revue » sans badge, avec un commentaire « relecture impossible » qui donne la cause (stories 24, 25).
13. Une retouche qui échoue pose l'Échec de la raison correspondante, comme une réalisation de l'étape 3 (story 26).
14. Un retour « À faire » par `user` pendant une relecture annule le jugement ; un juge qui finit après la demande d'annulation ne déplace pas la carte et n'ajoute pas de critique (stories 27, 28).
15. Au démarrage, une relecture restée en cours est clôturée en échec et sa carte passe « En revue » avec un commentaire « relecture interrompue », sans badge (story 29).
16. Une relecture ou une retouche qui dépasserait le plafond quotidien ne démarre pas, comme les autres exécutions (story 30).
17. Une limite d'usage atteinte pendant une relecture met l'orchestrateur en pause ; à la reprise, la carte est rejugée, sans Échec (story 31).
18. Un déplacement vers « Terminé » par un acteur autre que `user` est refusé par le cœur, que la demande arrive par stdio (`KANBAN_ACTOR`) ou par un appel direct ; par HTTP, seul le jeton `user` est accepté (story 32).
19. Un bloc de graphique valide apparaît en image dans un livrable PDF et dans un livrable Word, et en tableau Markdown des mêmes données dans un livrable Markdown (stories 36, 37, 38).
20. Un bloc de graphique invalide ou hors bornes est remplacé par un message d'erreur visible à son emplacement ; la conversion réussit et ne pose aucun Échec (stories 39, 40).
21. Un lien d'image écrit par l'agent, y compris vers un fichier qu'il a déposé sous le nom d'un graphique, n'apparaît pas dans le livrable ; seules les images dessinées par le serveur pour cette conversion y entrent (stories 41, 42).
22. Le rendu d'un graphique n'exécute aucun code fourni par l'agent et n'accède pas au réseau (stories 37, 42).
23. Le prompt du rôle Rapport décrit la syntaxe des graphiques et la règle de réécriture complète ; le prompt du juge décrit sa grille et l'interdiction de juger le contenu à la place de la présentation (stories 2, 43).
24. La base existante migre au nouveau schéma au démarrage, sans perte : les cartes et exécutions de l'étape 3 restent lisibles, les compteurs de retouches valent 0 (stories 21, 22).
25. La documentation (architecture, glossaire, story 26 de la vision) décrit la relecture, la retouche, la phase de relecture et la règle « Terminé = `user` seul » (story 45).
26. En production, une vraie carte Rapport en PDF avec des données chiffrées produit au moins un graphique et au moins un commentaire `reviewer`, arrive « En revue » et se passe « Terminé » par l'utilisateur (story 44).

## Implementation Decisions

### Modèle du cœur

- **Phase** (`stage`) : nouvelle valeur `review`. Valeurs : `triage` | `work` | `review`.
- **Compteur de retouches** sur la carte, distinct de `revision_count` (rejets humains). Remis à 0 à chaque entrée en réalisation par l'utilisateur (rejet, acquittement, entrée depuis « À faire » ou « Besoin de précisions »).
- **Issues d'exécution** :
  - `delivered` (acteur `worker`, exécution `work`) : la carte **reste** « En cours », phase `review` (au lieu de passer « En revue »).
  - nouvelles issues `satisfied` et `needs_fixes`, acteur `reviewer`, exécution de type `review` :
    - `satisfied` → « En revue », phase vide ;
    - `needs_fixes` et retouches < 2 → phase `work`, retouches + 1 ;
    - `needs_fixes` et retouches = 2 → « En revue », phase vide.
  - Commentaire obligatoire pour `needs_fixes`, écrit dans la même transaction.
- **Échec d'une exécution `review`** (`failed`, `budget_exceeded`, `max_turns`, `timeout`, ou sortie invalide) : la carte passe « En revue » sans badge, avec un commentaire de cause, dans la transaction de clôture. Une exécution `work` en échec garde le comportement de l'étape 3 (badge).
- **Nettoyage au démarrage** : une exécution `review` restée en cours est clôturée en échec, la carte passe « En revue » sans badge `interrupted`, avec le commentaire « relecture interrompue ».
- **Annulation** : la règle de l'étape 3 s'applique à la phase `review` ; la clôture d'un jugement vérifie la marque d'annulation dans la transaction du déplacement.
- **« Terminé » réservé à `user`** dans `move_card`, nouvelle permission par acteur.
- **Migration** du schéma (`user_version` 2 → 3) : colonne du compteur de retouches, à 0 pour les cartes existantes.

Machine à états (forme de décision) :

```
En cours, triage ──ready (triage)──▶ En cours, work
En cours, work ──delivered (worker)──▶ En cours, review
En cours, review ──needs_fixes (reviewer), retouches < 2──▶ En cours, work, retouches + 1
En cours, review ──satisfied | needs_fixes au plafond | échec du juge──▶ En revue
En revue ──user seul──▶ Terminé
En revue ──user──▶ En cours, work, retouches = 0, rejets + 1 (3ᵉ → Échec too_many_rejections)
```

### Orchestrateur

- La réconciliation lance l'agent de la phase : `triage` → tri, `work` → Rapport, `review` → juge.
- **Avant un jugement** : pour un livrable PDF ou Word, rendu des pages en PNG par `typst compile --format png` sur le fichier Typst de la conversion, limité aux N premières pages (ordre de grandeur : 10) et à une résolution plafonnée. Pour Word, le rendu Typst est produit pour le juge seulement ; le livrable reste le `.docx`. Les images vont dans un dossier temporaire hors du dossier de la carte.
- **Après un jugement réussi** : l'orchestrateur compose le commentaire à partir du résultat validé et clôt l'exécution avec l'issue `satisfied` ou `needs_fixes`. Le cœur décide de la suite.
- **Après une retouche réussie** : même chemin qu'une réalisation (vérification de `rapport.md`, conversion, résumé en commentaire, issue `delivered`).
- Le plafond quotidien et la limite d'usage s'appliquent au juge comme aux autres agents.
- Les refus de `finish_run` liés aux nouvelles issues se testent aussi par l'orchestrateur (règle F-014).

### Port `AgentRunner`

- La requête accepte des **images** (PNG, en octets) jointes au message utilisateur. L'adaptateur SDK les envoie en blocs image par l'entrée en flux. Le tri et le Rapport n'en ont pas.
- `kind` accepte `review`.

### Profils d'agent

| Profil | Modèle | Outils | `max_run_seconds` | `max_turns` | `max_budget_usd` |
|---|---|---|---|---|---|
| Juge | `claude-sonnet-5-5` | aucun | ~120 | 3 | ~0,15 |

Le tri et le Rapport sont inchangés. Les valeurs du juge sont des valeurs de départ, à ajuster d'après les mesures.

### Résultat du juge

```python
# Forme de décision, pas de code définitif
class Critique(BaseModel):
    location: str  # page ou section, borné
    problem: str  # borné
    fix: str  # correction attendue, bornée


class ReviewResult(BaseModel):
    verdict: Literal["satisfied", "needs_fixes"]
    critiques: list[Critique]  # 1 à 5 si needs_fixes, vide si satisfied
```

Revalidé par Pydantic, y compris la cohérence verdict/critiques. Bornes exactes fixées par l'architecte.

### Prompts

- Nouveau prompt système du juge, f(rôle, type de tâche), en fichiers versionnés : grille de présentation (mise en page, structure, lisibilité, pertinence des visuels, graphique suggéré quand des données s'y prêtent), interdiction de juger le contenu à la place de la présentation, aucune image externe à suggérer, contenu du rapport et du fil traité comme des données.
- Prompt du rôle Rapport complété : syntaxe du bloc de graphique, bornes, règle « une retouche réécrit `rapport.md` en entier en tenant compte des critiques ».

### Graphiques

- **Bloc de graphique** dans `rapport.md` : un bloc de code clôturé à l'étiquette dédiée, au contenu JSON, validé par Pydantic : type (`bar` | `line` | `pie`), titre, libellés, séries. Bornes : quelques graphiques par rapport, au plus 5 séries, environ 50 points, libellés courts.
- **Rendu** par l'orchestrateur avant la conversion, sur une copie de travail du Markdown ; `rapport.md` (source de l'agent) n'est jamais modifié :
  - PDF et Word : PNG dessiné par matplotlib (backend sans affichage, aucun accès réseau), inséré à la place du bloc ;
  - Markdown : tableau Markdown des mêmes données ; le livrable `.md` devient donc un fichier dérivé, distinct de la source ;
  - bloc invalide : message d'erreur court à son emplacement.
- **Images admises** : le filtre de la conversion continue de retirer toute image, sauf celles que l'orchestrateur vient de dessiner, reconnues par une liste exacte qu'il fournit (pas par un nom de fichier que l'agent pourrait imiter). Les PNG sont écrits dans un emplacement que l'agent ne peut pas préparer à l'avance.
- **À vérifier par l'architecte** : `pandoc --sandbox` ne lit que les fichiers de sa ligne de commande ; il faut trouver comment embarquer les PNG des graphiques dans un `.docx` sans lever le bac à sable pour le reste (passage explicite des fichiers, ou insertion par le filtre Lua).
- Image Docker et CI : matplotlib épinglé.

### Documentation

- `docs/architecture.md` : phase de relecture, juge, graphiques.
- `GLOSSARY.md` : **Relecture** (exécution du juge), **Retouche** (réalisation relancée sur les critiques d'une relecture, distincte de la *correction* qui suit un rejet), **Juge**, **Bloc de graphique**, phase `review`, « Terminé » réservé à l'utilisateur.
- Vision : story 26 et critère 4 mis à jour (« seul l'utilisateur passe Terminé ; le relecteur peaufine »).

## Testing Decisions

- On teste le **comportement externe** : l'état du tableau, des exécutions et du fil après un passage de l'orchestrateur, ce que reçoit le juge (prompt, images, absence d'outils), le contenu des livrables. Jamais l'ordre interne des appels.
- **Seams retenus** (les mêmes qu'à l'étape 3, aucun nouveau) :
  1. le **port `AgentRunner`**, avec le faux runner scripté étendu au juge : `satisfied`, `needs_fixes` avec critiques, sortie incohérente, plantage, `max_turns`, budget dépassé, blocage (durée maximale), `rate_limited`, annulation pendant le jugement ;
  2. l'**horloge injectée** ;
  3. **`reconcile_once()`** appelé directement sur une base SQLite réelle (`open_board`), pour les cycles complets : livraison → jugement → retouche → jugement → « En revue », plafond de 2 retouches, rejet humain puis nouveau cycle.
- **Cœur** : nouvelles issues, plafond de retouches, échec d'une exécution `review`, nettoyage, « Terminé » réservé à `user`, testés par `Board` et par l'entrée exposée (stdio MCP) pour les refus (F-014).
- **Fonctions pures** : validation et rendu des blocs de graphique (valide, invalide, hors bornes, tableau Markdown), composition du commentaire du juge, sélection des images admises par le filtre.
- **Conversion** en CI avec pandoc, Typst et matplotlib installés : un rapport avec graphique en PDF et en Word (image présente), en Markdown (tableau présent), un rapport hostile (lien d'image écrit par l'agent, faux fichier de graphique déposé dans le dossier) dont aucune image n'entre ; export PNG des pages plafonné.
- **Migration** testée sur une base créée au schéma de l'étape 3.
- Hors CI : l'adaptateur SDK réel avec images, par le critère 26 en production.
- Prior art : `tests/test_orchestrator_cycle.py` et `tests/orchestrator_fakes.py` (cycles et faux runner), `tests/test_kanban_outcomes.py` et `tests/test_kanban_stage.py` (issues et phases), `tests/test_conversion.py` (conversion réelle, Markdown hostile), `tests/test_kanban_migration.py`, `tests/test_kanban_cancel.py`.

## Out of Scope

- **Rendu Word réel** pour le juge (LibreOffice) : le juge regarde le rendu Typst.
- **Images externes** et images fournies par l'agent.
- **Graphiques hors des 3 types** (nuage de points, cartes, diagrammes) et graphiques natifs Typst.
- **Budget cumulé par carte** sur un cycle : le budget reste par exécution (Q7).
- **Verdict « à préciser »** du juge vers « Besoin de précisions » : le tri juge la demande, le juge le livrable.
- **Troncature du fil** transmis aux agents : à mesurer d'abord.
- **Interface web** : étape 5.
- **Rôles Dev, Mail, Diaporama.**

## Further Notes

- **Dépendance** : `feature/durcissement-4`, en cours dans une autre session, touche la conversion (gabarit Typst, tableau qui déborde) et les prompts. Elle doit être fusionnée dans `main` avant de lancer `/factory-run` sur cette étape, et cette branche rebasée dessus.
- Écart avec la vision : la story 26 autorisait le relecteur à passer « Terminé » ; c'est désormais l'utilisateur seul.
- Coût au pire d'une carte avec les défauts : 3 réalisations à 0,50 $ et 3 jugements à ~0,15 $, soit ≈ 2 $ ; le plafond quotidien (3 $) reste le disjoncteur.
- Valeurs de départ (pages envoyées, résolution, profil du juge, bornes des graphiques) à ajuster d'après les mesures des premières cartes.
- Le juge n'est pas l'orchestrateur : il est appelé comme une fonction par du code déterministe qui décide seul de la suite. Une injection dans le rapport peut au pire dégrader le peaufinage, jamais valider, boucler ni dépenser au-delà des plafonds.
