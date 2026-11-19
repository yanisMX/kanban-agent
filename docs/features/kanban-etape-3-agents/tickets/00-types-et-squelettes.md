# 00: Types de l'orchestrateur et squelettes des modules

Status: ready
Blocked by: None
Spec stories: 29, 38
Security boundary: no
Kind: prep

## What to build
Les types de l'étape existent, sans règle encore implémentée (section « Interfaces » de l'architecture) :
- les ajouts du modèle du tableau, tous avec une valeur par défaut pour que le stockage actuel construise encore les modèles : phase de carte, nouveaux statuts d'exécution, raison d'Échec `timeout`, issue d'une exécution, budget, coût estimé et annulation demandée sur une exécution, vue de la file ;
- les erreurs `ActorNotAllowed` et `SchemaVersionError` ;
- le paquet de l'orchestrateur, avec ses ports (`AgentRunner`, `AgentRequest`, `AgentOutcome`, `CardFiles`, `DeliveryError`, horloge), ses résultats structurés (`TriageResult`, `ReportResult`, schéma JSON) et ses profils d'agent (`PROFILES`, `ServerLimits`, `load_limits`, `LimitsConfigError`) ;
- les squelettes des sept autres modules du paquet, tels que déclarés dans le bloc `factory-skeleton`.

## Acceptance criteria
- [ ] Les types s'importent et `make check` est vert, sans changement de comportement du tableau ni des six outils MCP
- [ ] Les deux profils portent les valeurs de la spec (modèle, outils, durée, tours, budget, budget de carte appliqué ou non)
- [ ] Les modèles de résultat refusent tout champ en trop et n'ont aucun champ de chemin
- [ ] Les tests existants passent sans modification

## Seams under test
Aucun nouveau : ticket de préparation. Les tests existants (`Board`, `create_server`, application composée) prouvent l'absence de régression.

## Notes
Les bornes des résultats et `load_limits` sont testées aux tickets 03 et 05 ; ici, seule la forme existe.
