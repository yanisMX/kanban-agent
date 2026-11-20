# 02: Clôture avec issue, annulation et file d'attente dans le tableau

Status: in-progress
Blocked by: 01
Spec stories: 8, 9, 10, 14, 45, 47, 48, 49, 50, 51, 54
Security boundary: yes

## What to build
Le tableau sait tout ce dont l'orchestrateur a besoin (section `board.py` de l'architecture) :
- une exécution s'ouvre avec son budget ;
- une clôture accepte les nouveaux statuts (`timeout` pose le badge du même nom, `cancelled` et `rate_limited` n'en posent pas), le coût estimé, une issue (`ready`, `needs_info`, `delivered`) et un commentaire, appliqués dans la même transaction, avec les permissions par acteur (seul `triage` déclare prête ou à préciser, seul `worker` livre) ;
- l'annulation : seul `user` peut ramener « À faire » une carte verrouillée « En cours », ce qui marque l'exécution « annulation demandée » ; une clôture qui trouve cette marque devient `cancelled`, sans issue ni commentaire ;
- le nettoyage clôt `cancelled` une exécution annulée restée ouverte, et compte le budget comme coût estimé ;
- `schedule` lit en une fois la carte suivante (plus petit `id`), les annulations à traiter, les exécutions en cours et la dépense depuis une date.

## Acceptance criteria
- [ ] `user` annule pendant un tri et pendant une réalisation ; la carte est « À faire », sans badge, avec son fil ; tout autre acteur, tout autre déplacement et toute modification restent refusés par le verrou
- [ ] Une réalisation close `success` avec l'issue `delivered` après une annulation est enregistrée `cancelled`, et la carte reste « À faire »
- [ ] Remettre « En cours » une carte dont l'exécution annulée est encore ouverte est refusé
- [ ] Une issue donnée par le mauvais acteur, sur le mauvais type d'exécution, avec un statut autre que `success`, ou sans commentaire quand il est requis, est refusée sans rien écrire
- [ ] `ready` laisse la carte « En cours » en phase `work` ; `needs_info` la passe « Besoin de précisions » avec le commentaire signé `triage` ; `delivered` la passe « En revue » avec le commentaire signé `worker`
- [ ] `schedule` ignore les cartes en Échec et celles qui ont une exécution ouverte, choisit le plus petit `id`, et compte dans la dépense les coûts des exécutions closes et le budget des exécutions ouvertes commencées depuis la date donnée
- [ ] Toute clôture enregistre coût et durée ; le coût estimé est relu tel quel

## Seams under test
Seams 1 et 8 de l'architecture : `Board` avec une horloge réglable et des exécutions ouvertes à la main ; `create_server(env)` pour les refus visibles par MCP (F-014).

## Notes
Critères 4, 5, 23, 25, 26, 27 de la spec. Tests verts d'avance attendus (marqueur `factory_green_ok`) : `in_progress → todo` refusé sans exécution en cours, retour « En cours » refusé tant que l'exécution annulée est ouverte. Menaces M12, M13.
