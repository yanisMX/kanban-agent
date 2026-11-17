# 00: Socle — outillage de contrôle du projet

Status: in-progress
Blocked by: None
Spec stories: —
Security boundary: no
Kind: tooling

## What to build
Le projet reçoit une commande de contrôle unique, `make check`, qui enchaîne les 5 portes de la plus rapide à la plus lente et s'arrête à la première rouge, ses deux parties `make lint` et `make test`, et une CI qui exécute la même commande.

## Acceptance criteria
- [ ] `make lint` exécute dans l'ordre : formatage et lint (ruff), types (mypy strict), invariants d'architecture (contrats import-linter), détection de secrets (gitleaks)
- [ ] `make test` exécute pytest
- [ ] `make check` enchaîne `make lint` puis `make test`, et échoue à la première porte rouge
- [ ] Au moins un contrat import-linter décrit un invariant du projet (par exemple : le cœur n'importe aucun adaptateur)
- [ ] gitleaks est configuré, et un secret factice placé dans un dossier temporaire est détecté
- [ ] La CI exécute `make check` à chaque push et à chaque pull request
- [ ] Les outils de développement sont figés par un fichier de verrouillage
- [ ] Pas de seuil de couverture : aucune porte ne bloque sur un taux

## Seams under test
Les commandes `make lint`, `make test` et `make check`, observées par leur code de sortie et leur sortie.

## Notes
Point de départ : `~/.claude/agentic-factory/templates/python/` (Makefile et CI). Le `Makefile` présent est une amorce créée par `factory init`, pour que le garde-fou du test writer puisse lancer `make lint` ; ce ticket le remplace.
