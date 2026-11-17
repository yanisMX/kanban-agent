# 02: Créer, lister et consulter une carte, persistées en base

Status: in-progress
Blocked by: 01
Spec stories: 1, 2, 3, 4, 5, 6, 7, 21, 22, 23, 24, 33
Security boundary: yes
Kind: feature

## What to build
Premier chemin complet à travers le cœur et l'adaptateur SQLite : on crée une carte Rapport validée, on liste les cartes avec filtres par statut et par rôle, on consulte une carte et son fil de commentaires (vide à ce stade). La base est créée avec son schéma complet (cartes, commentaires, exécutions), en mode WAL pour une base fichier, et les cartes survivent à la fermeture et à la réouverture.

## Acceptance criteria
- [ ] Une carte Rapport valide est créée en « À faire », avec un compteur de corrections à 0 et sans badge Échec (critère 1)
- [ ] Un rôle, un type de tâche ou un format hors liste, un champ obligatoire manquant ou un texte trop long est refusé avec un message explicite, et rien n'est écrit (critère 2)
- [ ] Un budget égal à 0, négatif, infini ou `NaN` est refusé ; un budget absent reste absent (story 17, menace M10)
- [ ] La liste renvoie toutes les cartes, et filtre correctement par statut et par rôle ; un filtre hors liste est refusé (critère 3, menace M1)
- [ ] La consultation renvoie la carte avec ses commentaires ; un identifiant inconnu donne une erreur claire (critère 4)
- [ ] Un titre contenant une tentative d'injection SQL se relit à l'identique, et toutes les tables existent toujours (menace M1)
- [ ] Un acteur inconnu est refusé par le tableau (menace M3)
- [ ] Après fermeture et réouverture d'une base fichier, les cartes sont toujours là (critère 12)
- [ ] Une base fichier est en mode WAL et contient les tables `cards`, `comments` et `runs` (critères 13, 19)

## Seams under test
Le tableau ouvert sur une base en mémoire (une base neuve par test), et sur un fichier temporaire pour la persistance, le mode WAL et le schéma (seams 1 et 2 de l'architecture).

## Notes
Longueurs maximales et formes exactes : architecture, sections « Interfaces » et « Données ».
