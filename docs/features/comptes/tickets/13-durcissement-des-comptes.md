# 13: Durcissement des comptes

Status: ready
Blocked by: 12
Spec stories: 28, 30
Security boundary: yes

## What to build
Les écarts provisoires et les mineurs reportés pendant les tickets 00 à 05 sont fermés. `owner` devient un argument nommé obligatoire des méthodes humaines du cœur (retour à Q1 et C12), `add_comment_for` est fusionné dans `add_comment`, et `owner` est typé `int` sur `list_cards`. Les adresses non ASCII sont refusées. La borne de PyJWT exclut la version 2.10.0. Le rôle administrateur est vérifié avant la lecture du corps sur `/api/admin`.

## Acceptance criteria
- [ ] Appeler une méthode humaine du cœur (`create_card`, `list_cards`, `get_card`, `update_card`, `move_card`, `add_comment`) sans `owner=` lève `TypeError` ; aucune valeur par défaut ne désigne l'administrateur (Q1, C12 ; reviews 05-1, 05-2, 05-security-1)
- [ ] `add_comment_for` n'existe plus ; `add_comment(actor, card_id, body, *, owner)` le remplace pour tous les adaptateurs
- [ ] `list_cards(..., owner: int)` ; un `owner` d'un autre type est refusé
- [ ] Les appels existants des tests passent `owner=` ; `test_add_comment_takes_no_author_argument` attend la nouvelle signature
- [ ] Une adresse non ASCII (par exemple avec le signe Kelvin U+212A) est refusée par `normalize_email`, testée à `POST /api/session` et à `POST /api/admin/invitations` (reviews 00-security-1, 03-security-1, 04-security-1)
- [ ] `pyjwt[crypto]>=2.10.1,<3` dans `pyproject.toml` et `requirements.txt` (CVE-2024-53861 ; reviews 02-1, 02-security-1)
- [ ] Un `member` reçoit 403 `admin_only` sur chaque route `/api/admin` même avec un corps invalide (reviews 04-1, 04-2, 04-security-1)
- [ ] `ADMIN_EMAIL` invalide refuse le démarrage avec un message qui nomme la variable, sans la valeur (review 00-1)
- [ ] `serve_deliverable` et `list_runs` exigent aussi `owner=` (reviews 06-security-1, 06-security-2)
- [ ] `GET /api/cards?status=&role=` : une valeur vide vaut un filtre absent, traité dans `web.api` sans changer le cœur (reviews 06-1 à 06-4)
- [ ] Un identifiant de carte de plus de 19 chiffres dans un chemin `/api` donne 404 `not_found` dans le contrat d'erreurs, pas un 500 en texte brut ; testé par `create_app` (review 06-security-2)
- [ ] `GET /api/cards/{id}` expose les exécutions par une liste explicite de champs, sans `session_id` (reviews 06-security-1, 06-4)
- [ ] La route `/api` du livrable ne pose plus `cache-control` une 2ᵉ fois (reviews 06-1 à 06-4)
- [ ] `LocalCardFiles.remove` ouvre le dossier avec `O_NOFOLLOW | O_DIRECTORY` et efface par `dir_fd` ; un test vérifie qu'un lien placé dans le dossier et qui pointe hors de la racine est retiré sans effacer sa cible (reviews 07-1, 07-security-1)
- [ ] Le refus journalisé d'une carte supprimée entre `schedule` et `start_run` est vérifié (`WARNING`) ; les exécutions d'une carte supprimée comptent dans le plafond quotidien global (`spent_since`) (review 07-1)
- [ ] `_billing_env` (typé `BillingSource`) vide aussi `ANTHROPIC_BASE_URL`, `CLAUDE_CODE_USE_BEDROCK` et `CLAUDE_CODE_USE_VERTEX` ; une carte de l'administrateur sans `CLAUDE_CODE_OAUTH_TOKEN` finit en Échec `error` par `reconcile_once` ; le `except Exception` de `tests/test_billing_options.py` attend `MissingCredential` (reviews 09-1, 09-security-1)
- [ ] `update_card` avec `{"params": {"subject": null}}` efface le champ ; une carte complète lue depuis une base existante reste valide (review 08-1)
- [ ] Tous les tests existants passent

## Seams under test
`create_app(..., verifier=FakeVerifier)` ; le cœur sur un fichier (`open_board`) pour la signature.

## Notes
Écrit par l'orchestrateur après le ticket 05 (décision provisoire de l'utilisateur sur `owner`). Limite connue de l'usine : le garde traite un test existant modifié comme un test nouveau. L'ajout mécanique de `owner=` aux ~390 appels existants est donc préparé à l'étape tests avec `owner` encore facultatif (verts d'avance, marqueur `factory_green_ok` justifié : « ajout mécanique de owner=, attente inchangée »), puis `owner` devient obligatoire à l'étape code. Le changement de la borne de PyJWT touche une porte de contrôle (F-012) : il est fait à l'étape tests de ce ticket.
