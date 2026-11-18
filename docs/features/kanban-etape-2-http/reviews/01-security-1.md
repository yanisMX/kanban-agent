# Revue de sécurité 01-1

Status: clean

Ticket 01 de kanban-etape-2-http, du commit rouge 1eb175b à HEAD 390cb4b. Code : `app/kanban/guard.py` ; tests : `tests/test_kanban_guard.py` ; modèle de menaces : section « Menaces » de `architecture.md`. Le gardien couvre trois points d'entrée de cette section : E1 (Internet), E2 (localhost), E4 (configuration). En-tête `Authorization` et `env` suivis à travers le code ; protections M1 à M6, M10 et M11 vérifiées à la couture 1 : chacune existe et a un test. Les 27 tests du gardien passent. Sondes directes : un jeton valide est accepté ; sont refusés en 401, sans appel à l'app, un jeton suivi d'un NUL, un jeton de 31 caractères, `Bearer` suivi de deux espaces, `bearer` suivi d'une tabulation. Sur un refus, `receive` n'est jamais appelé. Aucun moyen réaliste trouvé de passer le gardien, de prendre l'identité d'un autre acteur, de le faire planter ou de faire fuiter un jeton.

## Sécurité
- [minor] [missing-mitigation] tests/test_kanban_guard.py:68-78 : M5 dit que le corps de la requête n'est jamais lu sur un refus (point d'entrée E1, actif : le code du protocole que les requêtes anonymes ne doivent pas atteindre). Le code le respecte (la sonde a vu 0 appel à `receive`), mais aucun test ne le vérifie. La colonne de test de M5 ne promet que « app factice jamais appelée », donc non bloquant. Correctif : compter les appels dans le `receive` de `drive` et vérifier 0 dans `assert_refused`.
- [minor] [auth] app/kanban/guard.py:54-56 : `BearerGuard.__init__` ne vérifie pas les jetons qu'il reçoit. Construit avec un jeton vide, il accepterait `Authorization: Bearer ` (actif : l'identité des acteurs). Aujourd'hui seul `load_tokens` l'empêche, et le ticket 02 doit l'appeler d'abord. Correctif (défense en profondeur) : refuser les jetons vides ou en double dans `__init__`.
- [minor] [hardening] app/kanban/guard.py:33-38 : `load_tokens` vérifie la longueur en caractères mais pas le caractère aléatoire : `"a" * 32` est accepté (point d'entrée E4, actif : les quatre jetons). La spec l'autorise et `.env.example` documentera `openssl rand -hex 32` : aucune attaque réaliste dans ce déploiement. Si souhaité, refuser un jeton d'un seul caractère distinct.
- [minor] [hardening] app/kanban/guard.py:63-66 : pour un scope websocket, le gardien envoie `websocket.close` sans lire d'abord `websocket.connect`. ASGI valide, le serveur le traite comme un refus ; la requête n'atteint jamais l'app. Noté seulement.

**Findings :** 4 mineures, 0 bloquante.
**Questions ouvertes :** aucune.
