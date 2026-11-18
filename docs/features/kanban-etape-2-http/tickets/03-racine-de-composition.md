# 03: Un seul serveur sert l'API existante et le tableau, prouvé de bout en bout

Status: in-progress
Blocked by: 02
Spec stories: 1, 10, 11, 20, 22, 28, 32
Security boundary: yes

## What to build
Une racine de composition, lancée comme fabrique par uvicorn, assemble l'API existante et le tableau sous `/mcp` dans une seule application, et lance le lifespan du tableau. Un test de bout en bout démarre un vrai uvicorn sur un port libre et s'y connecte avec le client MCP officiel, comme en production.

## Acceptance criteria
- [ ] Par l'application composée : 401 sans jeton, avec un jeton inconnu et depuis `127.0.0.1` ; Host non autorisé refusé
- [ ] Par l'application composée : refus de démarrer sur jeton manquant, trop court ou en double, message sans aucune valeur
- [ ] Rotation : après un changement de jeton et une nouvelle construction, l'ancien jeton reçoit 401 et le nouveau est accepté
- [ ] Le nettoyage des exécutions interrompues a lieu au démarrage de l'application composée
- [ ] `/` et `/health` répondent 200 ; `/run`, `/run/stream`, `/jobs/…` répondent comme avant ; les tests existants de l'API passent
- [ ] `/mcp/` ne mène pas au tableau
- [ ] Importer la racine n'a aucun effet de bord et ne lit aucune variable
- [ ] Bout en bout : vrai uvicorn, base temporaire, client MCP officiel avec le jeton `worker` et le Host public ; `add_comment` renvoie `author == "worker"`

## Seams under test
Seams 3 (application composée dans un `TestClient`, entrée exposée des refus, F-014) et 4 (bout en bout, vrai uvicorn dans un fil, client officiel).

## Notes
Critères 1, 2, 3, 4, 8, 9, 10, 11, 12, 13 de la spec. Dans `mcp` 2.3, le client s'appelle `streamable_http_client` et prend un `http_client` configuré. Écart de forme avec Q7 : `app.server:create_app --factory`.
