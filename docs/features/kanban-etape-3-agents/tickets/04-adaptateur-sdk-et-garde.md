# 04: Adaptateur du Claude Agent SDK et garde de chemins

Status: in-progress
Blocked by: 00
Spec stories: 15, 18, 19, 21, 22
Security boundary: yes

## What to build
L'agent tourne par le SDK, dans les limites de son profil (sections `path_guard.py`, `sdk_runner.py` et « Vérifications sur le SDK installé » de l'architecture) :
- un garde de chemins, branché en hook `PreToolUse` avec échec fermé, n'admet qu'une liste blanche d'outils et refuse tout chemin qui, résolu, sort du dossier de la carte ;
- les options de l'agent viennent de sa requête : outils exacts (aucun pour le tri, pas de `Bash` pour le Rapport), aucun serveur MCP, aucun réglage chargé, jeton du tableau masqué, réflexion adaptative selon la requête, sortie structurée par schéma, dossier de travail comme répertoire courant ;
- le lanceur traduit les messages du SDK en résultat normalisé (succès, plantage, `max_turns`, budget dépassé, limite d'usage avec heure de reprise), et son annulation ferme le flux du SDK, donc le CLI.

## Acceptance criteria
- [ ] Le garde permet `rapport.md`, un sous-dossier, le dossier lui-même, `WebSearch`, `WebFetch`, `StructuredOutput`
- [ ] Le garde refuse `..`, un chemin absolu hors du dossier, `~`, un lien symbolique sortant, un motif `Glob` ou `Grep` qui sort du dossier, un `Read` sans chemin, `Bash`, `NotebookEdit` et tout outil MCP
- [ ] Les options du tri n'ont aucun outil ; celles du Rapport ont exactement `Read, Write, Edit, Glob, Grep, WebSearch, WebFetch`
- [ ] Aucune option ne contient de serveur MCP ni de jeton du tableau
- [ ] La réflexion est adaptative si la requête le demande, désactivée sinon
- [ ] Une limite d'usage refusée donne `rate_limited` avec l'heure de reprise en UTC ; une fin sans résultat donne `failed`
- [ ] Annuler la tâche d'un flux bloqué ferme le générateur du SDK

## Seams under test
Seams 4 et 5 de l'architecture : `check_tool_call` sur un dossier temporaire, `build_options` lu sans lancer l'agent, `SdkRunner(query=faux)` avec de vrais messages du SDK.

## Notes
Critères 7, 8, 9, 12 de la spec. À confirmer ici : le nom du sous-type « budget dépassé ». Menaces M1, M2, M3, M14.
