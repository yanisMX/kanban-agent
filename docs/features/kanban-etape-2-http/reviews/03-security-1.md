# Revue de sécurité 03-1

Status: clean

Aucun problème bloquant dans le ticket 03 (`app/server.py`, `tests/test_server.py`, `tests/test_server_e2e.py`).
- **Entrée du tableau** : `/mcp` ne passe que par `Route("/mcp", kanban)`, le gardien à l'intérieur. Sondé sans jeton sur l'application composée : GET, DELETE, HEAD, OPTIONS, PUT, PATCH → tous 401 ; `/mcp/.`, `/./mcp`, `/mcp?x=1` → 401 ; `/MCP`, `/mcp%2f`, `/mcp/` → 404 de l'API ; `//mcp` → 405 de l'API. Aucun n'atteint MCP : M17 tient.
- **Protections du modèle de menaces pour ce ticket** : chacune a un test par l'entrée réelle de l'application composée (F-014). M5/M6 (401 sans jeton, jeton inconnu, depuis 127.0.0.1), M7 (rotation, acteur par requête), M8 (mauvais Host → 421), M10/M11 (refus de démarrer, message sans valeur de jeton), M16 (nettoyage au démarrage, plus le test de bout en bout sur vrai uvicorn), M17 (`/mcp/`).
- **API existante** : la monter sous `Mount("/")` ne change rien pour la sécurité. Les jetons du tableau n'ouvrent pas `/run`. La protection contre la traversée de chemin tient à travers l'application composée : `..%2f` et `%2e%2e/` → 404, une lecture légitime → 200.
- **Secrets** : la racine importe `app.main` localement et ne lit aucune variable à l'import. Les tests n'utilisent que des jetons factices.

Sonde jetable : scratchpad de la session, `probe.py`, hors dépôt.

## Sécurité
- [minor] [hardening] tests/test_server.py:61-81 : les refus de l'application composée ne sont testés que sur `POST /mcp`. La sonde montre que GET, DELETE, HEAD, OPTIONS, PUT, PATCH et les variantes de chemin (`/mcp/.`, `/./mcp`, `//mcp`, `/MCP`) sont tous refusés ou n'atteignent jamais MCP. Un test paramétré sur la méthode et le chemin le figerait contre un futur changement de routage de la racine (M17). Défense en profondeur seulement : le gardien couvre déjà tout chemin vers MCP.
- [minor] [hardening] app/server.py:15-16 : si `from app.main import app` échoue (par exemple `AGENT_TOKEN` manquant), le tableau ouvert par `create_kanban_app` n'est jamais fermé. Aucun impact de sécurité, le processus s'arrête ; déjà noté dans la review 03-1.

**Findings :** 2 mineures, 0 bloquante.
**Questions ouvertes :** aucune.
