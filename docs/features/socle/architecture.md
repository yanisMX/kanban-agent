# Architecture : <fonctionnalité>

Status: draft
Spec : [spec.md](spec.md)

## Plan
Les étapes de construction et l'ordre des tickets.

## Interfaces
Modules créés ou modifiés, leurs signatures et les formes de données.

Types d'interface dont les tests ont besoin (classes de données, énumérations, alias) : ils sont créés par un ticket de préparation `Kind: prep`, mené par l'architecte avant le premier commit rouge, dans les fichiers déclarés ci-dessous.

Fichiers de squelette autorisés pour le test writer :

```factory-skeleton
src/<module>.py
```

## Seams
Les interfaces publiques par lesquelles passent les tests.

## Menaces
Modèle de menaces selon le skill security-threat-model : actifs, points d'entrée, frontières de confiance, menaces, protections et leurs tests. Les tickets qui franchissent une frontière portent `Security boundary: yes`.

## Changements d'architecture
Écarts entre ce plan et le code, notés par le software engineer à chaque ticket.

## Questions ouvertes
Décisions en attente, chacune avec une recommandation.
