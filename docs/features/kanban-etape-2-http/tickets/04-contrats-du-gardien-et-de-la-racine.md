# 04: Les contrats d'import gardent le gardien sans MCP et la racine au sommet

Status: in-progress
Blocked by: 03
Kind: tooling
Spec stories: 24, 31, 33
Security boundary: no

## What to build
`make check` refuse qu'un module importe ce que l'architecture lui interdit : le gardien n'importe ni MCP, ni FastAPI, ni les adaptateurs du tableau, ni l'API ; personne n'importe la racine de composition ; les contrats existants restent. `starlette`, importé directement, devient une dépendance déclarée.

## Acceptance criteria
- [ ] Un import de `mcp` ajouté au gardien dans une copie du code rend `make lint` rouge
- [ ] Un import de la racine ajouté à l'API ou au tableau dans une copie du code rend `make lint` rouge
- [ ] Les contrats existants (cœur pur, API ↛ tableau, tableau ↛ API, stockage ↛ MCP) restent vrais
- [ ] `starlette` figure dans les dépendances du projet et le verrou est régénéré ; `make check` est vert

## Seams under test
Seam 6 de l'architecture : même technique que les tests de contrats existants (copie temporaire, import interdit ajouté, `make lint` rouge).

## Notes
Après 01 à 03 : import-linter refuse un contrat sur un module inexistant. F-012.
