# Étape 3 du Kanban : orchestrateur, tri et agent Rapport — décisions du questionnement

Notes de travail, prises au fil du questionnement du 2026-11-19. Elles servent de source à `spec.md`.

## Q1 — Déclenchement → B, réconciliation

Une boucle passe toutes les ~2 s et cherche les cartes « En cours », sans badge Échec et sans exécution `running` ; elle lance l'étape suivante. La base est la seule source de vérité (*level-triggered*, comme un contrôleur Kubernetes).

Pourquoi : rien ne se perd au redémarrage, la porte d'entrée du déplacement importe peu, et le verrou + l'index unique rendent un passage répété sans danger. Écarté : l'événement émis par `move_card` (perdu si le serveur tombe entre l'écriture et le lancement).

## Q2 — Où et combien → A, dans le processus, une exécution à la fois

Boucle et exécutions sont des tâches asyncio démarrées au lancement de l'application HTTP (cycle de vie de `create_app`). Le SDK lance le CLI `claude` en sous-processus : le serveur n'est pas bloqué. Uvicorn garde un seul worker. `MAX_CONCURRENT_RUNS=1` par défaut. La boucle ne tourne que dans l'application HTTP du serveur, jamais dans le serveur MCP stdio du Mac.

Pourquoi : un seul conteneur (vision), coût et mémoire prévisibles (limite 2 Go, incident des 9 $).

## Q3 — Isolation → A, moindre privilège dans le SDK

L'agent Rapport n'a pas `Bash`. Outils : `Read, Write, Edit, Glob, Grep, WebSearch, WebFetch`. Un garde de chemins refuse tout chemin qui, résolu (liens symboliques compris), sort du dossier de la carte.

Correction trouvée dans le SDK installé (0.2.183) : un outil listé en entier dans `allowed_tools` est approuvé sans appel à `can_use_tool`. Le garde est donc un **hook `PreToolUse`**, appelé pour chaque appel d'outil.

Risques acceptés : `WebFetch` peut faire sortir le contenu du dossier de la carte ; le rôle Dev (avec `Bash`) demandera une isolation par le système. Écartés : autre utilisateur Unix (le CLI garde le jeton), conteneur par exécution (accès au démon Docker = root).

## Q4 — Accès de l'agent au tableau → A, aucun

L'orchestrateur met la carte et son fil dans le prompt ; l'agent rend un résultat structuré ; l'orchestrateur écrit les commentaires et applique le déplacement en appelant `Board` directement, sous l'identité `triage` ou `worker`.

Pourquoi : aucune surface d'attaque sur le tableau, aucun jeton dans l'environnement de l'agent, pas de tours perdus, agent testable comme une fonction.

## Q5 — Contrat de résultat → sorties structurées revalidées

`output_format` (schéma JSON) du SDK, lu dans `ResultMessage.structured_output`, revalidé par Pydantic. Absent ou invalide → Échec `error`.

- Tri : `verdict` (`ready` | `needs_info`), `questions` (1 à 5 si `needs_info`, vide sinon, chacune bornée).
- Rapport : `summary` (court, borné), publié en commentaire.

L'agent ne renvoie aucun chemin : l'orchestrateur fixe `rapport.md`, vérifie sa présence, convertit, puis déplace la carte « En revue ». Fichier absent → Échec `error`.

## Q6 — Budget global → plafond quotidien de 3 $

`DAILY_BUDGET_USD=3` (variable GitHub). Avant chaque lancement : coût des exécutions du jour (UTC) + budget de l'agent à lancer ≤ plafond, sinon rien ne démarre. La carte attend sans badge, un seul commentaire « budget du jour atteint », reprise automatique le lendemain.

Contexte : la production utilise `CLAUDE_CODE_OAUTH_TOKEN` (abonnement). Le coût du SDK est un équivalent API, non facturé ; le risque principal est l'épuisement du quota partagé avec Claude Code sur le Mac. Le plafond sert de disjoncteur. Usage personnel seulement (à écrire dans les limites du README). À vérifier par l'utilisateur : l'usage supplémentaire (*extra usage*) de l'abonnement.

## Q7 — Durée maximale → par profil, raison `timeout`

Chaque profil d'agent porte `max_run_seconds`, `max_turns` et `max_budget_usd`, rangés dans le code (caractéristique de conception, pas réglage d'exploitation), plafonnés par `MAX_TURNS` et `MAX_BUDGET_USD` du serveur.

| Profil | `max_run_seconds` | `max_turns` | `max_budget_usd` |
|---|---|---|---|
| Tri (Haiku) | 60 | 3 | 0,05 |
| Rapport | 600 | 20 | 0,50 (la carte peut baisser) |
| Relecteur (étape 4) | ~120 pour un rapport, selon le rôle | — | — |

Dépassement : exécution annulée (le CLI est tué), statut et raison d'Échec `timeout` (remède : relancer, découper si ça se répète). Coût enregistré au pire cas (budget de l'agent), signalé « estimé ». Valeurs de départ à ajuster d'après les `duration_ms` mesurées.

Rappel de vocabulaire : l'orchestrateur est du code déterministe ; le tri (Haiku) est un agent parmi d'autres.

## Q8 — Annulation → B, retour « À faire » par `user`

Seul `user` peut déplacer « En cours » → « À faire » pendant une exécution. Dans la même transaction : carte « À faire » + exécution marquée « annulation demandée ». La boucle annule la tâche, clôture l'exécution `cancelled` au coût du pire cas, écrit le commentaire. Pas de badge. Six outils MCP inchangés.

- Sans sortir la carte d'« En cours », la boucle relancerait aussitôt un agent.
- Course : un agent qui finit entre la demande et le passage de la boucle ne doit pas faire passer la carte « En revue » (vérifié dans la même transaction que le déplacement).
- Alternance « À faire » / « En cours » : aucun état incohérent (le retour « En cours » est refusé tant que l'exécution annulée est `running`), coût borné par le plafond quotidien.
- Étape 4 : l'annulation ne remet pas le compteur de corrections à zéro.
- Proposition de l'utilisateur écartée : supprimer la carte à l'annulation (porte de suppression par MCP, perte du fil, des livrables et des coûts, alerte d'interface sans valeur côté serveur). L'étape 5 affichera une confirmation (confort) : « Arrêter l'agent en cours ? Le travail partiel est conservé. »

## Q9 — Limite d'usage → statut `rate_limited`, pause de la boucle

Le SDK signale le quota (`RateLimitEvent` : `status`, `rate_limit_type`, `resets_at` ; `AssistantMessage.error = "rate_limit"`). Sur `rejected` : exécution `rate_limited` (coût réel, sinon pire cas), carte « En cours » sans badge, boucle en pause **en mémoire** jusqu'à `resets_at`, un seul commentaire avec l'heure de reprise. Après un redémarrage, la boucle retente une fois.

## Q10 — Étape dans « En cours » → B, champ `stage`

| Déplacement | `stage` |
|---|---|
| `user` → « En cours » (depuis « À faire » ou « Besoin de précisions ») | `triage` |
| `user` acquitte un Échec vers « En cours » | `triage` |
| Le tri répond « prête » (acteur `triage`) | `work` |
| Le relecteur rejette (étape 4) | `work` |

Champ propre au cœur, refusé par `update_card`.

## Q11 — Profils → Sonnet 5.5 pour Rapport, Haiku 5.5 sans outil pour le tri

Rapport : `claude-sonnet-5-5`, réflexion adaptative si `depth = in_depth`, aucune si `summary`. Tri : `claude-haiku-5-5`, aucun outil.

## Q12 — Consignes et workflows → fichiers versionnés

Prompts en Markdown dans le dépôt : règles du tri (*Definition of Ready* commune au rôle Rapport), règles du rôle Rapport, un workflow par type de tâche. Un test vérifie que chaque type a son workflow. La surcharge de workflow remplace le workflow, jamais les règles du rôle. Rapports en français par défaut. Contenu des workflows rédigé par Claude, relu par l'utilisateur.

## Q12 bis — Le prompt système ne dépend que de (rôle, type de tâche)

Exigence de l'utilisateur. Le prompt système vient uniquement des fichiers versionnés. Surcharge de workflow, champs de la carte et commentaires (dont les questions du tri) vont dans le message utilisateur, entre balises, présentés comme des données. Test : prompt système identique pour un même (rôle, type), quels que soient carte, surcharge et commentaires. Limite assumée : la hiérarchie aide, la défense réelle reste l'absence d'outils dangereux.

## Q13 — Conversion → pandoc + Typst

`pandoc --sandbox`, Markdown sans contenu brut (HTML et LaTeX ignorés), Typst avec `--root` sur le dossier de la carte, limite de 60 s ; échec → Échec `error`. Pas d'images en v1. Binaire Typst épinglé (version + SHA-256) ; pandoc ≥ 3.1.2.

Pourquoi : l'entrée de la conversion est non fiable (*confused deputy*). LaTeX (`\input`) et WeasyPrint (pièces jointes, réseau) écartés.

## Q14 — Livrables → `/work/cards/<card_id>/` et `GET /cards/{id}/deliverable`

Dossier par carte dans le volume `agent-work`, conservé entre tentatives. Route protégée par le jeton `user`, sans chemin dans l'URL (nom fixé par l'orchestrateur), en pièce jointe avec le bon type. Réutilisée par l'interface de l'étape 5.

## Q15 — Ancienne API → retirée

`/run`, `/run/stream`, `/jobs/…`, l'ancienne page et `AGENT_TOKEN` disparaissent. Pourquoi : leur agent avec `Bash` contourne toutes les protections de l'étape. Perdus : le SSE en direct, les exercices 4 et 5.

## Q16 — Tests → trois seams

Port `AgentRunner` (faux runner scripté en test, adaptateur SDK en production, l'orchestrateur n'importe pas `claude_agent_sdk`), horloge injectée, `reconcile_once()`. Garde de chemins en tests unitaires. Pandoc et Typst en CI, avec un Markdown hostile. Test réel en production comme critère d'acceptation.

## Q17 — Jetons `triage`, `worker`, `reviewer` → retirés de HTTP

`/mcp` n'accepte plus que le jeton `user`. Les acteurs restent dans le cœur (identités des orchestrateurs) et en stdio (`KANBAN_ACTOR`). Pourquoi : un secret sans usage est un privilège que personne ne surveille.

## Défauts retenus sans question dédiée

- Le budget de la carte ne plafonne que l'agent Rapport ; le tri garde 0,05 $.
- Commentaire automatique d'échec : cause, tours, coût (« estimé » au pire cas), fichiers du dossier.
- Une seule *Definition of Ready* pour le rôle Rapport en v1.
