# 06: Tiroir de détail

Status: in-progress
Blocked by: 04
Spec stories: 21, 22, 23, 24, 25, 26, 27, 58
Security boundary: yes

## What to build
`CardDrawer`, `Thread`, `RunsPanel`, `sheet.tsx`, `collapsible.tsx`, adresse `/cartes/{id}`, nonce dans `App`.

## Acceptance criteria
- [ ] spec 18 et 19
- [ ] champs vides absents
- [ ] auteur de chaque message nommé (Vous, Tri, Agent, Relecteur)
- [ ] exécutions repliées (`aria-expanded`) avec le coût total
- [ ] détail relu toutes les 5 s, arrêté à la fermeture
- [ ] Échap et « Fermer » rendent le focus à la carte et l'adresse revient à `/`
- [ ] `/cartes/999` en 404 → « Carte introuvable » (I22)
- [ ] description et commentaires hostiles en texte (I1)
- [ ] chaque `<style>` injecté porte le nonce de la balise (I7)
- [ ] Tous les tests existants passent

## Seams under test
2.
