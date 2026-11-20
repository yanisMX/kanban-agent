# 07: Conversion isolée du rapport en PDF et Word

Status: in-progress
Blocked by: 05
Spec stories: 33, 34, 35
Security boundary: yes
Kind: tooling

## What to build
Le rapport est converti par pandoc en bac à sable, sans contenu brut ni image, puis par Typst limité au dossier de la carte pour le PDF (section `conversion.py` et « Conversion dans l'image et la CI » de l'architecture). Sans shell, avec un environnement sans secret, une durée bornée et des fichiers écrits par renommage. Pandoc et Typst sont installés, versions et empreintes épinglées pour x86_64, dans l'image Docker et dans la CI, à partir d'une seule source de versions. La conversion réelle remplace le convertisseur factice dans l'adaptateur de fichiers.

## Acceptance criteria
- [ ] Un Markdown sain donne un `.docx` et un `.pdf`
- [ ] Un Markdown hostile (`\input`, LaTeX brut, HTML brut, bloc Typst brut, image hors dossier ou réseau) donne un livrable sans le contenu visé, en Word comme en PDF (vérifié sur le `.typ` intermédiaire et par la compilation `--root`)
- [ ] Une conversion qui dépasse sa durée est tuée et lève `ConversionError`, qui donne un Échec `error`
- [ ] Les versions et empreintes de pandoc et Typst concordent entre l'image et la CI

## Seams under test
Seam 6 de l'architecture : `convert_report` avec les vrais pandoc et Typst sur un dossier temporaire.

## Notes
Critères 14 et 16 de la spec. Prérequis : pandoc et Typst installés sur le Mac (fait : Homebrew, pandoc 3.14, Typst 0.15.1). Les tests vérifient un comportement, jamais une sortie octet pour octet (question tranchée 1). Menaces M7, M8. F-012 : modifie la CI et le `Dockerfile`.
