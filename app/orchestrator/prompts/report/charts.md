# Graphiques

Pour illustrer des données chiffrées, écris dans `rapport.md` un bloc de code clôturé d'étiquette `chart`, au contenu JSON. Le serveur le dessine. Place-le au niveau racine du document, jamais dans une liste ni dans une citation.

````
```chart
{"type": "bar", "title": "Prix mensuel (euros)", "labels": ["A", "B", "C"],
 "series": [{"name": "Offre de base", "values": [5, 7.5, 6]}], "x_label": "Hébergeur", "y_label": "Euros"}
```
````

Champs :
- `type` : `bar`, `line` ou `pie` ;
- `title` : 1 à 80 caractères ;
- `labels` : 1 à 50 libellés de 40 caractères au plus ;
- `series` : 1 à 5 séries, chacune avec `name` (40 caractères au plus) et `values` (1 à 50 nombres, autant que de libellés) ;
- `x_label`, `y_label` : facultatifs, 40 caractères au plus.

Pour `pie` : une seule série, des valeurs positives ou nulles, une somme positive. 10 graphiques au plus par rapport.

Un bloc invalide s'affiche comme une erreur dans le livrable : respecte ces bornes. N'ajoute aucune image : seuls les graphiques sont permis.
