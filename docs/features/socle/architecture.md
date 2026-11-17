# Architecture : <fonctionnalité>

Status: draft
Spec : [spec.md](spec.md)

## Plan
Les étapes de construction et l'ordre des tickets.

## Interfaces
Modules créés ou modifiés, leurs signatures et les formes de données.

Types d'interface dont les tests ont besoin (classes de données, énumérations, alias) : ils sont créés par un ticket de préparation `Kind: prep`, mené par l'architecte avant le premier commit rouge, dans les fichiers déclarés ci-dessous.

Fichiers de squelette autorisés pour le test writer :

```factory-skeleton
src/<module>.py
```

## Seams
Les interfaces publiques par lesquelles passent les tests.

## Menaces
Modèle de menaces selon le skill security-threat-model : actifs, points d'entrée, frontières de confiance, menaces, protections et leurs tests. Les tickets qui franchissent une frontière portent `Security boundary: yes`.

## Changements d'architecture
Écarts entre ce plan et le code, notés par le software engineer à chaque ticket.

- Ajout de `pyproject.toml` (ruff, mypy strict sur `app` et `tests`, pytest, import-linter), `uv.lock`, `.gitleaks.toml`, `.github/workflows/ci.yml` et `Makefile` (5 portes, modèle de l'usine).
- Contrat import-linter : `app` n'importe aucun outil de test (`pytest`), avec `include_external_packages = true`.
- `app/main.py` : annotations de types et `raise ... from e` ajoutées pour passer mypy strict et ruff, sans changement de comportement.
- `.gitleaks.toml` : ignore les dossiers générés et le jeton factice `TON_AGENT_TOKEN` du README.

## Questions ouvertes
Décisions en attente, chacune avec une recommandation.
