# 05: Graphiques dans les livrables

Status: in-progress
Blocked by: 04
Spec stories: 37, 38, 39, 41, 42
Security boundary: yes

## What to build
`chart_draw` dessine les graphiques avec matplotlib dans un processus isolé (`python -I`, cwd, `HOME` et `MPLCONFIGDIR` vides, durée bornée). La conversion PDF et Word n'admet que les images dessinées pour cette conversion, par liste exacte (noms à nonce de 128 bits, dossier créé pendant la conversion). Le livrable `md` devient un `livrable.md` dérivé, servi par la route du livrable.

## Acceptance criteria
- [ ] Un graphique valide apparaît en image dans le PDF et dans le Word, en tableau dans `livrable.md`
- [ ] Un lien d'image écrit par l'agent, même vers un fichier déposé sous le nom d'un graphique, n'apparaît pas dans le livrable
- [ ] Le dessin n'exécute aucun code de l'agent, ne lit aucune configuration du dossier (R-001) et est tué au dépassement de durée
- [ ] La route du livrable en `md` sert `livrable.md` (changement de spec, story 38)
- [ ] Retirer la liste exacte des images admises rend un test rouge (F-016)
- [ ] Tous les tests existants passent

## Seams under test
`convert_report` sur un dossier temporaire ; la route du livrable par `create_app` (F-014).

## Notes
Critères 19 à 22. durcissement-4 est fusionné (`33df259`) : partir de `_convert`/`_run` et du filtre en deux passes tels qu'ils sont (architecture, « `conversion.py` » et « `no_images.lua` »). Tests existants à re-viser vers `livrable.md` : liste exacte dans l'architecture (dont quatre tests de 404 qui resteraient verts pour une mauvaise raison, F-016).
