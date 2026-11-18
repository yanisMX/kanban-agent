# Revue de sécurité 02-1

Status: clean

Ticket 02 revu de 5e6dfc6~1 à HEAD : `app/kanban/http_app.py`, `app/kanban/mcp_server.py`, `tests/test_kanban_http.py`, contre M1, M5, M7, M8, M13, M16, M17.
- **Point d'entrée E1 (`/mcp`) suivi de bout en bout** : le gardien est la seule route vers MCP. `/mcp/` reçoit une redirection 307 vers `/mcp` gardé, les autres chemins 404, une requête anonyme 401 avant tout code MCP.
- **Acteur (E3)** : l'acteur ne vient que de la clé du scope posée par le gardien ; `actor_of` vérifie aussi que la valeur est un acteur connu. Le fournisseur HTTP échoue fermé : sans contexte ou sans acteur, `UnknownActor`, qui devient une erreur d'outil.
- **Paramètre `ctx`** : la sonde montre `ctx` absent des schémas publiés ; un argument `"ctx"` fourni par le client est ignoré, le SDK injecte son propre contexte.
- **Autres vérifications** : le mode JSON sans état ne porte aucune identité d'une requête à l'autre, et les tests le prouvent (deux jetons, deux auteurs). Hosts testés (421 pour tout autre Host, seulement `127.0.0.1:8000` sans `DOMAIN`). La sonde montre qu'une Origin étrangère reçoit 403. Nettoyage au démarrage et refus de configuration avant ouverture de la base testés.
- **Tests** : les 11 tests du ticket passent.
- **Verdict** : rien de bloquant.

Sonde jetable : scratchpad de la session, `probe.py`, hors dépôt.

## Sécurité
- [minor] [missing-mitigation] tests/test_kanban_http.py : la vérification d'Origin de M8 (`allowed_origins`, app/kanban/http_app.py:37-40) n'a pas de test ; seuls les Hosts sont couverts. La sonde montre `Origin: https://evil.example` → 403. Le contrôle du Host (421) arrête déjà le DNS rebinding : l'Origin est de la défense en profondeur. Correctif : un test à la couture 2 ou 3, requête authentifiée avec une Origin étrangère → 403.
- [minor] [missing-mitigation] app/kanban/http_app.py:21-29 : le fournisseur en échec fermé `_http_actor` (sans contexte ou sans acteur → `UnknownActor`, jamais d'acteur par défaut) n'est vérifié que par la revue ; aucune couture publique ne l'atteint, car le gardien dépose toujours un acteur. Code correct : `ValueError`/`AttributeError` et `actor_of` → `None` refusent tous. Correctif : noter « revue seulement » à côté de M1/M7 dans l'architecture de la fonctionnalité.
- [minor] [hardening] app/kanban/http_app.py:21-25 : attraper `AttributeError` en plus de `ValueError` échoue toujours fermé, mais masque un futur changement d'API du SDK derrière « Acteur absent de la requête. ». Acceptable tel quel, le refus est sûr.
- [minor] [cost] app/kanban/http_app.py:44-49 : un `GET /mcp` authentifié ouvre un flux SSE qui reste ouvert jusqu'à la déconnexion du client (SDK `_handle_get_request` ; la sonde y est restée bloquée). Seul un porteur de jeton valide peut le faire, et le `read_timeout` de 15 min de Caddy le borne. En mode sans état, il ne sert à rien. Correctif (facultatif, plus tard) : répondre 405 au GET devant MCP, ou vérifier si Caddy coupe ces connexions.
- [minor] [hardening] app/kanban/mcp_server.py : les erreurs d'outil qui ne sont pas des `KanbanError` (exception inattendue, SQLite par exemple) reviennent par l'enveloppe générique du SDK « Error executing tool X: <exception> », désormais vers des clients distants authentifiés. Déjà vrai en stdio, sans chemin anonyme. À garder en tête avant l'étape 3.

**Questions ouvertes :**
1. Le 403 sur Origin doit-il être testé maintenant, ou au ticket 03 (couture 3, entrée exposée) ? Recommandé : au ticket 03, avec les refus de Host, par l'application exposée (F-014).
2. Faut-il refuser un GET `/mcp` authentifié (flux SSE long, inutile en mode sans état) ? Recommandé : le noter comme risque connu pour l'instant, et ajouter un 405 sur GET dans le ticket de durcissement de l'étape 3, avec le retrait des `KANBAN_TOKEN_*` de l'environnement de l'agent.
