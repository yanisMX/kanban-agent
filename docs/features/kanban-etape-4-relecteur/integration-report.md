# Intégration — kanban-etape-4-relecteur

Status: ready

Avec une réserve sur la CI, voir ci-dessous ; elle ne bloque pas.

Fichiers écrits : `docs/CHANGELOG.md` (entrée du 2026-11-26), `docs/architecture.md` (deux lignes de Journal : durcissement 4 et étape 4).

## Notes
- Branche à jour : `main` (33df259) est ancêtre de HEAD (29f53fa). `make check` est vert au premier plan : lint, gitleaks, puis 1330 tests passés en 190 s.
- `docs/architecture.md` décrivait déjà l'étape 4 (ticket 11 : modules, invariants, flux, données, sécurité). Les « Changements d'architecture » de la fonctionnalité (tickets 00 à 11) concordent avec lui. Il manquait seulement le Journal et le CHANGELOG, ajoutés.
- Smoke test réussi, scripté dans le scratchpad : un `rapport.md` avec un bloc `chart` donne un `rapport.pdf` de 30 466 octets avec `LocalCardFiles.deliver`. `review_material` rend 1 page PNG, avec la note « Graphique 1 (ligne 5) : barres, 1 série ». `move_card("reviewer", 1, "done")` est refusé (`ActorNotAllowed`, « Seul l'acteur user passe une carte en done. »).
- CI : les deux derniers runs GitHub (PR #8 draft et push) sont verts, mais ils datent du 2026-11-23 et portent sur `bccd47b`. HEAD a 65 commits de plus, non poussés, donc la CI n'a pas encore tourné sur le résultat final. Ce n'est pas un défaut de code ; la CI se lancera au push.
- Note : la branche `feature/kanban-etape-5-interface` existe déjà en local ; elle n'est pas touchée.

## Commandes proposées (après accord de l'utilisateur)
1. Commiter les deux fichiers de docs (le `factory advance` s'en charge), puis :
```
git push origin feature/kanban-etape-4-relecteur
gh run watch --branch feature/kanban-etape-4-relecteur   # attendre la CI verte sur le nouveau HEAD
gh pr ready 8                                             # la PR est en draft
git checkout main && git pull --ff-only origin main
git merge --no-ff feature/kanban-etape-4-relecteur -m "Merge kanban-etape-4-relecteur"
git push origin main
```
Avant le déploiement (le push sur `main` déclenche `deploy.yml` après la CI) : sauvegarder `/data/kanban.db`, car la migration v3 est automatique.

## Open questions
1. Faut-il attendre la CI verte sur le nouveau HEAD avant de fusionner ? Recommandé : oui, `gh run watch` après le push, car les 65 commits n'ont jamais tourné en CI.
2. Le critère 26 (carte PDF chiffrée de bout en bout, envoi réel des images au CLI) reste à vérifier en production après le déploiement. Recommandé : le faire juste après le déploiement, base sauvegardée.
