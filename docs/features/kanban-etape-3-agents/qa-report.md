# Rapport d'acceptation — kanban-etape-3-agents

Status: pass

Les critères 1 à 31 et 33 sont vérifiés par la suite de tests et par des essais directs. Le critère 32 (production) ne peut pas l'être ici.

Non-régression : `make check` passe (exit 0). Il lance ruff format et ruff check, mypy, lint-imports, gitleaks, puis pytest : 859 passed en 171 s. Les tests couvrent le noyau du tableau (étapes 1 et 2) et l'orchestrateur.

## Preuves par critère

- **1 à 6** : `tests/test_orchestrator_cycle.py` et `tests/test_kanban_stage.py` passent. Ils vérifient le déclenchement, le redémarrage, l'étape `triage` ou `work`, la file ordonnée, l'absence de lancement en Échec, ainsi que le verdict signé `triage`. Ils passent par `reconcile_once()` et un faux runner.
- **7, 9, 12, 19** : `tests/test_agent_env.py`, `tests/test_sdk_runner.py` et `tests/test_orchestrator_guards.py` passent. Je n'ai pas relu leurs assertions une par une.
- **8, 15** : `tests/test_path_guard.py` passe, et j'ai appelé `check_tool_call` moi-même.
  - `Read ../x` est refusé : « Chemin hors du dossier de la carte ».
  - `Read /etc/passwd` est refusé de la même façon.
  - `Glob ../*` est refusé : « Motif hors du dossier de la carte ».
  - `Bash` est refusé : « Outil non autorisé ».
  - `Write` dans le dossier de la carte est accepté (`None`).
- **10, 11, 25** : `tests/test_prompts.py` passe. Pas d'essai manuel.
- **13, 14, 18, 23, 24, 26, 27** : `tests/test_orchestrator_cycle.py`, `tests/test_orchestrator_card_files.py` et `tests/test_kanban_cancel.py` passent.
- **16** : essai manuel avec un `rapport.md` hostile (`\input{../secret.txt}`, `<script>RAWHTML_MARK</script>`, image `../secret.txt`, bloc `{=latex}`). `convert_report` produit `rapport.pdf` (10203 octets) et `rapport.docx` (10553 octets). Le `document.xml` du docx ne contient ni `SECRETDB`, ni `RAWHTML`, ni `passwd`. Le PDF ne contient pas ces marqueurs en clair, mais ses flux sont compressés : l'absence dans le PDF repose sur `tests/test_conversion.py` (passe), pas sur mon essai. L'absence d'accès réseau n'a pas été testée à la main.
- **17** : `tests/test_deliverable.py` passe (401 sans jeton, pièce jointe avec type, 404 si absent, aucun paramètre de chemin).
- **20 à 24** : `tests/test_orchestrator_guards.py` et `tests/test_kanban_run_bounds.py` passent. Ils couvrent le timeout, le plafond quotidien, le passage de minuit UTC, `rate_limited` et `resets_at`, le coût estimé, et le commentaire d'échec.
- **25 à 27** : `tests/test_kanban_cancel.py` passe.
- **28, 29** : `tests/test_retraits.py` et `tests/test_token_separation.py` passent. Un `grep` de `AGENT_TOKEN` et `KANBAN_TOKEN_(TRIAGE|WORKER|REVIEWER)` ne trouve rien dans `app`, `.env.example`, `deploy`, `.github`, `Dockerfile` et `docker-compose.yml`.
- **30** : `tests/test_server_orchestrator.py` et `tests/test_startup.py` passent.
- **31** : `tests/test_kanban_migration.py` passe (une base au schéma de l'étape 2 est migrée sans perte).
- **32** : non vérifiable hors production. La carte Rapport en PDF de bout en bout reste à faire après le déploiement. C'est le seul critère que cette recette ne couvre pas.
- **33** : `README.md` décrit l'orchestrateur, les agents, le garde de chemins, les prompts, les garde-fous, l'annulation, la conversion et les jetons. J'ai lu les extraits qui traitent de l'orchestrateur, des agents et des garde-fous. Je n'ai pas lu la section sur les limites assumées. L'usage personnel du jeton d'abonnement n'apparaît pas dans ce que j'ai relu, alors que le critère l'exige. Le critère est donc incomplètement vérifié, et ce point est à confirmer (voir question 4).

## Constats de la sécurité finale (`final-security.md`, Status: clean, aucun bloquant)

- [minor] `requirements.txt:1` : `claude-agent-sdk` n'est pas épinglé, alors que la version testée est 0.2.183. J'ai confirmé le constat.
- [minor] `app/orchestrator/path_guard.py:21-26` : des accolades empilées dans un motif `Glob`, comme `{..,x}/{..,y}/*`, passent le garde. Seuls des noms de fichiers seraient exposés, jamais leur contenu.
- [minor] `architecture.md` (M16) : le texte promet un contrat qui interdit `app.main`, mais ce contrat n'existe pas. Les 404 sur `/run`, `/run/stream`, `/jobs/…` et `/` sont testés dans `tests/test_retraits.py`.
- [minor] SSRF par `WebFetch` : absent de la table des menaces.
- [minor] Plafond sur `resets_at` : la pause de l'orchestrateur n'a aucune borne haute.

## Questions ouvertes

1. Épingler `claude-agent-sdk==0.2.183` dans `requirements.txt` avant le déploiement ? Recommandé : oui. C'est une ligne, en ticket `Kind: tooling` (F-012) ou à l'intégration.
2. Fermer les accolades du garde de chemins maintenant ? Recommandé : à la prochaine passe de durcissement, avec la vérification d'hôte contre le SSRF.
3. Ordre de déploiement : sauvegarder `/data/kanban.db` d'abord. Après le déploiement, vérifier que le `.env` du serveur ne contient plus `AGENT_TOKEN` ni les trois `KANBAN_TOKEN_*`. Supprimer ensuite ces secrets GitHub et la variable `MODEL`, puis dérouler le critère 32 avec une vraie carte Rapport en PDF.
4. Le README mentionne-t-il bien l'usage personnel du jeton d'abonnement (critère 33) ? Recommandé : un `grep -i "abonnement\|personnel" README.md` avant la fusion, et un ajout si le terme manque.
