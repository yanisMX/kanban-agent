# 01: Contrats d'architecture du Kanban et dépendances explicites

Status: in-progress
Blocked by: 00
Spec stories: 22, 25
Security boundary: no
Kind: tooling

## What to build
`make check` vérifie mécaniquement les invariants de l'architecture du Kanban : le cœur reste pur, l'API existante et le Kanban s'ignorent, l'adaptateur SQLite n'importe pas MCP. Les dépendances utilisées directement par le Kanban (SDK MCP, Pydantic) sont déclarées explicitement, et le fichier de verrouillage est régénéré. Les fichiers de base SQLite ne peuvent pas être commités par accident.

## Acceptance criteria
- [ ] Un import de `sqlite3`, `os`, `subprocess`, `socket`, `mcp`, `fastapi`, `starlette`, `claude_agent_sdk`, de l'adaptateur SQLite, de l'adaptateur MCP ou de l'API existante depuis le cœur fait échouer `make lint`
- [ ] Un import du Kanban depuis l'API existante, ou de l'API existante depuis le Kanban, fait échouer `make lint`
- [ ] Un import de `mcp` depuis l'adaptateur SQLite fait échouer `make lint`
- [ ] Le SDK MCP (version 2.3 ou plus, avant 3) et Pydantic 2 sont des dépendances directes du projet, et `uv sync --locked` passe
- [ ] Les fichiers de base SQLite (et leurs fichiers WAL) sont ignorés par Git
- [ ] `make check` est vert sur le code actuel

## Seams under test
`make lint` observé par son code de sortie, sur une copie temporaire du code où une importation interdite a été ajoutée.

## Notes
Contrats détaillés dans l'architecture, section « Invariants vérifiés par l'outillage ». Ticket `tooling` (F-012) : il modifie la configuration d'une porte.
