# 04: orchestrateur : pause plafonnée à 24 h, annulation d'un orphelin sans relire la carte

Status: in-progress
Blocked by: None
Spec stories: 7, 8
Security boundary: no

## What to build
Après une exécution `rate_limited`, la reprise est `min(resets_at, maintenant + 24 h)`. L'annulation d'une exécution orpheline utilise l'identifiant de carte porté par l'exécution, sans relire la carte, pour qu'une erreur persistante sur cette carte ne fasse pas échouer chaque passage.

## Acceptance criteria
- [ ] Une reprise annoncée dans 3 jours est ramenée à 24 h ; une reprise annoncée dans 2 h reste à 2 h ; sans heure annoncée, le comportement actuel (15 min) est inchangé
- [ ] Quand la lecture de la carte d'un orphelin lève une erreur à chaque passage, l'annulation aboutit et `reconcile_once` ne lève pas d'exception
- [ ] Retirer le plafond, ou remettre la relecture de la carte, rend un test rouge (F-016)
- [ ] Tous les tests existants passent

## Seams under test
Seam : `Orchestrator.reconcile_once()` avec horloge, runner et tableau factices.

## Notes
Critères 7 et 8 de la spec.
