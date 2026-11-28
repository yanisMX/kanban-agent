# 05: Isolation dans le cœur

Status: in-progress
Blocked by: 04
Spec stories: 28, 29, 31, 32, 34, 35, 61
Security boundary: yes

## What to build
Chaque méthode humaine du tableau reçoit le propriétaire en argument nommé obligatoire (`owner=`). Une seule règle du cœur refuse une carte d'un autre compte ou supprimée par `CardNotFound`. Le MCP (HTTP et stdio) et la route Bearer du livrable agissent comme l'administrateur. L'orchestrateur passe le propriétaire de la carte. Une carte créée appartient au compte de la connexion. Seul le propriétaire, sous l'acteur `user`, passe sa carte « Terminé ».

## Acceptance criteria
- [ ] Par `/mcp` : `list_cards` ne rend aucune carte d'un proche ; `get_card` d'une carte d'un proche est refusé comme une carte inexistante ; `create_card` crée une carte de l'administrateur (critère 15)
- [ ] La route Bearer du livrable répond 404 pour la carte d'un proche
- [ ] Seul le propriétaire sous `user` passe sa carte « Terminé » ; l'orchestrateur et l'administrateur sur la carte d'un proche sont refusés (critère 17)
- [ ] Les six outils MCP restent exactement ceux de l'étape 4 (critère 33)
- [ ] Retirer le filtre par propriétaire rend un test rouge pour chaque méthode (F-016)
- [ ] Tous les tests existants passent

## Seams under test
`/mcp` par `create_app` et `create_server` (stdio), base préparée par `open_board` sur le même fichier (proche et ses cartes créés par le cœur).

## Notes
Ajout mécanique de `owner=` dans environ 390 appels de tests (architecture, « Tests existants dont l'attente change », ligne 05) : aucune assertion ne bouge.
