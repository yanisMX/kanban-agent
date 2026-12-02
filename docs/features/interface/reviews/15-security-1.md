# Revue de sécurité 15, cycle 1

Status: clean

## Sécurité
- [minor] [hardening] app/web/static.py:20 : rendre `>` facultatif (mutation M4) laisse toute la suite verte, donc la fin exacte de la balise n'est pas vérifiée. Ce n'est pas exploitable : `index.html` vient du build et l'emplacement reste unique et dans `content`. Correctif possible : ajouter un cas de refus pour `<meta name="csp-nonce" content="__CSP_NONCE__"` sans `>`.
- [minor] [docs] docs/features/interface/architecture.md:94 : la section « Interfaces » décrit toujours la balise exacte sans barre. Seule la section « Changements d'architecture » du ticket 15 décrit le nouveau motif. Correctif : écrire « avec ou sans ` /` final » à la ligne 94.
