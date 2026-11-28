# 04: Invitations et comptes

Status: in-progress
Blocked by: 03
Spec stories: 14, 15, 16, 17, 18, 19, 20, 21, 22, 23, 24, 27, 42
Security boundary: yes

## What to build
Les routes `/api/admin/*` et les règles de comptes. L'administrateur invite une adresse, liste les invitations et retire une invitation non consommée. La première connexion d'une adresse invitée et vérifiée crée le compte `member`, lié à son `uid`, qui fait foi ensuite. Sans invitation ou compte désactivé : 403 `access_denied`, rien n'est créé. L'administrateur liste les comptes, désactive un compte (ses sessions sont supprimées dans la même transaction), le réactive, et ne peut pas se désactiver. Il règle le plafond d'un compte et celui de la clé API. Un `member` reçoit 403 sur toute route d'administration.

## Acceptance criteria
- [ ] Connexion d'une adresse invitée et vérifiée : compte `member` créé, invitation consommée (critère 1, cas du proche)
- [ ] Sans invitation, ou compte désactivé : 403 `access_denied`, même corps, aucune ligne ni session (critère 3)
- [ ] Même `uid` avec une autre adresse : même compte ; même adresse avec un autre `uid` : 403 `access_denied` (critère 4)
- [ ] Inviter, lister, retirer ; inviter une adresse déjà invitée ou liée : 409 ; retirer une invitation consommée : refusé (critère 11)
- [ ] Lister les comptes (adresse, rôle, statut, dépense du jour, plafond) ; désactiver coupe toutes les sessions dès la requête suivante ; réactiver ; se désactiver : 409 (critère 12)
- [ ] `member` sur `/api/admin` : 403 (critère 13)
- [ ] Plafond non fini, négatif ou booléen : 422 (critère 25, validation)
- [ ] Tous les tests existants passent

## Seams under test
`create_app(..., verifier=FakeVerifier)`.

## Notes
Codes hors table : 404 pour un compte ou une invitation inconnus (architecture, question 5). Retirer une invitation supprime la ligne (question 12).
