# 09: Orchestrateur : le cycle de relecture

Status: in-progress
Blocked by: 03, 06, 07, 08
Spec stories: 1, 6, 14, 15, 16, 17, 18, 19, 20, 23, 26, 33, 34
Security boundary: yes

## What to build
Une livraison réussie laisse la carte « En cours » en phase `review`. L'orchestrateur lance le juge avec la matière jointe, ajoute le commentaire `reviewer`, applique le verdict, relance une retouche neuve qui reçoit le fil avec les critiques, et rejuge le nouveau rendu. Un rejet de l'utilisateur relance réalisation puis relecture. Les refus de `finish_run` passent par l'adaptateur de l'orchestrateur (F-014).

## Acceptance criteria
- [ ] Après une livraison, la carte reste « En cours » en phase `review`, puis un jugement est lancé
- [ ] `satisfied` → « En revue » ; `needs_fixes` → retouche, puis nouveau jugement ; après 2 retouches → « En revue » avec les critiques
- [ ] Une retouche reçoit le fil avec les critiques ; son budget est celui de la carte, le juge garde le sien
- [ ] Une retouche qui échoue pose l'Échec de sa raison
- [ ] Les tests de cycle de l'étape 3 attendent la nouvelle séquence (changement de spec, stories 1 et 33), sans autre assertion modifiée
- [ ] Remettre la bascule directe vers « En revue » rend un test rouge (F-016)
- [ ] Tous les tests existants passent

## Seams under test
`Orchestrator.reconcile_once()` avec horloge, runner et tableau factices ; `create_app` pour le cycle complet.

## Notes
Critères 1, 2, 5 à 11 et 13. Aides de test : `FakeRunner` route aujourd'hui tout ce qui n'est pas `triage` vers `work` ; il gagne `review=` (`satisfied` par défaut). `make_env` gagne `render=` (faux rendu par défaut). Voir l'architecture pour les tests de cycle dont l'attente change, dont les types reçus `["triage", "work", "review"]` de `test_server_orchestrator.py`.
