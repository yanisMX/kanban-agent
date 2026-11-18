# 03: Le nettoyage tolère les dates sans fuseau

Status: in-progress
Blocked by: None
Spec stories: 4
Security boundary: no

## What to build
Au démarrage, le nettoyage des exécutions interrompues ne plante plus quand une exécution `running` porte un `started_at` sans fuseau horaire : la date est lue comme UTC.

## Acceptance criteria
- [ ] Une exécution `running` dont `started_at` vaut `2026-01-01` ou `2026-01-01T10:00:00` (sans fuseau), écrite directement dans le fichier, passe en `failed` au nettoyage, avec une durée positive ou nulle
- [ ] Sa carte reçoit le badge Échec `interrupted`
- [ ] Les dates avec fuseau (format écrit par le cœur) se comportent comme avant

## Seams under test
Seam 2 : `open_board(<fichier dans tmp_path>)` ; le test écrit la ligne `runs` avec une connexion `sqlite3` brute, puis appelle `recover_interrupted_runs`.

## Notes
Relevé par l'acceptation de l'étape 1 (`qa-report.md`, notes) : `TypeError: can't subtract offset-naive and offset-aware datetimes`.
