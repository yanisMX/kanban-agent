# Durcissement reporté de `comptes`

Points mineurs retirés du ticket 13 le 2026-11-29, à la demande de l'utilisateur, pour accélérer la fin de `comptes`. Aucun n'est bloquant : chacun a été jugé `minor` par une review. À traiter dans un ticket de durcissement après la fonctionnalité `interface`.

## Critères

- [ ] `ADMIN_EMAIL` invalide refuse le démarrage avec un message qui nomme la variable, sans la valeur (review 00-1)
- [ ] `GET /api/cards?status=&role=` : une valeur vide vaut un filtre absent, traité dans `web.api` sans changer le cœur (reviews 06-1 à 06-4)
- [ ] Un identifiant de carte de plus de 19 chiffres dans un chemin `/api` donne 404 `not_found` dans le contrat d'erreurs, pas un 500 en texte brut ; testé par `create_app` (review 06-security-2)
- [ ] `GET /api/cards/{id}` expose les exécutions par une liste explicite de champs, sans `session_id` (reviews 06-security-1, 06-4)
- [ ] La route `/api` du livrable ne pose plus `cache-control` une 2ᵉ fois (reviews 06-1 à 06-4)
- [ ] `LocalCardFiles.remove` ouvre le dossier avec `O_NOFOLLOW | O_DIRECTORY` et efface par `dir_fd` ; un test vérifie qu'un lien placé dans le dossier et qui pointe hors de la racine est retiré sans effacer sa cible (reviews 07-1, 07-security-1)
- [ ] Le refus journalisé d'une carte supprimée entre `schedule` et `start_run` est vérifié (`WARNING`) ; les exécutions d'une carte supprimée comptent dans le plafond quotidien global (`spent_since`) (review 07-1)
- [ ] `update_card` avec `{"params": {"subject": null}}` efface le champ ; une carte complète lue depuis une base existante reste valide (review 08-1)
- [ ] `build_server` prend `owner: int` obligatoire, sans repli sur l'administrateur (reviews 13-1, 13-security-1)
- [ ] Le commentaire d'une exécution orpheline n'est plus perdu sur la carte d'un proche : `reconciler.py` retombe sur l'administrateur pour un propriétaire inconnu (reviews 13-1, 13-security-1)
- [ ] Le test de `POST /api/session` pour une adresse non ASCII exige le code exact, pas « tout 4xx » (review 13-1)
- [ ] Un test du rôle dans le cœur `_require_admin` et un test d'une session d'un compte désactivé (final-security)
- [ ] `_cap_notified` n'est jamais vidé ; la branche `inspect.signature` de `tests/orchestrator_fakes.py` est inutile (review 10)
