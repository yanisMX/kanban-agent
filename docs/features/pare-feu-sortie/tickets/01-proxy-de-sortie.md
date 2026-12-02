# 01: Proxy de sortie

Status: in-progress
Blocked by: 00
Spec stories: 1, 2, 3, 4, 14, 15, 17
Security boundary: yes

## What to build
Un proxy `CONNECT` autonome, en Python, bibliothèque standard seule, sans aucun import de `app`. Il accepte seulement `CONNECT` vers le port 443. Il résout le nom une fois, refuse si l'une des adresses n'est pas permise par la règle d'adresse, puis se connecte à une adresse vérifiée et copie les octets. Il écrit une ligne par refus (`<date UTC> refus <hôte:port> <raison>`), rien pour une sortie acceptée, et jamais les en-têtes ni le contenu. Il borne la taille et la durée des en-têtes, l'inactivité d'un tunnel et le nombre de tunnels.

## Acceptance criteria
- [ ] Une adresse non globale est refusée en `403` « adresse non globale », un cas par plage de la règle d'adresse : IPv4 privées, boucle locale, lien local, partagée, `192.0.0.0/24`, multicast ; IPv6 hors de `2000::/3`, mappées, SIIT, compatibles, NAT64, 6to4, Teredo, `fc00::/7`, `fe80::/10`, `fec0::/10`, `ff00::/8` (critère 3)
- [ ] Un nom qui résout vers au moins une adresse refusée est refusé en entier (critère 4)
- [ ] Un résolveur qui répond public puis privé ne mène jamais à une connexion vers l'adresse privée : le proxy se connecte à l'adresse vérifiée, sans seconde résolution (E2)
- [ ] Un port autre que 443 est refusé en `403` « port interdit », sans résolution (critère 5)
- [ ] Une destination publique en 443 reçoit `200 Connection established` et les octets passent dans les deux sens (critère 6)
- [ ] Chaque refus produit exactement une ligne de log au format fixe ; une sortie acceptée n'en produit aucune (critères 7, 8)
- [ ] Une requête qui porte `Authorization` et un corps ne laisse ni l'un ni l'autre dans le log (critère 9)
- [ ] Une autre méthode que `CONNECT` est refusée en `405` ; une autorité invalide en `400`, destination journalisée `-` (E9)
- [ ] Les en-têtes trop longs ou trop lents, et le 65ᵉ tunnel, sont refusés (E11)
- [ ] Le fichier copié seul dans un dossier vide démarre par `python -I` et répond

## Seams under test
Seam 1 bis : `start_proxy` sur `127.0.0.1:0` avec un résolveur, une connexion, un log et une horloge injectés, et un vrai client TCP (F-014).

## Notes
Architecture, « Interfaces » (`app/egress/proxy.py`) et menaces E1 à E3, E7 à E9, E11. F-019 : chaque plage de la règle d'adresse a son cas et sa mutation.
