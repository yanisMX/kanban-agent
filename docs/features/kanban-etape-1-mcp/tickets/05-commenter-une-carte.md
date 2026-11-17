# 05: Commenter une carte sous l'identité de l'acteur

Status: in-progress
Blocked by: 02
Spec stories: 7, 15, 16
Security boundary: yes
Kind: feature

## What to build
On ajoute un commentaire à une carte. Son auteur est toujours l'acteur qui fait l'action, jamais un argument ; le fil de commentaires d'une carte se lit dans l'ordre chronologique.

## Acceptance criteria
- [ ] Un commentaire ajouté porte comme auteur l'acteur passé au tableau, et aucune opération n'accepte d'auteur en argument (critère 8, menace M2)
- [ ] La consultation d'une carte renvoie ses commentaires dans l'ordre chronologique (critère 4)
- [ ] Un commentaire vide ou trop long est refusé, et rien n'est écrit (menace M9)
- [ ] Commenter une carte inconnue donne une erreur claire
- [ ] Un acteur inconnu ne peut pas commenter (menace M3)

## Seams under test
Le tableau ouvert sur une base en mémoire (seam 1).

## Notes
Les 4 acteurs : glossaire et architecture.
