# 00: Types du tableau et squelettes des modules

Status: ready
Blocked by: None
Spec stories: 22, 23
Security boundary: no
Kind: prep

## What to build
Le paquet du Kanban existe, avec ses types et ses interfaces publiques, sans aucune règle encore implémentée : les littéraux du domaine (rôle, type de tâche, format, statut, acteur, raison d'Échec, type et statut d'exécution), les modèles de carte, de commentaire et d'exécution, les erreurs métier, et les squelettes du tableau, de l'adaptateur SQLite et de l'adaptateur MCP tels que décrits dans l'architecture (section « Interfaces »). Chaque opération du tableau reçoit l'acteur.

## Acceptance criteria
- [ ] Le paquet s'importe, et l'API existante démarre toujours (test de démarrage du socle vert)
- [ ] Les littéraux et les modèles correspondent exactement à l'architecture et au glossaire
- [ ] Chaque opération publique du tableau a sa signature finale et prend l'acteur en premier argument ; son corps n'implémente encore rien
- [ ] Les fichiers créés sont exactement ceux du bloc `factory-skeleton` de l'architecture
- [ ] `make check` est vert

## Seams under test
Aucun test de comportement : ticket de préparation des types, vérifié par mypy strict et par l'analyse des squelettes.

## Notes
Les tickets suivants remplissent ces squelettes ; aucune signature ne doit changer sans une note dans « Changements d'architecture » (F-009).
