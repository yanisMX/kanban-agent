# 05: L'orchestrateur fait avancer les cartes « En cours » (le cycle)

Status: in-progress
Blocked by: 02, 03
Spec stories: 1, 3, 4, 6, 7, 8, 9, 10, 12, 13, 23, 24, 30, 32, 38, 39, 46, 54
Security boundary: yes

## What to build
Un passage de réconciliation fait converger le tableau (section `reconciler.py` et `card_files.py` de l'architecture) : il respecte la concurrence, prend la carte suivante, ouvre l'exécution sous l'acteur du profil et la lance en tâche de fond. Son résultat est revalidé ; le tri déclare la carte prête ou à préciser ; la réalisation produit `rapport.md`, le livrable Markdown et passe la carte « En revue » ; tout échec laisse un commentaire automatique fait de phrases fixes. Le dossier de chaque carte est créé, listé et conservé. La conversion PDF et Word est remplacée ici par un convertisseur factice ; la vraie arrive au ticket 07. La durée maximale, le plafond quotidien, la pause de limite d'usage et l'annulation sont au ticket 06 : ici, la boucle les ignore encore (pas de valeur par défaut qui les simule).

## Acceptance criteria
- [ ] Une carte passée « En cours » reçoit un tri au passage suivant, puis une réalisation, puis arrive « En revue » avec le résumé signé `worker`
- [ ] Une carte déjà « En cours » quand l'orchestrateur démarre est traitée
- [ ] Avec deux cartes, une seule exécution est ouverte à la fois, la plus petite `id` d'abord ; une carte en Échec n'est jamais lancée
- [ ] Les limites passées à chaque agent sont celles de son profil, plafonnées par le serveur ; le budget de carte ne baisse que celui du Rapport
- [ ] Une sortie structurée invalide, un `rapport.md` absent ou un livrable en échec donnent un Échec `error` sans déplacement
- [ ] Le commentaire d'échec donne la cause, les tours, le coût (« estimé » au pire cas) et les fichiers, sans jamais reprendre un texte d'erreur du SDK
- [ ] Une deuxième tentative retrouve les fichiers de la première
- [ ] Les refus de `start_run` et `finish_run` ne font jamais lever un passage, et les valeurs aberrantes d'un runner sont bornées avant la clôture (F-014)

## Seams under test
Seam 3 de l'architecture : `reconcile_once()` et `wait_idle()` sur un vrai tableau, `LocalCardFiles` sur un dossier temporaire, faux runner scripté et horloge réglable.

## Notes
Critères 1, 2, 4, 5, 6, 13, 14, 18, 19, 24 de la spec. Menaces M4, M14. Première moitié de l'ancien ticket 05, coupé en deux à la demande de l'utilisateur.
