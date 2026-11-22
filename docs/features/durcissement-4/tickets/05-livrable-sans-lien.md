# 05: livrable ouvert sans suivre de lien symbolique

Status: in-progress
Blocked by: None
Spec stories: 9
Security boundary: yes

## What to build
La route du livrable ouvre le fichier avec `O_NOFOLLOW` et sert son contenu depuis ce descripteur, pour fermer l'écart entre la vérification du fichier et sa lecture. Un lien symbolique, présent dès le départ ou apparu entre les deux, donne 404 sans lire la cible.

## Acceptance criteria
- [ ] Un livrable qui est un lien symbolique vers un fichier hors de la carte donne 404, et le contenu de la cible n'apparaît pas dans la réponse
- [ ] Un livrable remplacé par un lien entre la vérification et l'ouverture donne 404
- [ ] Un livrable normal est servi comme avant (type, nom de pièce jointe, contenu)
- [ ] Retirer `O_NOFOLLOW` rend un test rouge (F-016)
- [ ] Tous les tests existants passent

## Seams under test
Seam 7 : `create_app(env)` avec le client de test et le jeton `user` (F-014).

## Notes
Critère 9 de la spec.
