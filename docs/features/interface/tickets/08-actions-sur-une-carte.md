# 08: Actions sur une carte

Status: in-progress
Blocked by: 07
Spec stories: 28, 29, 30, 31, 32, 33, 34, 35, 36, 37, 38
Security boundary: yes

## What to build
`CardActions`, `domain/actions.ts`, `alert-dialog.tsx`, mode modification.

## Acceptance criteria
- [ ] boutons par statut (paramétré : `todo`, `needs_info`, `in_progress` avec et sans exécution, `in_review`, `done`, Échec), tirés de `meta` (une transition retirée de la fixture retire le bouton)
- [ ] spec 20 à 24
- [ ] répondre = commentaire puis déplacement, dans cet ordre
- [ ] rejet sans commentaire : aucune requête
- [ ] téléchargement par `saveFile` avec le nom du serveur, nom hostile nettoyé (I20), 404 → « Aucun livrable pour cette carte »
- [ ] suppression : Annuler → aucune requête
- [ ] refus 409, 422, 404 : `detail` affiché en texte (I1), tiroir ouvert, saisie gardée
- [ ] modification : `PATCH` des seuls champs changés
- [ ] Tous les tests existants passent

## Seams under test
2.
