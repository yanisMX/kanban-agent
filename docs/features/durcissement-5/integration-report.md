# Intégration : durcissement 5

Status: ready

- Branche `feature/durcissement-5` : `main` est un ancêtre (à jour, pas de conflit). `make check` est vert : 1359 passed en 212 s, ruff, mypy, lint-imports et gitleaks inclus.
- CI : non lisible. La branche n'est pas poussée (`git ls-remote` vide, `gh run list` vide). C'est une note, pas un blocage. La CI tournera au push ou à la pull request.
- Docs : `docs/architecture.md` décrit maintenant `review_comment` (dix séparateurs), `expand_charts` (notes bornées, ligne d'omission au pluriel accordé, `nonce` `[0-9a-f]{32}`) et `render_pages` (coupe en Python, noms inattendus ignorés). Le nombre de tests, l'en-tête et le Journal sont à jour. Entrée ajoutée à `docs/CHANGELOG.md`. La section « Changements d'architecture » de la feature est vide (aucun écart noté), donc seul le diff du code a servi de source.
- Smoke test : le script libre a été refusé par le hook (commande trop imbriquée). Je l'ai remplacé par `pytest tests/test_charts.py tests/test_conversion.py -k "nonce or omi or page"` : 8 passed. Le parcours principal est déjà couvert par les 1359 tests de `make check`. Il n'y a pas de démarrage manuel du serveur.
- Les deux fichiers de docs modifiés doivent être commités par la session principale avant la fusion (`factory advance` ou commit manuel).

## Commandes proposées (après accord de l'utilisateur, après commit des docs)
```
git switch main
git merge --no-ff feature/durcissement-5 -m "Merge durcissement-5"
git push origin main
```
Variante avec CI d'abord : `git push -u origin feature/durcissement-5`, ouvrir la pull request, attendre la CI verte, puis fusionner.

## Open questions
1. Pousser la branche et lire la CI avant de fusionner dans `main` ? Recommandé : oui, car la CI n'a jamais tourné sur cette branche.
