# Kanban agentique

Un tableau dont les cartes décrivent des demandes de travail, réalisées plus tard par des agents spécialisés ; ce glossaire fixe la langue du tableau, de ses règles et de ses exécutions.

## Tableau et cartes

**Tableau** :
L'ensemble des cartes, de leurs commentaires et de leurs exécutions, avec les règles qui les gouvernent.
_Avoid_ : board (en français), base, Kanban (pour le stockage)

**Carte** :
Une demande de travail unique, rattachée à un rôle, qui traverse les colonnes du tableau.
_Avoid_ : tâche, ticket, job

**Statut** :
La colonne où se trouve une carte : À faire, En cours, Besoin de précisions, En revue ou Terminé.
_Avoid_ : état (réservé à l'ensemble statut + badge + compteur), étape

**Colonne** :
Synonyme visuel du statut, employé côté interface.
_Avoid_ : liste, lane

**Rôle** :
Le profil de travail auquel une carte est confiée (Rapport aujourd'hui ; Dev, Mail, Diaporama plus tard), qui fixe ses paramètres et ses types de tâche.
_Avoid_ : catégorie, type (réservé au type de tâche)

**Type de tâche** :
La nature précise de la demande à l'intérieur d'un rôle, choisie dans une liste fermée (pour Rapport : `create_report`, `benchmark`, `market_study`, `case_study`).
_Avoid_ : catégorie, mode

**Paramètres** :
Les champs propres au rôle d'une carte (pour Rapport : type de tâche, sujet, objectif, public, profondeur, format de sortie).
_Avoid_ : options, métadonnées

**Workflow par défaut** :
La procédure associée à un type de tâche (étapes et structure du livrable).
_Avoid_ : process, recette

**Surcharge de workflow** :
Une consigne propre à une carte qui remplace son workflow par défaut.
_Avoid_ : workflow personnalisé, override (en français)

**Commentaire** :
Un message du fil d'une carte, dont l'auteur est un acteur ; le fil est la mémoire de la carte entre deux exécutions.
_Avoid_ : note, message

## Cycle de vie

**Déplacement** :
Le seul moyen de changer le statut d'une carte, soumis à la machine à états.
_Avoid_ : mise à jour du statut, transition libre

**Modification** :
Le changement des champs éditables d'une carte (titre, description, paramètres, surcharge de workflow, budget), sans jamais toucher au statut.
_Avoid_ : édition du statut

**Rejet** :
Un renvoi d'une carte de « En revue » vers « En cours » ; chaque rejet compte comme une correction.
_Avoid_ : refus (réservé aux demandes refusées par le tableau), retour

**Correction** :
Une reprise du travail après un rejet ; une carte en admet deux au plus avant l'Échec.
_Avoid_ : révision, itération

**Échec** :
Un badge posé sur une carte, avec une raison, qui bloque toute exécution automatique jusqu'à l'acquittement ; ce n'est pas une colonne.
_Avoid_ : colonne Échec, erreur, statut failed

**Raison d'Échec** :
La cause codifiée d'un Échec : `error`, `budget_exceeded`, `max_turns`, `timeout`, `too_many_rejections` ou `interrupted` ; `timeout` signale une exécution arrêtée pour avoir dépassé sa durée maximale.
_Avoid_ : message d'erreur, motif libre

**Acquittement** :
Le geste par lequel l'utilisateur replace une carte en Échec « À faire » ou « En cours », ce qui efface le badge et remet le compteur de corrections à zéro.
_Avoid_ : reset, relance

**Phase** :
Le moment où se trouve une carte « En cours » : le tri (la demande est jugée) ou la réalisation (le travail est fait) ; une carte hors « En cours » n'a pas de phase.
_Avoid_ : étape (réservé aux étapes de construction du produit), stage (en français), sous-statut

**Annulation** :
Le retour d'une carte « En cours » vers « À faire » par l'utilisateur pendant une exécution, qui arrête l'agent sans poser d'Échec et garde la carte, son fil et ses fichiers.
_Avoid_ : suppression, abandon, arrêt (trop vague)

**Refus** :
La réponse du tableau à une demande contraire à ses règles (valeur hors liste, déplacement interdit, carte verrouillée) ; rien n'est écrit.
_Avoid_ : rejet (réservé au relecteur), erreur

## Exécutions et acteurs

**Exécution** :
Un passage d'un agent sur une carte (tri, réalisation ou relecture), avec son statut, son coût et sa durée.
_Avoid_ : job, tâche, run (en français courant)

**Tri** :
L'exécution qui juge si une carte « En cours » est assez précise pour être réalisée : la carte est déclarée prête, ou renvoyée en « Besoin de précisions » avec des questions.
_Avoid_ : triage (en français courant), validation, qualification

**Réalisation** :
L'exécution qui produit le livrable d'une carte jugée prête.
_Avoid_ : travail (trop vague), exécution (désigne tout passage d'agent)

**Livrable** :
Le fichier rendu par une réalisation réussie, au format demandé par la carte, téléchargeable par l'utilisateur.
_Avoid_ : résultat (réservé au résultat structuré d'un agent), sortie, fichier produit

**Dossier de carte** :
L'espace de fichiers propre à une carte, conservé d'une exécution à l'autre ; aucun agent ne lit ni n'écrit en dehors.
_Avoid_ : dossier de tâche, workspace, job

**Profil d'agent** :
La configuration fixe d'un agent (modèle, outils, limites de tours, de budget et de durée), choisie selon la phase de la carte.
_Avoid_ : réglages, configuration (trop vague)

**Résultat structuré** :
La réponse d'un agent dans une forme fixée à l'avance (verdict et questions pour le tri, résumé pour la réalisation), revalidée avant d'agir sur le tableau.
_Avoid_ : réponse libre, sortie

**Plafond quotidien** :
La dépense maximale de toutes les exécutions d'un même jour UTC ; une exécution qui le dépasserait ne démarre pas, et la carte attend le lendemain sans Échec.
_Avoid_ : budget global, quota (réservé à la limite d'usage)

**Limite d'usage** :
La limite de consommation de l'abonnement Claude ; atteinte, elle suspend toute exécution jusqu'à l'heure de remise à zéro, sans Échec.
_Avoid_ : quota du jour, plafond (réservé au plafond quotidien), rate limit (en français)

**Réconciliation** :
Le passage répété de l'orchestrateur qui compare le tableau à ce qui devrait tourner et lance, annule ou clôture les exécutions en conséquence.
_Avoid_ : polling, boucle d'événements, déclencheur

**Verrou** :
L'état d'une carte qui a une exécution en cours : elle refuse tout déplacement et toute modification.
_Avoid_ : lock, carte bloquée

**Nettoyage** :
Le passage, au démarrage du serveur, de toute exécution restée en cours en échec, avec le badge Échec `interrupted` sur sa carte.
_Avoid_ : purge, reprise

**Acteur** :
L'identité au nom de laquelle une action est faite sur le tableau : `user`, `triage`, `worker` ou `reviewer` ; elle vient de la connexion, jamais d'un argument.
_Avoid_ : auteur (réservé au commentaire), utilisateur (réservé à l'acteur `user`)

**Jeton d'acteur** :
Le secret qu'un client présente pour être reconnu comme un acteur ; le jeton ne dit rien d'autre que l'identité. Seul l'utilisateur en a un : les autres acteurs sont ceux de l'orchestrateur, qui n'en ont pas besoin.
_Avoid_ : mot de passe, clé, jeton de l'API (le secret distinct qui protège l'API agent)

**Orchestrateur** :
Le code côté serveur, déterministe, qui ouvre et clôture les exécutions et applique les déplacements consécutifs au travail d'un agent ; il agit sous l'identité de l'acteur concerné (`triage` pour le tri, `worker` pour la réalisation). Ce n'est pas un agent.
_Avoid_ : agent, worker
