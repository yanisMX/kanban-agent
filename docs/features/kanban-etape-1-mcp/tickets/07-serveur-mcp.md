# 07: Serveur MCP du tableau, branchable sur Claude Code

Status: in-progress
Blocked by: 05, 06
Spec stories: 16, 18, 19, 20, 31
Security boundary: yes
Kind: feature

## What to build
Le tableau devient pilotable depuis Claude Code : un serveur MCP en stdio expose exactement les 6 outils de la spec, chacun avec sa description. L'identité de la connexion vient de la configuration de lancement, jamais d'un argument ; sans identité reconnue, le serveur refuse de démarrer. Au démarrage, le serveur nettoie les exécutions interrompues. Les erreurs métier deviennent des erreurs MCP au message explicite ; aucune autre information interne ne fuit. Le serveur se lance par une commande du module.

## Acceptance criteria
- [ ] Sans identité, ou avec une identité inconnue, le serveur refuse de démarrer (critère 9, menace M3)
- [ ] La liste des outils est exactement `list_cards`, `get_card`, `create_card`, `update_card`, `move_card`, `add_comment`, chacun avec une description ; aucun outil de suppression ni d'exécution (critère 10, menaces M7, M8)
- [ ] Aucun schéma d'entrée d'outil ne contient d'auteur ni d'acteur, et un commentaire ajouté par le serveur porte l'identité de la configuration (critère 8, menace M2)
- [ ] Un déplacement interdit renvoie une erreur MCP dont le message liste les transitions possibles (critère 6)
- [ ] Une exécution laissée en cours dans la base passe en échec, avec le badge `interrupted` sur sa carte, après le démarrage du serveur (critère 18)
- [ ] Rien n'est écrit sur la sortie standard en dehors du protocole (menace M12)
- [ ] Le serveur démarre dans MCP Inspector et se branche sur Claude Code (critères 10, 11 : vérification manuelle par l'acceptation)

## Seams under test
L'adaptateur MCP construit à partir d'un environnement, interrogé en mémoire (liste et appel d'outils), sans stdio (seam 3 de l'architecture). Ces tests se limitent aux protections de sécurité et à la traduction des erreurs ; les règles du tableau restent testées dans le cœur.

## Notes
SDK `mcp` 2.3 : la classe serveur s'appelle `MCPServer`, et les outils synchrones tournent dans des fils (d'où la sérialisation des transactions côté adaptateur SQLite). Menace M11 (fuite d'informations internes) vérifiée en revue.
