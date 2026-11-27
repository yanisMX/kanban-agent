# 01: Outillage des comptes

Status: in-progress
Blocked by: 00
Spec stories: 13, 64
Security boundary: no
Kind: tooling

## What to build
`pyjwt[crypto]` et `httpx` deviennent des dépendances directes (déjà installées par `mcp`). Les paquets `app/identity` et `app/web` sont créés à l'étape code, avec leurs contrats d'import : le cœur reste pur et contient `accounts` ; seul l'adaptateur Firebase importe `jwt`, `cryptography` et `httpx` ; l'adaptateur web n'importe ni `mcp` ni `claude_agent_sdk`. `.env.example` et `deploy.yml` gagnent `ADMIN_EMAIL` et `FIREBASE_PROJECT_ID`, `DAILY_BUDGET_USD=8` et le commentaire des deux sources de facturation.

## Acceptance criteria
- [ ] Les contrats d'import ci-dessus existent et un import interdit rend `make lint` rouge
- [ ] `requirements.txt` et `pyproject.toml` déclarent `pyjwt[crypto]` et `httpx` aux versions de `uv.lock`
- [ ] `.env.example` et `deploy.yml` listent les nouvelles variables ; `DAILY_BUDGET_USD` vaut 8 dans `.env.example` (partie du critère 35)
- [ ] Tous les tests existants passent

## Seams under test
Lecture des fichiers d'outillage (`test_deploy.py`, `test_kanban_contracts.py`).

## Notes
Comme le ticket 01 de l'étape 4 : les modules naissent à l'étape code, pour qu'import-linter ne refuse pas un contrat qui cite un module absent.
