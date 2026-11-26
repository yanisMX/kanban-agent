# Étape 4 du Kanban : le relecteur — décisions du questionnement

Notes de travail, prises au fil du questionnement du 2026-11-21. Elles servent de source à `spec.md`.

## Q1 — Rôle du relecteur → A, juge en lecture seule, réalisateur qui corrige

Le relecteur est un **juge LLM** (*LLM as judge*) de la **qualité de présentation** du livrable : mise en page, style, structure, lisibilité, et graphiques ou images là où ils aideraient (rapport, étude de cas). Il ne modifie rien : il rend un verdict structuré et des critiques précises. Le **réalisateur**, relancé en agent neuf avec la critique dans le fil, fait les corrections. La boucle juge → corrections est plafonnée.

**L'humain seul passe la carte « Terminé ».** L'acteur `reviewer` perd ce droit (écart avec la story 26 de la vision, qui l'autorisait). « En revue » signifie désormais « prêt pour l'humain » : le peaufinage a lieu pendant que la carte est « En cours » (nouvelle étape `stage = review`, à confirmer). Le rejet humain (« En revue » → « En cours » avec un commentaire) existe déjà dans le cœur.

Pourquoi :
- un juge LLM est fiable pour repérer des défauts, pas pour valider à la place de l'humain (complaisance, préférence pour les textes longs, ignorance de l'intention réelle) ;
- moindre privilège : un juge manipulé ne peut ni clore une carte ni modifier le livrable ;
- chaque modification est faite par l'agent qui connaît le contenu ;
- schéma générateur/critique classique, explicable en entretien.

Écarté : B, un « metteur en forme » qui modifie lui-même le livrable (moins cher, mais il écrit sans que personne ne relise ce qu'il a changé).

Conséquences à trancher plus loin :
- le juge doit **voir** le rendu (pages du PDF en images), car un défaut de mise en page est invisible dans `rapport.md` ;
- les défauts déterministes (ex. tableau qui déborde) se corrigent dans le gabarit Typst, pas par le juge ;
- produire des graphiques demande une nouvelle capacité au réalisateur, qui n'a pas `Bash`.

## Q2 — Fin de la boucle → plafond de 2 passages, puis « En revue » quand même

Le juge rend « satisfait » ou « à corriger » avec ses critiques. Au plus **2 passages de correction** (donc 3 jugements). Au plafond, la carte passe « En revue » avec les critiques restantes du juge en commentaire. **Pas d'Échec** : le juge peaufine, il ne valide pas, et l'humain décide si le livrable est utilisable.

Pourquoi : le badge Échec reste réservé aux pannes réelles (plantage, budget, `max_turns`, timeout), c'est-à-dire « l'humain doit agir » ; une correction de présentation qui n'aboutit pas en deux essais n'aboutira probablement pas au troisième, et chaque passage coûte une exécution Sonnet plus un jugement sur images.

Compteurs : celui des passages du juge est distinct et remis à zéro à chaque renvoi humain. `too_many_rejections` est gardé pour les **rejets humains** (« En revue » → « En cours ») : au 3ᵉ, la demande elle-même est à revoir (remède « Clarifier la demande »).

## Q3 — Ce que voit le juge → le Markdown et le rendu Typst en images

| Format demandé | Entrée du juge |
|---|---|
| `pdf` | `rapport.md` + pages en PNG (rendu Typst) |
| `docx` | `rapport.md` + pages en PNG du rendu Typst, pris comme approximation |
| `md` | `rapport.md` seul (structure et lisibilité) |

Plus, toujours, la carte et l'intégralité de son fil (règle de la vision). Les PNG viennent de `typst compile --format png` sur le `.rapport.typ` déjà produit par la conversion : aucune nouvelle dépendance. Nombre de pages et résolution plafonnés (ordre de grandeur : 10 premières pages), pour borner les jetons d'un jugement.

Risque accepté : le rendu propre à Word (styles de police) n'est pas jugé. Écarté : LibreOffice dans l'image pour rendre le vrai `.docx` (~500 Mo, surface d'attaque en plus).

## Q4 — Graphiques → A, spécification de données rendue par l'orchestrateur

Le réalisateur écrit dans `rapport.md` un bloc `chart` (type : barres, courbe, camembert ; libellés ; séries), validé par Pydantic. L'orchestrateur le dessine avec matplotlib en PNG et l'insère avant la conversion. Le LLM décide **quoi** montrer, du code déterministe décide **comment** le dessiner. Une spécification invalide devient une erreur visible dans le rendu, que le juge fait corriger.

Pourquoi : aucune exécution de code par l'agent, rendu identique en pdf, docx et md, module testable sans LLM. Coût : matplotlib dans l'image (~50 Mo).

Écartés : B, graphiques natifs Typst (pdf seulement, code de l'agent compilé, paquets à embarquer) ; C, `Bash` + Python pour l'agent (exige l'isolation système prévue pour le rôle Dev).

**Images externes exclues** : l'agent ne peut pas les télécharger, un téléchargement côté serveur ouvrirait la SSRF, leurs droits sont incertains et une image peut porter une injection de prompt. Le juge peut suggérer un graphique, jamais une image externe.

## Q5 — Contrat de sortie du juge → A, verdict binaire et critiques actionnables

Sortie structurée (`output_format`), revalidée par Pydantic :
- `verdict` : `satisfied` | `needs_fixes` ;
- `critiques` : 1 à 5 si `needs_fixes`, vide si `satisfied` ; chacune donne l'endroit (page ou section), le problème et la correction attendue, avec des longueurs bornées.

Sortie absente, invalide ou incohérente → Échec `error`, comme pour le tri. La grille (mise en page, structure, lisibilité, pertinence des visuels) vit dans le prompt système du juge, fonction du rôle et du type de tâche.

Pourquoi : les notes chiffrées d'un juge LLM sont mal calibrées (tassement, variance d'un appel à l'autre), donc un seuil sur une note donne une décision instable ; la critique actionnable est ce dont le réalisateur a besoin.

Écarté : B, notes de 1 à 5 par critère et seuil dans le code.

Rappel (question de l'élève) : le juge n'est pas l'orchestrateur. L'orchestrateur, déterministe, appelle le juge comme une fonction et décide seul de la suite ; une injection dans le rapport peut au pire dégrader le peaufinage, jamais valider, boucler ni dépenser au-delà des plafonds.

## Q6 — Profil du juge → Sonnet, aucun outil

L'orchestrateur met tout dans le message : carte, fil, `rapport.md`, pages en PNG (blocs image, entrée en flux du SDK). Aucun outil : ni `Read`, ni `WebFetch`, ni disque ; une injection dans le rapport ne trouve rien à détourner. `max_turns` très bas, comme le tri.

Modèle : Sonnet. Le vrai coût du juge est celui des corrections qu'il déclenche (une exécution Sonnet du réalisateur chacune) : un juge moins fiable (Haiku) qui renvoie à tort coûte plus que l'écart de prix. Opus écarté : 3 à 5 fois plus cher pour un plafond de 3 $/jour. Le modèle reste un réglage, à revoir sur mesures.

## Q7 — Budget de la carte → A, par exécution (inchangé)

Le budget de la carte (`max_budget_usd`, défaut 0,50 $) plafonne chaque exécution du réalisateur, correction comprise, comme à l'étape 3. Le juge a un profil fixe dans le code, comme le tri (ordre de grandeur : 120 s, 3 tours, 0,15 $), à ajuster d'après les mesures.

Conséquence acceptée : une carte peut coûter jusqu'à 3 réalisations + 3 jugements (≈ 2 $ avec les défauts). Le plafond quotidien (3 $) reste le disjoncteur global.

Écarté : B, budget cumulé sur le cycle (réalisation + corrections + jugements), qui aurait sauté le peaufinage à court de budget et demandé un défaut relevé à 1,50 $.

## Q8 — Échec du juge → B, « En revue » quand même

Juge en plantage, sortie invalide, `timeout` ou budget dépassé : son exécution est clôturée avec son statut et son coût réels, la carte passe « En revue » avec un commentaire « relecture impossible : <cause> ». Pas de badge Échec : le livrable existe, déjà payé, et le juge ne conditionne pas la livraison.

Exceptions inchangées : l'annulation (retour « À faire ») l'emporte toujours ; `rate_limited` fait attendre la carte comme pour les autres agents.

Une **correction** du réalisateur qui échoue reste un Échec normal de la carte : le livrable à moitié modifié n'est plus fiable.

Écarté : A, Échec de la carte (l'acquittement relancerait tri, réalisation et jugement, tout repayé).

## Q9 — Critiques du juge → A, commentaires du fil

Un commentaire signé `reviewer` par jugement, composé par l'orchestrateur à partir de la sortie validée (critiques bornées, 5 au plus) : liste des critiques, ou « relecture : satisfaisant ». Le réalisateur relancé les reçoit par la règle de la vision (tout le fil transmis à chaque agent), et l'humain lit l'histoire complète de la carte.

Pourquoi : un seul canal pour la mémoire de la carte, visible et vérifiable (un renvoi abusif du juge se voit), cohérent après un renvoi humain ; le juge n'écrit jamais de texte libre dans le fil.

À mesurer : la croissance du fil et son poids dans le prompt ; pas de troncature inventée d'avance.

Écarté : B, critiques stockées dans `runs` et injectées à part (deuxième canal, à montrer séparément).

## Q10 — Machine à états → stage `review`, plafond et « Terminé » dans le cœur

```
En cours, stage=triage ──ready──▶ En cours, stage=work
En cours, stage=work ──delivered (worker)──▶ En cours, stage=review     (était « En revue »)
En cours, stage=review ──needs_fixes (reviewer), passages < 2──▶ stage=work, passages+1
En cours, stage=review ──satisfied, plafond atteint, ou juge en échec──▶ En revue
En revue ──user──▶ Terminé                                             (user seul)
En revue ──user──▶ En cours, stage=work, passages=0, rejets+1 (3ᵉ → Échec)
```

Le **cœur** applique le plafond de 2 passages (comme `_MAX_REJECTIONS`) : l'orchestrateur rapporte l'issue du juge, le cœur décide correction ou « En revue ». Le cœur sait aussi qu'une exécution `review` en échec mène « En revue » sans badge (Q8), qu'une exécution `work` en échec pose un Échec. Clôture, commentaire et déplacement dans une même transaction, comme à l'étape 3.

**« Terminé » réservé à `user` dans `move_card`.** Écart trouvé : `move_card` ne vérifie aujourd'hui que l'existence de l'acteur (`board.py:290`) ; en stdio, `KANBAN_ACTOR=worker` peut clore une carte, contre la story 26 de la vision. Test de refus par l'entrée exposée (F-014).

Pourquoi : une règle métier vit dans le cœur (hexagonal), testable sans LLM ni orchestrateur, vraie quelle que soit la porte d'entrée ; la validation humaine devient une garantie, pas une convention.

## Q11 — Graphiques en Markdown → C, rendus en tableau

En format `md`, un bloc `chart` est rendu en tableau Markdown des mêmes données, sans image. La route du livrable garde un seul fichier.

Pourquoi : le Markdown sert à lire, coller et versionner du texte ; une image `data:` le rend illisible en brut et n'est pas affichée partout (GitHub). Les données restent présentes ; l'agent les décrit une fois, le code choisit le rendu selon le format. Cohérent avec Q3 (en `md`, le juge ne voit que le Markdown).

Écartés : A, SVG intégré en `data:` ; B, archive `.zip` (type de réponse variable, archive à ouvrir).
