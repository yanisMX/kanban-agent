# 10: Orchestrateur : les garde-fous du juge

Status: in-progress
Blocked by: 09
Spec stories: 24, 25, 27, 28, 29, 30, 31
Security boundary: yes

## What to build
Un juge qui plante, rend une sortie invalide, dépasse sa durée, ses tours ou son budget clôt son exécution avec son statut et son coût. La carte passe « En revue » sans badge, avec « Relecture impossible : <cause> ». Couvre aussi : l'annulation pendant la relecture et sa course, l'orphelin `review`, le redémarrage, le plafond quotidien avant relecture et retouche, la limite d'usage puis la reprise.

## Acceptance criteria
- [ ] Chaque cause d'échec du juge mène « En revue » sans badge, avec sa cause et son coût
- [ ] Un retour « À faire » pendant la relecture annule le juge ; un juge qui finit après ne déplace pas la carte et n'ajoute aucune critique
- [ ] Une relecture ou une retouche qui dépasserait le plafond quotidien ne démarre pas
- [ ] Une limite d'usage pendant la relecture met en pause, puis la carte est rejugée sans Échec
- [ ] Pour chaque garde-fou, le retirer rend un test rouge (F-016)
- [ ] Tous les tests existants passent

## Seams under test
`Orchestrator.reconcile_once()` avec horloge, runner et tableau factices.

## Notes
Critères 12, 14, 15, 16 et 17. `_cancel` fusionné (D4-04) : retirer seulement la condition `run.kind == "review"`, sans réintroduire `get_card`. Les commentaires « Relecture impossible » remplacent, pour une exécution `review`, ceux que compose `_close` (« Échec (…) ») ; un `DeliveryError` de `review_material` est rattrapé avant le `except Exception` générique.
