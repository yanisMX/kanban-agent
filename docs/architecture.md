# Architecture du projet

Status: draft

Document court, lu au démarrage par chaque agent. Il décrit le système **tel qu'il est** ; l'intégrateur y reporte les changements de chaque fonctionnalité au merge.

## Vue d'ensemble
Ce que fait le système, pour qui, et ses grandes parties en quelques lignes.

## Modules
Chaque module, sa responsabilité et son interface publique.

## Invariants
Règles qui doivent toujours tenir (dépendances interdites, données jamais exposées…), et le contrôle qui vérifie chacune.

## Flux
Les chemins principaux d'une requête ou d'une commande à travers les modules.

## Données
Schémas, formats de fichiers, stockage et migrations.

## Sécurité
Actifs, points d'entrée, frontières de confiance et protections en place (skill security-threat-model).

## Tests
Niveaux de tests, seams utilisés et commande de contrôle.

## Décisions
Choix structurants et leur raison, avec un lien vers l'ADR quand il existe.

## Limites
Ce que le système ne fait pas encore, dettes connues et risques acceptés.

## Journal
Une ligne par fonctionnalité intégrée : date, fonctionnalité, changements d'architecture.
