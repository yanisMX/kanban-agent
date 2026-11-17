# 08: README du serveur MCP et badge de CI

Status: ready
Blocked by: 07
Spec stories: 20, 26
Security boundary: no
Kind: docs

## What to build
Le README explique le serveur MCP du Kanban à un recruteur et à l'utilisateur : ce qu'il fait, ses 6 outils, l'architecture en trois couches et ses garanties, comment le lancer, le tester avec MCP Inspector et le brancher sur Claude Code. Il affiche le badge de la CI.

## Acceptance criteria
- [ ] Le README affiche le badge GitHub Actions de la CI, avec une note indiquant qu'il devient visible quand le dépôt est public (critère 14)
- [ ] Une section documente le branchement du serveur sur Claude Code, avec la configuration de l'identité et du chemin de la base (critère 14, story 20)
- [ ] La section décrit les 6 outils, la machine à états et la séparation cœur / adaptateurs, avec le vocabulaire du glossaire
- [ ] Les commandes données fonctionnent telles quelles

## Seams under test
Aucun : ticket de documentation.

## Notes
Ticket `docs` : seuls des documents sont modifiés.
