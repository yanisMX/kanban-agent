# 05: L'image lance la racine, et la base survit aux reconstructions dans un volume dédié

Status: in-progress
Blocked by: 03
Spec stories: 15, 25, 26, 27, 28
Security boundary: yes

## What to build
Le service du conteneur monte un volume dédié pour la base, hors du dossier de travail des agents, et pointe le tableau dessus. L'image crée ce dossier pour l'utilisateur non-root, embarque la commande `sqlite3` pour la sauvegarde, lance la racine de composition et borne les versions de `mcp` et `pydantic`. L'exemple de configuration liste les quatre jetons, vides.

## Acceptance criteria
- [ ] Le service monte un volume nommé `kanban-data` sur `/data`, déclaré, distinct de `/work`, et fixe `KANBAN_DB=/data/kanban.db` ; toujours aucun port publié
- [ ] L'image crée `/data`, propriété de `app`, installe le paquet `sqlite3`, et lance la racine en fabrique sur le port 8000
- [ ] Les dépendances de l'image bornent `mcp>=2.3,<3` et `pydantic>=2`
- [ ] L'exemple de configuration contient les quatre `KANBAN_TOKEN_*` vides et la commande de génération en commentaire
- [ ] Aucun jeton réel dans le dépôt ; gitleaks passe

## Seams under test
Seam 5 de l'architecture : lecture des fichiers de déploiement par les tests. Les critères 15 et 20 de la spec (base qui survit au rebuild, Claude Code en production) sont vérifiés en production par l'intégrateur et l'acceptation.

## Notes
Critères 15, 16, 18 de la spec. Questions ouvertes 2 (`sqlite3`) et 3 (bornes). Aucun déploiement réel dans ce ticket : il attend le oui de l'élève à l'intégration.
