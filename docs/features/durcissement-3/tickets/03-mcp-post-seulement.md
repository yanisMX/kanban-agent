# 03: `/mcp` n'accepte que `POST`, après le gardien

Status: in-progress
Blocked by: None
Spec stories: 3, 4, 8
Security boundary: yes

## What to build
Un filtre de méthode placé derrière le gardien et devant l'application MCP répond aussitôt 405, avec l'en-tête `Allow: POST` et un corps JSON court, à toute méthode autre que `POST` (liste blanche). Sans jeton valide, le gardien répond 401 avant le filtre, quelle que soit la méthode. `POST /mcp` est inchangé, de même que la protection `Host`/`Origin` du SDK, dont le 403 est figé par un test.

## Acceptance criteria
- [ ] Avec un jeton valide, `GET`, `DELETE`, `PUT` et `PATCH /mcp` répondent 405 avec `Allow: POST`, sans attendre
- [ ] Avec un jeton valide, `POST /mcp` `tools/list` répond 200
- [ ] Sans jeton et avec un jeton inconnu, `GET`, `DELETE` et `POST /mcp` répondent 401
- [ ] Un `POST /mcp` avec un jeton valide et `Origin: https://evil.example` répond 403 ; avec l'`Origin` du domaine, il répond 200
- [ ] Le test rouge de `GET` échoue sur une assertion, jamais par un blocage : aujourd'hui, `GET` ouvre un flux SSE sans fin
- [ ] Tous les tests existants passent sans modification

## Seams under test
Seam 1 : `create_app(env)` avec le client de test et le `Host` public.

## Notes
Critères 3, 4 et 9 de la spec. Critères 4 et 9 : caractérisations vertes d'avance (`factory_green_ok`). Question tranchée 2 (liste blanche).
