# Spec : durcissement 5 (après l'étape 4)

Status: approved

## Problème
L'étape 4 est en production (`main` = `a1cd998`) : un juge relit le livrable, et les rapports contiennent des graphiques dessinés par le serveur. La review de sécurité finale (cycle 2, `docs/features/kanban-etape-4-relecteur/reviews/final-security-2.md`) est `clean`, mais elle laisse des défauts mineurs :
- le juge peut encore écrire une fausse ligne dans son commentaire avec un séparateur autre que `\r` ou `\n` ;
- toutes les notes de graphiques sont construites avant la coupe à 10 ;
- la limite de 10 pages du rendu ne repose que sur Typst, et un nom de page inattendu lève une erreur non prévue ;
- aucun rapport hostile ne passe par le rendu des pages, seulement par la conversion du livrable ;
- aucun test ne démarre le serveur sur une base où une relecture est restée en cours ;
- le `nonce` du dossier des graphiques n'est jamais vérifié ;
- l'image Docker peut installer une autre version de `fonttools` que celle des tests.

Deux tests de durée échouent quand la machine est chargée : `test_a_rendering_over_its_time_is_killed` (vu deux fois à l'étape 4) et `test_a_conversion_over_its_time_is_killed` (vu au durcissement 4). Un faux refus de l'usine coûte une tentative.

## Solution
Le commentaire du juge remplace par une espace tous les séparateurs de ligne reconnus par `str.splitlines`. La lecture des blocs de graphique s'arrête de construire des notes après la limite et compte seulement le reste. Le rendu garde en Python les `max_pages` premières pages, triées par numéro, et ignore un fichier au nom inattendu. Un rapport hostile passe aussi par le rendu des pages. Un test démarre le serveur sur une base avec une relecture en cours. `expand_charts` refuse un `nonce` qui n'a pas la forme attendue. `requirements.txt` porte la même contrainte `fonttools` que `pyproject.toml`, et un test le vérifie. Les deux tests de durée ne dépendent plus de la charge de la machine. La ligne d'omission accorde le pluriel.

## User stories
1. En tant qu'utilisateur, je veux que le commentaire `reviewer` garde une critique sur une seule ligne, quel que soit le séparateur de ligne écrit par le juge (`\v`, `\f`, `\x1c` à `\x1e`, `\x85`, U+2028, U+2029), pour qu'un juge détourné ne fabrique ni fausse critique numérotée ni faux en-tête.
2. En tant que propriétaire du serveur, je veux que la lecture d'un rapport plein de blocs de graphique ne construise pas plus de notes que la limite, pour que le temps et la mémoire de la relecture ne grandissent pas avec le nombre de blocs.
3. En tant que propriétaire du serveur, je veux que le rendu des pages garde au plus `max_pages` pages côté Python, dans l'ordre des numéros, pour que la limite ne dépende pas d'une seule option de Typst.
4. En tant que propriétaire du serveur, je veux qu'un fichier au nom inattendu dans le dossier temporaire des pages soit ignoré sans erreur, pour que la relecture ne plante pas sur un détail.
5. En tant que propriétaire du serveur, je veux qu'un rapport hostile (image de l'agent sous un nom planté, `data:`, URL locale, Typst brut) passe aussi par le rendu des pages dans les tests, pour que le filtre reste prouvé sur ce chemin si les deux chaînes de conversion divergent un jour.
6. En tant que propriétaire du serveur, je veux un test qui démarre le serveur (`create_app`) sur une base où une relecture est restée `running`, et qui voit la carte « En revue », le commentaire « Relecture interrompue » et aucun badge, pour que le redémarrage soit prouvé par l'entrée exposée (F-014).
7. En tant que propriétaire du serveur, je veux que `expand_charts` refuse un `nonce` qui n'est pas fait de 32 caractères hexadécimaux, pour qu'un futur appelant ne puisse pas glisser un chemin dans le nom du dossier des graphiques.
8. En tant que mainteneur, je veux que `requirements.txt` porte la contrainte `fonttools<4.69` de `pyproject.toml`, et qu'un test échoue si les deux divergent, pour que l'image Docker installe ce qui a été testé.
9. En tant que mainteneur, je veux que les tests de dépassement de durée (rendu des pages, conversion) ne dépendent pas de la charge de la machine, pour qu'une suite lancée en parallèle ne produise pas de faux refus.
10. En tant qu'utilisateur, je veux lire « … 1 autre bloc de graphique omis » au singulier, pour que le message soit correct.

## Critères d'acceptation
1. Chaque séparateur de la story 1 devient une espace dans le commentaire `reviewer` ; retirer un séparateur de la table rend un test rouge (F-016).
2. Pour un rapport de près de 2 Mo fait de blocs vides, `expand_charts` construit au plus `MAX_CHARTS` notes et donne le nombre des blocs restants ; la note d'omission du juge reste identique.
3. `render_pages` rend au plus `max_pages` images même si le dossier temporaire en contient plus, dans l'ordre des numéros.
4. Un fichier `page-x.png` ou `autre.png` dans le dossier temporaire est ignoré, sans exception.
5. Un rapport hostile passé par `LocalCardFiles.review_material` donne des pages qui ne contiennent aucune image plantée, et aucune connexion locale n'est reçue.
6. `create_app` démarré sur une base avec une exécution `review` restée `running` met la carte « En revue » avec « Relecture interrompue », sans badge.
7. `expand_charts` lève une erreur pour un `nonce` vide, trop court, non hexadécimal ou contenant `/` ou `..`.
8. `requirements.txt` contient `fonttools<4.69` ; un test compare les contraintes des deux fichiers.
9. Les deux tests de durée passent sous une charge parallèle (deux suites lancées en même temps) et prouvent toujours que le processus est tué.
10. La ligne d'omission dit « 1 autre bloc de graphique omis » pour 1 et « N autres blocs de graphique omis » au-delà.
11. Tous les tests existants passent.

## Hors périmètre
- La sauvegarde forcée de `/data/kanban.db` avant chaque déploiement (R15) : la sauvegarde de chaque nuit et la sauvegarde manuelle avant une fusion couvrent le risque ; changer le pipeline de déploiement mérite une décision à part.
- Les mineures restantes du durcissement 4 (classes glob `[.][.]`, IPv6 SIIT, liste blanche des attributs Lua, pare-feu de sortie du conteneur) : elles restent pour un ticket à part.
