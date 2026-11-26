# 08: Adaptateur SDK : images et options du juge

Status: in-progress
Blocked by: 00
Spec stories: 3, 11, 12
Security boundary: yes

## What to build
L'adaptateur SDK transmet les images de `AgentRequest.images` en blocs `image` d'un seul message en flux ; le tri et le Rapport sont inchangés. Les options du juge : Sonnet, aucun outil, aucun serveur MCP, aucune source de réglages, durée, tours et budget du profil.

## Acceptance criteria
- [ ] Une requête avec images produit un seul message contenant les blocs `image` et le texte
- [ ] Une requête sans images produit exactement les mêmes options et le même message qu'à l'étape 3
- [ ] Les options du juge n'ont aucun outil, aucun MCP et `setting_sources=[]`
- [ ] Retirer le filtre d'outils du juge rend un test rouge (F-016)
- [ ] Tous les tests existants passent

## Seams under test
`build_options` et la construction du message de `SdkRunner`, sans appel réseau.

## Notes
Critère 4 ; partie SDK du critère 2. L'envoi réel des images se vérifie en production (critère 26).
