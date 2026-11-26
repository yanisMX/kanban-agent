# Architecture : Kanban agentique, étape 4 (le relecteur)

Status: approved
Spec : [spec.md](spec.md) ; décisions : [decisions.md](decisions.md) (Q1 à Q11) ; architecture de l'étape 3 : [../kanban-etape-3-agents/architecture.md](../kanban-etape-3-agents/architecture.md) (seams, menaces M1 à M16) ; architecture du projet : [../../architecture.md](../../architecture.md) ; langue du domaine : [GLOSSARY.md](../../../GLOSSARY.md)

Vocabulaire employé ici (écrit dans le glossaire au ticket 11) :
- **Relecture** : une exécution du **juge** (`kind = "review"`, acteur `reviewer`), qui regarde le rendu du livrable et rend un **verdict**.
- **Juge** : l'agent de relecture (Sonnet, aucun outil). Il ne valide rien : il critique.
- **Retouche** : une réalisation relancée sur les critiques d'une relecture. Distincte de la **correction**, qui suit un **rejet** de l'utilisateur. Le cœur compte les deux à part : `retouch_count` (retouches du cycle, 2 au plus) et `revision_count` (rejets, 3ᵉ → Échec).
- **Phase `review`** : troisième phase d'une carte « En cours », après `triage` et `work`.
- **Bloc de graphique** : un bloc de code clôturé d'étiquette `chart`, au contenu JSON, écrit par l'agent dans `rapport.md` et dessiné par le serveur.
- **Livrable dérivé** : pour le format `md`, le fichier servi (`livrable.md`) est produit par le serveur depuis `rapport.md` (graphiques en tableaux) ; `rapport.md` reste la source de l'agent, jamais modifiée.

## Plan

Pas de nouveau seam ni de nouvel adaptateur de port : le juge est un troisième profil derrière le même `AgentRunner`, la relecture une troisième phase de la même réconciliation, et le cœur porte toutes les règles nouvelles (issues du juge, plafond de retouches, échec du juge sans badge, « Terminé » réservé à `user`). Deux modules nouveaux, pour les graphiques : `charts` (pur : lecture, validation, réécriture du Markdown) et `chart_draw` (script de dessin matplotlib, lancé dans un processus isolé par la conversion).

```
reconcile_once()                                                   app/orchestrator/reconciler.py (pur)
  ├─ Board.schedule → carte suivante ; profil = PROFILES[card.stage]  triage | work | review (nouveau)
  ├─ phase work   : Rapport ─▶ files.deliver ─▶ finish_run(outcome="delivered")  → reste « En cours », phase review
  ├─ phase review : files.review_material(card, fmt)  ─▶ rapport.md, chart_notes, pages PNG (rendu Typst, ≤ 10)
  │                 AgentRequest(images=pages) ─▶ AgentRunner (SdkRunner : entrée en flux, blocs image)
  │                 ReviewResult revalidé ─▶ review_comment(...) ─▶ finish_run(outcome="satisfied"|"needs_fixes", comment)
  │                 le cœur décide : « En revue », ou phase work + retouche + 1 (plafond 2)
  └─ juge en échec : finish_run(status=failed|timeout|…, comment="Relecture impossible : …") → « En revue », sans badge

LocalCardFiles.deliver(card, fmt)                                  app/orchestrator/card_files.py
  ├─ md        : charts.expand_charts(target="table") ─▶ livrable.md (dérivé)
  └─ pdf, docx : convert_report ─▶ charts.expand_charts(target="image", nonce)
                                   ─▶ chart_draw (python -I, matplotlib Agg, cwd et HOME vides) ─▶ PNG dans <carte>/.graphiques-<nonce>/
                                   ─▶ pandoc --sandbox + no_images.lua (images admises = liste exacte, KANBAN_IMAGES)
                                   ─▶ Typst --root <carte> (PDF) | docx (images insérées par le filtre dans la mediabag)
```

Le cœur (`model`, `errors`, `board`) reste pur ; `charts` rejoint le noyau pur de l'orchestrateur ; `chart_draw` est le seul module qui importe `matplotlib` (contrats au ticket 01).

### Seams retenus (spec, « Testing Decisions » : les mêmes qu'à l'étape 3)

| Seam | Adaptateurs | Ce qui change |
|------|-------------|---------------|
| Port `AgentRunner` | `SdkRunner`, faux runner scripté | `AgentRequest.images` ; `kind = "review"` ; le faux runner gagne une étape `review`. |
| Horloge injectée | `datetime.now(UTC)`, `FakeClock` | Rien. |
| `Orchestrator.reconcile_once()` + `wait_idle()` | — | Cycles livraison → relecture → retouche → relecture → « En revue ». |
| Port `CardFiles` | `LocalCardFiles` sur `tmp_path` | Méthode `review_material` ; `LocalCardFiles(render=...)` injectable comme `convert=`. |
| Convertisseur et rendu des pages (`convert=`, `render=`) | `convert_report`, `render_pages` ; faux en test d'orchestrateur | `render_pages` nouveau, même famille que `convert_report`. |
| `query` du SDK (`SdkRunner(query=...)`) | `claude_agent_sdk.query`, faux flux | Le faux `query` lit l'itérable du prompt (blocs image). |

`charts` n'est pas un seam : c'est un module pur, testé par son interface (deux fonctions) et appelé directement par les adaptateurs.

### Fichiers touchés (liste fermée)

Le garde-fou refuse tout fichier source absent de cette liste ; un écart est noté dans « Changements d'architecture ».

| Fichier | Nature | Ticket |
|---------|--------|--------|
| `app/kanban/model.py` | modifié : `Stage` + `review`, `RunOutcome` + `satisfied`/`needs_fixes`, `CardDraft.retouch_count`, `MAX_RETOUCHES` | 00 |
| `app/kanban/errors.py` | modifié : docstring de `ActorNotAllowed` (issues du juge, « Terminé ») | 00 |
| `app/orchestrator/ports.py` | modifié : `AgentRequest.images`, `ReviewMaterial`, `CardFiles.review_material` | 00 |
| `app/orchestrator/results.py` | modifié : `Critique`, `ReviewResult` (00, sans validateur) ; validateur et `review_comment` (07) | 00, 07 |
| `app/orchestrator/profiles.py` | modifié : profil `review` | 00 |
| `app/orchestrator/card_files.py` | modifié : squelette `review_material` (00) ; `livrable.md`, graphiques en tableau (05) ; `render=`, `review_material` (06) | 00, 05, 06 |
| `app/orchestrator/charts.py` | **nouveau** (créé vide au 01, rempli au 04) | 01, 04 |
| `app/orchestrator/chart_draw.py` | **nouveau** (créé vide au 01, rempli au 05) | 01, 05 |
| `pyproject.toml` (`[project].dependencies`, `[tool.importlinter]`), `requirements.txt`, `uv.lock` | modifiés : `matplotlib` épinglé, contrats | 01 (`Kind: tooling`, F-012) |
| `app/kanban/sqlite_store.py` | modifié : schéma v3, migrations v2 → v3 et v1 → v3 | 02 |
| `app/kanban/board.py` | modifié : règles du juge, « Terminé », retouches (03) ; `delivered` → phase `review` (09) | 03, 09 |
| `app/orchestrator/conversion.py` | modifié : graphiques dessinés, images admises (05) ; `render_pages` (06) | 05, 06 |
| `app/orchestrator/no_images.lua` | modifié : images admises par liste exacte, insertion dans la mediabag pour le Word | 05 |
| `app/orchestrator/prompts.py` | modifié : `system_prompt("review", …)`, `review_message` | 07 |
| `app/orchestrator/prompts/review.md`, `prompts/report/review_grid.md`, `prompts/report/charts.md` | **nouveaux** (contenu) | 07 |
| `app/orchestrator/prompts/report/role.md` | modifié : règle de la retouche | 07 |
| `app/orchestrator/sdk_runner.py` | modifié : images jointes par l'entrée en flux | 08 |
| `app/orchestrator/reconciler.py` | modifié : phase `review`, commentaires du juge, échecs du juge, orphelin `review` | 09, 10 |
| `docs/architecture.md`, `GLOSSARY.md`, `docs/features/kanban-vision/spec.md`, `README.md` | docs | 11 |
| Tests | nouveaux : `tests/test_charts.py`, `tests/test_kanban_review.py`, `tests/test_orchestrator_review.py` ; étendus : `test_kanban_migration.py`, `test_kanban_moves.py`, `test_kanban_mcp.py`, `test_kanban_update.py`, `test_conversion.py`, `test_orchestrator_card_files.py`, `test_deliverable.py`, `test_prompts.py`, `test_sdk_runner.py`, `test_orchestrator_cycle.py`, `test_orchestrator_guards.py`, `test_server_orchestrator.py`, `test_kanban_outcomes.py`, `test_kanban_runs.py`, `test_kanban_contracts.py`, `test_deploy.py` ; aide `tests/orchestrator_fakes.py` | 01 à 10 |

Inchangés : `app/kanban/mcp_server.py` (six outils ; `retouch_count` apparaît dans les cartes renvoyées), `guard.py`, `http_app.py` (le nettoyage au démarrage appelle déjà `recover_interrupted_runs`), `app/server.py` (`LocalCardFiles` garde ses défauts), `deliverable_http.py` (le nom du fichier vient de `files.deliverable`), `path_guard.py` (le juge n'a aucun outil), `Dockerfile` (matplotlib arrive par `requirements.txt`, roues avec FreeType et polices DejaVu), `.github/workflows/ci.yml` (`uv sync` lit `uv.lock`), `Makefile`, `.gitleaks.toml`, `docker-compose.yml`, `Caddyfile`.

### Tickets proposés (écrits ensuite par la session principale avec to-tickets)

| # | Ticket | Kind | Stories | Critères | Security boundary | Blocked by |
|---|--------|------|---------|----------|-------------------|------------|
| 00 | Types : phase `review`, issues du juge, `retouch_count`, `MAX_RETOUCHES`, `AgentRequest.images`, `ReviewMaterial`, `CardFiles.review_material` (squelette dans `LocalCardFiles`), `Critique`/`ReviewResult` (champs bornés, sans validateur), profil `review` | prep | 8, 9, 11, 12 | — | no | None |
| 01 | Outillage des graphiques : `matplotlib` épinglé (`pyproject.toml`, `requirements.txt`, `uv.lock`) ; `charts.py` et `chart_draw.py` créés (docstring et fonctions `raise NotImplementedError`) **à l'étape code**, dans le même commit que les contrats import-linter | tooling | 37 | 22 (contrats) | no | None |
| 02 | Schéma v3 : colonne `retouch_count`, phase `review` admise par la contrainte ; migrations v2 → v3 et v1 → v3 en une transaction | feature | 21, 22 | 24 | **yes** | 00 |
| 03 | Cœur, règles du juge : issues `satisfied`/`needs_fixes` (acteur `reviewer`, exécution `review`, plafond de 2 retouches), échec d'une relecture → « En revue » sans badge, nettoyage d'une relecture interrompue, « Terminé » réservé à `user`, `retouch_count` remis à 0 à chaque entrée « En cours » | feature | 19, 20, 21, 22, 24, 25, 28, 29, 32, 34, 35 | 10, 15, 18 ; 7, 9, 12, 14 côté cœur | **yes** | 02 |
| 04 | Graphiques, cœur pur : `ChartSpec` (types, bornes), `expand_charts` (repérage des blocs, image, tableau Markdown, message d'erreur à l'emplacement, notes pour le juge) | feature | 36, 38, 39, 40 | 19, 20 côté pur | **yes** | 01 |
| 05 | Graphiques dans les livrables : `chart_draw` (matplotlib, processus isolé), conversion PDF/Word avec images admises par liste exacte, `livrable.md` dérivé, route du livrable en `md` | feature | 37, 38, 39, 41, 42 | 19, 20, 21, 22 | **yes** | 04 (et durcissement-4 fusionné) |
| 06 | Matière du juge : `render_pages` (Typst en PNG, 10 pages, 100 ppi, dossier temporaire hors de la carte), `LocalCardFiles.review_material` (rapport borné, notes de graphiques, pages ; rien pour `md`) | feature | 3, 4, 5, 7 | 2 côté fichiers | **yes** | 05 |
| 07 | Prompts et résultat du juge : `review.md`, `report/review_grid.md`, `report/charts.md`, `report/role.md` (retouche), `system_prompt("review")`, `review_message` (carte, fil, rapport échappés), validateur de `ReviewResult`, `review_comment` | feature | 2, 6, 8, 9, 10, 13, 14, 15, 16, 43 | 3, 5, 6, 23 | **yes** | 00 |
| 08 | Adaptateur SDK : images en blocs `image` par l'entrée en flux (un seul message), sans changement pour tri et Rapport ; options du juge (aucun outil, aucun MCP, aucun réglage) | feature | 3, 11, 12 | 4 ; 2 côté SDK | **yes** | 00 |
| 09 | Orchestrateur, le cycle de relecture : `delivered` → phase `review` (cœur), lancement du juge, matière jointe, commentaire `reviewer`, verdicts, retouches, plafond, rejet puis nouveau cycle, refus de `finish_run` par l'orchestrateur (F-014) | feature | 1, 6, 14, 15, 16, 17, 18, 19, 20, 23, 26, 33, 34 | 1, 2, 5, 6, 7, 8, 9, 10, 11, 13 | **yes** | 03, 06, 07, 08 |
| 10 | Orchestrateur, les garde-fous du juge : plantage, sortie invalide, durée, tours, budget → « Relecture impossible : <cause> » ; annulation pendant la relecture et sa course ; orphelin `review` ; redémarrage ; plafond quotidien avant relecture et retouche ; limite d'usage puis reprise | feature | 24, 25, 27, 28, 29, 30, 31 | 12, 14, 15, 16, 17 | **yes** | 09 |
| 11 | Documentation : `docs/architecture.md`, `GLOSSARY.md`, story 26 et critère 4 de la vision, `README.md` (pourquoi le juge n'est ni l'orchestrateur ni le valideur final) | docs | 45 | 25 | no | 10 |

Le critère 26 (production) se vérifie après déploiement, hors ticket ; il valide aussi l'envoi réel des images par le CLI (non testable en CI).

Chemin critique : 00 → 02 → 03 → 09 → 10 → 11, et 01 → 04 → 05 → 06 → 09. 07 et 08 ne dépendent que de 00 et peuvent avancer en parallèle.

Pourquoi ce découpage :
- **01 crée les modules à l'étape code.** Le test de durcissement-4 `test_every_orchestrator_module_but_the_sdk_adapter_is_under_the_sdk_contract` exige que tout module de `app/orchestrator/` (sauf `sdk_runner`) figure dans le contrat du SDK. Un squelette `charts.py` posé à l'étape tests (ou au ticket de préparation) casserait ce test existant, ce que le garde-fou refuse ; et import-linter refuse un contrat qui cite un module absent. Module et contrat arrivent donc ensemble, à l'étape code d'un ticket `tooling`. Les tests rouges du 01 lisent `pyproject.toml` et `requirements.txt` (texte), sans importer les modules.
- **Le passage `delivered` → phase `review` est au 09, pas au 03.** Avant le 09, l'orchestrateur ne sait pas lancer le juge : faire basculer la livraison plus tôt laisserait tous les tests de cycle de l'étape 3 tourner sur un faux juge (l'étape `work` du faux runner), au résultat imprévisible. Le 03 pose les règles additives du juge, testées sur des exécutions `review` ouvertes à la main ; le 09 bascule la livraison et met à jour, dans son étape tests, les tests de cycle qui attendaient « En revue » juste après la livraison.
- 05 et 06 sont séparés : l'un produit les livrables, l'autre la matière du juge ; 06 réutilise la source Typst du 05.

### Tests existants dont l'attente change (spec, pas affaiblissement)

F-002 interdit d'affaiblir un test ; ces changements suivent un changement de comportement voulu par la spec. Chaque ticket les fait à son étape tests et cite la story dans son rapport ; le reviewer vérifie qu'aucune autre assertion ne bouge.

| Ticket | Tests | Nouvelle attente |
|--------|-------|------------------|
| 02 | `test_kanban_migration.py` : `user_version == 2` (lignes des tests `…_opens_in_v2…`, `…_keeps_working`, `test_reopening_a_v2_database_changes_nothing`, `test_a_new_database_is_created_in_v2`) ; `test_a_future_schema_version_is_refused_without_any_change` paramétré `[3, 99]` avec `"2" in message` | `user_version == 3` ; paramètres `[4, 99]` et `"3" in message` (story 21, critère 24) |
| 03 | `test_kanban_runs.py::test_recover_fails_every_running_run_and_marks_cards_interrupted` (une exécution `review` y reçoit le badge `interrupted`) | l'exécution `review` est close `failed` sans badge (story 29) ; la partie `work` est inchangée |
| 03 | Messages qui listent les issues permises (`Valeurs permises : ready, needs_info, delivered`), s'ils sont comparés en entier | liste à cinq issues |
| 05 | `test_deliverable.py` (fichier fusionné de durcissement-4) : `test_deliverable_is_served_as_an_attachment_with_its_type[md]`, `test_no_query_parameter_changes_what_is_served`, `test_an_empty_deliverable_is_served_empty` (écrivent `rapport.md` et attendent 200) ; `test_a_symlinked_deliverable_pointing_outside_is_404`, `test_a_deliverable_replaced_by_a_link_after_the_check_is_404[md]`, `…_by_a_directory_…`, `…_by_a_fifo_…` (format `md`) ; `test_orchestrator_card_files.py::test_deliver_markdown_needs_a_regular_report` (`deliverable(1, "md") == rapport.md`) | le fichier préparé ou attendu est `livrable.md` (story 38). Les quatre tests de 404 resteraient verts sans changement, mais pour une mauvaise raison (`livrable.md` absent) : ils doivent viser `livrable.md` pour prouver encore le refus du lien, du dossier et du FIFO (F-016). `test_server_orchestrator.py` (`served.content.startswith(b"# Rapport")`) reste vert : sans bloc de graphique, `livrable.md` est identique octet pour octet à `rapport.md`. |
| 07 | `test_prompts.py` : le dictionnaire `FILES` (prompts écrits par `write_prompts`) ne contient pas les trois nouveaux fichiers ; `load_prompts` les exigeant, tous les tests qui passent par `make_prompts` lèveraient `PromptsMissing` | `FILES` gagne `review.md`, `report/review_grid.md`, `report/charts.md` (aide de test, aucune assertion modifiée) ; les tests paramétrés sur `sorted(FILES)` couvrent alors aussi leur absence |
| 09 | `test_kanban_outcomes.py::test_delivered_moves_the_card_to_review_…` et ceux qui attendent `in_review` après `delivered` ; tests de `test_orchestrator_cycle.py`, `test_orchestrator_guards.py`, `test_server_orchestrator.py` qui attendent « En revue » après une seule réalisation ; `test_server_orchestrator.py::test_a_card_moved_in_progress_through_mcp_is_processed_by_the_server` (`[r.kind for r in runner.requests] == ["triage", "work"]`) | `delivered` laisse la carte `in_progress`, phase `review` ; « En revue » après un jugement `satisfied` (le faux runner répond `satisfied` par défaut) ; types reçus `["triage", "work", "review"]` ; dépenses et commentaires comptent le juge (stories 1, 33). Aides : `FakeRunner` choisit aujourd'hui son étape par `request.kind == "triage"` sinon `work` : il gagne `review=` et route `kind == "review"` vers elle ; `make_env` gagne `render=` (faux rendu par défaut, une page PNG fixe), sinon `test_conversion_is_asked_for_the_card_format_and_card_goes_in_review` (`pdf`, faux `convert`) lancerait le vrai Typst pour le juge |

### Correspondance des stories

| Stories | Module |
|---------|--------|
| 1, 33 | `board.finish_run` (`delivered` → phase `review`), `reconciler` (profil `review`) |
| 2, 13, 43 | `prompts` et fichiers `prompts/review.md`, `report/review_grid.md`, `report/charts.md`, `report/role.md` |
| 3, 4, 5, 7 | `conversion.render_pages`, `card_files.LocalCardFiles.review_material` ; `sdk_runner` (images) |
| 6 | `Prompts.review_message` |
| 8, 9, 10 | `results.ReviewResult`, `results.Critique` ; `reconciler` (invalide → échec du juge) |
| 11, 12 | `profiles.PROFILES["review"]`, `sdk_runner.build_options` |
| 14, 15, 16 | `results.review_comment`, `board.finish_run(comment=...)` sous `reviewer` |
| 17, 18 | `board.finish_run` (`needs_fixes` → phase `work`), `reconciler` (relance), `card_files.deliver` |
| 19, 20, 21 | `board.finish_run` (`MAX_RETOUCHES`) |
| 22, 34, 35 | `board.move_card` (`retouch_count = 0`, `revision_count` inchangé) |
| 23 | `reconciler` (budget par exécution, inchangé) |
| 24, 25 | `board.finish_run` (exécution `review` en échec → « En revue », sans badge) ; `reconciler` (« Relecture impossible : … ») |
| 26 | `board.finish_run` (exécution `work` en échec : badge, inchangé) |
| 27, 28 | `board.move_card` (exception au verrou), `board.finish_run` (course), `reconciler._cancel` |
| 29 | `board.recover_interrupted_runs` |
| 30, 31 | `reconciler` (plafond quotidien, pause), inchangés et appliqués au profil `review` |
| 32 | `board.move_card` (« Terminé » réservé à `user`) |
| 36, 38, 39, 40 | `charts.ChartSpec`, `charts.expand_charts` |
| 37, 42 | `chart_draw` (processus isolé), `conversion` |
| 41 | `no_images.lua` (liste exacte), `conversion` (nonce, dossier aléatoire) |
| 44 | Critère de production, hors CI |
| 45 | Ticket 11 |

## Interfaces

Formes de décision ; les noms privés restent libres.

### `app/kanban/model.py` (ticket 00)

```python
Stage = Literal["triage", "work", "review"]
RunOutcome = Literal["ready", "needs_info", "delivered", "satisfied", "needs_fixes"]
MAX_RETOUCHES: Final = 2  # retouches par cycle ; constante sans appel (garde-fou du prep)


class CardDraft(BaseModel):  # champ ajouté, avec valeur par défaut (sqlite_store ne le lit qu'au 02)
    retouch_count: int = 0  # retouches du cycle en cours, 0 à MAX_RETOUCHES
```

`RunKind` contient déjà `review` (étape 3). Effet visible du 00 : les cartes renvoyées par MCP portent `retouch_count` (ajout seul).

### `app/kanban/board.py` (tickets 03, 09)

Aucune signature ne change ; les règles nouvelles :

**`move_card(actor, card_id, status)`**
- `status == "done"` et `actor != "user"` → `ActorNotAllowed("Seul l'utilisateur passe une carte en done.")`, contrôle d'acteur fait avant la transaction (après la validation du statut) : refus identique par stdio (`KANBAN_ACTOR`), par appel direct et pour l'orchestrateur. Par HTTP, seul le jeton `user` existe.
- Toute entrée vers `in_progress` (depuis `todo`, `needs_info`, `in_review` ou par acquittement) remet `retouch_count = 0`. La phase reste celle de l'étape 3 (`work` après un rejet, `triage` sinon). `revision_count` garde sa règle (3ᵉ rejet → Échec `too_many_rejections`).
- L'annulation (exception au verrou : `user`, `in_progress` → `todo`) vaut pour la phase `review` sans changement de code.

**`finish_run(...)`**, contrôles avant transaction :
- `satisfied` et `needs_fixes` exigent `actor == "reviewer"` (`ActorNotAllowed`) et `status == "success"` ; `needs_fixes` exige un `comment` (comme `needs_info` et `delivered`). `satisfied` l'accepte sans l'exiger ; l'orchestrateur en passe toujours un (critère 6).
- Dans la transaction : `satisfied`/`needs_fixes` exigent `run.kind == "review"` (`InvalidInput` sinon), `delivered` toujours `kind == "work"`.

Application, dans la même transaction, après la règle d'annulation de l'étape 3 (une annulation demandée change la clôture en `cancelled`, sans issue ni commentaire : critère 14) :

| Clôture | Effet sur la carte |
|---------|--------------------|
| `delivered` (ticket 03 : inchangé) | « En revue », phase vide |
| `delivered` (ticket 09) | reste `in_progress`, phase `review` |
| `satisfied` | « En revue », phase vide |
| `needs_fixes`, `retouch_count < MAX_RETOUCHES` | reste `in_progress`, phase `work`, `retouch_count + 1` |
| `needs_fixes`, `retouch_count == MAX_RETOUCHES` | « En revue », phase vide, `retouch_count` inchangé |
| exécution `review` en `failed`, `budget_exceeded`, `max_turns`, `timeout` | **aucun badge** ; si la carte est `in_progress` : « En revue », phase vide |
| exécution `review` en `rate_limited` | aucun badge, carte inchangée (phase `review`) : rejugée après la pause |
| exécution `work` ou `triage` en échec | badge, comme à l'étape 3 (story 26) |

Le `comment`, s'il est donné, est écrit sous `actor` dans la même transaction. Le statut et le coût de l'exécution sont enregistrés tels quels (story 25).

**`recover_interrupted_runs(actor)`** : une exécution `review` restée `running`, sans annulation demandée, est close `failed` au coût de son budget (estimé), **sans badge** ; si sa carte est `in_progress`, elle passe « En revue », phase vide, avec le commentaire fixe « Relecture interrompue : le serveur a redémarré pendant la relecture ; le livrable n'a pas été relu. », signé `reviewer` (auteur fixé par le cœur, quel que soit `actor`). Les autres exécutions gardent la règle de l'étape 3.

**`update_card`** : `retouch_count` reste hors de `_EDITABLE` (refus existant, test vert d'avance).

### `app/kanban/sqlite_store.py` (ticket 02)

`open_board(database, *, clock=None) -> Board` inchangé. Schéma v3 (`user_version = 3`), voir « Données ». À l'ouverture :
- `user_version = 0` sans table : schéma v3 direct ; avec tables : `SchemaVersionError` (inchangé) ;
- `user_version = 1` : migration v1 → v2 puis v2 → v3, **dans la même transaction** ;
- `user_version = 2` : migration v2 → v3 (reconstruction de `cards`, seule façon de changer une contrainte `CHECK`) : `foreign_keys = OFF` hors transaction, `BEGIN IMMEDIATE`, version relue sous verrou, `cards_v3` créée, copie de toutes les colonnes avec `retouch_count = 0`, `DROP TABLE cards`, renommage, `foreign_key_check` vide sinon `ROLLBACK`, `user_version = 3`, `COMMIT`, `foreign_keys = ON` ;
- `user_version = 3` : rien ; au-delà : `SchemaVersionError`.
`runs` et `comments` ne changent pas (`kind` admet déjà `review`). `_card` lit `retouch_count`, `insert_card` et `save_card` l'écrivent.

### `app/orchestrator/ports.py` (ticket 00)

```python
@dataclass(frozen=True)
class AgentRequest:
    kind: Stage  # "triage" | "work" | "review"
    ...  # champs de l'étape 3 inchangés
    images: tuple[bytes, ...] = ()  # PNG joints au message utilisateur ; () pour le tri et le Rapport


@dataclass(frozen=True)
class ReviewMaterial:
    """Ce que voit le juge, préparé par le serveur ; tout son contenu vient de l'agent : non fiable."""

    report: str  # rapport.md, tronqué à 50 000 caractères (mention « [… rapport tronqué] »)
    chart_notes: tuple[str, ...]  # une ligne par bloc de graphique : dessiné, ou raison du refus
    pages: tuple[bytes, ...]  # PNG des premières pages du rendu Typst ; () pour md


class CardFiles(Protocol):  # méthode ajoutée
    async def review_material(self, card_id: int, fmt: OutputFormat) -> ReviewMaterial:
        """Matière du juge ; lève `DeliveryError` (rapport absent ou irrégulier, rendu en échec)."""
```

### `app/orchestrator/results.py` (tickets 00, 07)

```python
class Critique(BaseModel):           # extra="forbid", str_strip_whitespace=True
    location: str = Field(min_length=1, max_length=200)    # page ou section
    problem: str = Field(min_length=1, max_length=1_000)
    fix: str = Field(min_length=1, max_length=1_000)       # correction attendue

class ReviewResult(BaseModel):       # extra="forbid"
    verdict: Literal["satisfied", "needs_fixes"]
    critiques: list[Critique] = Field(max_length=5)
    # validateur (ticket 07) : needs_fixes → 1 à 5 critiques ; satisfied → liste vide

def review_comment(result: ReviewResult, *, retouch_count: int) -> str      # ticket 07
```

`review_comment`, pure, compose le commentaire signé `reviewer` :
- `satisfied` : « Relecture satisfaisante : aucune retouche demandée. »
- `needs_fixes`, `retouch_count < MAX_RETOUCHES` : « Relecture : retouche demandée (k sur 2). » puis une ligne par critique : `n. [location] problem — Correction attendue : fix`, avec `k = retouch_count + 1` ;
- `needs_fixes` au plafond : « Relecture : plafond de 2 retouches atteint ; critiques restantes, à traiter par l'utilisateur : » puis les critiques.
Le texte des critiques n'est jamais interprété ; il est borné : une ligne peut atteindre 2 230 caractères, donc `review_comment` coupe chaque ligne pour tenir sous la limite de 10 000 du commentaire (voir « Changements d'architecture », ticket 07). Le cœur reste seul juge de la suite : `retouch_count` sert seulement à la formulation, lue sur la carte verrouillée pendant l'exécution.

### `app/orchestrator/profiles.py` (ticket 00)

```python
"review": {
    "kind": "review", "actor": "reviewer", "model": "claude-sonnet-5-5", "tools": (),
    "max_run_seconds": 120.0, "max_turns": 3, "max_budget_usd": 0.15,
    "card_budget_applies": False, "result_model": ReviewResult,
}
```

Les limites du serveur (`MAX_TURNS`, `MAX_BUDGET_USD`) le plafonnent comme les autres ; le budget de la carte ne s'applique pas (Q7). `adaptive_thinking` reste faux pour le juge (règle de l'étape 3 : `work` et `in_depth` seulement).

### `app/orchestrator/charts.py` (tickets 01, 04), pur

```python
class Series(BaseModel):             # extra="forbid", str_strip_whitespace=True
    name: str                        # 1 à 40 caractères, sans caractère de contrôle
    values: list[float]              # StrictInt | StrictFloat, finis, |v| ≤ 1e12 ; 1 à 50 valeurs

class ChartSpec(BaseModel):          # extra="forbid", str_strip_whitespace=True
    type: Literal["bar", "line", "pie"]
    title: str                       # 1 à 80 caractères, sans caractère de contrôle
    labels: list[str]                # 1 à 50, chacun 1 à 40 caractères, sans caractère de contrôle
    series: list[Series]             # 1 à 5 ; chaque série a autant de valeurs que de libellés
    x_label: str | None = None       # 40 caractères au plus
    y_label: str | None = None
    # pie : exactement 1 série, valeurs ≥ 0, somme > 0

@dataclass(frozen=True)
class ChartImage:
    name: str                        # chemin relatif à la carte : ".graphiques-<nonce>/<n>.png"
    spec: ChartSpec

@dataclass(frozen=True)
class ChartExpansion:
    markdown: str                    # Markdown réécrit (copie de travail ; rapport.md n'est jamais touché)
    images: tuple[ChartImage, ...]   # graphiques à dessiner (vide pour target="table")
    notes: tuple[str, ...]           # une ligne par bloc : « Graphique n (ligne L) : barres, 3 séries » ou la raison du refus

MAX_CHARTS: Final = 10
MAX_CHART_SOURCE: Final = 20_000     # caractères du contenu d'un bloc

def expand_charts(markdown: str, *, target: Literal["image", "table"], nonce: str) -> ChartExpansion
```

Règles de `expand_charts` :
- **Repérage** : ligne par ligne, à la manière de CommonMark pour les blocs clôturés : une clôture ouvrante est une ligne de 0 à 3 espaces puis au moins trois `` ` `` ou `~` ; elle se ferme par une ligne du même caractère, au moins aussi longue. Seuls les blocs dont l'étiquette (première chaîne d'information, après retrait des espaces) vaut exactement `chart` sont traités ; un bloc `chart` à l'intérieur d'un autre bloc clôturé n'en est pas un. Un bloc `chart` non fermé court jusqu'à la fin du document (comme dans CommonMark) et est invalide. Les blocs dans une liste ou une citation ne sont pas repérés (restent du code) ; le prompt le dit.
- **Validation** : contenu de plus de `MAX_CHART_SOURCE` caractères → invalide sans analyse ; sinon `ChartSpec.model_validate_json`. Au-delà de `MAX_CHARTS` blocs, les suivants sont invalides (« trop de graphiques, 10 au plus »).
- **Remplacement**, à la place exacte du bloc, entouré de lignes vides :
  - `target="image"`, valide : `![Graphique n](.graphiques-<nonce>/<n>.png)` (texte alternatif fixe : aucun texte de l'agent n'entre dans le Markdown produit par le serveur ; le titre est dessiné dans l'image) ;
  - `target="table"`, valide : le titre en gras puis un tableau Markdown (première colonne : `x_label` ou vide, une colonne par série ; nombres au format `g`) ; chaque texte de l'agent est échappé en préfixant toute ponctuation ASCII d'une barre oblique inverse (`|`, `\`, `*`, `_`, `` ` ``, `<`, `>`, `[`, `]`, `#`…), ce qui neutralise tableau, HTML et liens ;
  - invalide : `> **Graphique n non dessiné** : <raison>.` La raison est une phrase fixe par type d'erreur, plus au plus trois chemins de champ Pydantic réduits à `[A-Za-z0-9_.]` et coupés à 40 caractères : aucune valeur de l'agent n'est recopiée.
- `nonce` : 32 caractères hexadécimaux fournis par l'appelant (`secrets.token_hex(16)` dans la conversion) ; la fonction ne tire rien au hasard, les tests passent un nonce fixe.
- La sortie Markdown n'est jamais passée à un interpréteur : elle va à pandoc (filtre compris) ou devient `livrable.md`, servi en pièce jointe.

### `app/orchestrator/chart_draw.py` (tickets 01, 05)

Script autonome, lancé par la conversion : `python -I <chemin du paquet>/chart_draw.py <dossier de sortie>`. Il n'importe que la bibliothèque standard et `matplotlib` (aucun module `app` : `-I` retire du chemin le dossier du script et le dossier courant).

```python
def draw(spec: Mapping[str, Any], target: Path) -> None   # une figure, PNG 1200 × 675 (8 × 4,5 pouces à 150 ppp)
def main(argv: Sequence[str], stdin: IO[str]) -> int      # 0 si tout est dessiné, 1 sinon (message court sur stderr)
```

- Entrée sur stdin : `{"charts": [{"file": "<n>.png", "spec": {...}}]}`, produite par la conversion depuis des `ChartSpec` déjà validés (`model_dump`). `file` doit correspondre à `^[0-9]{1,2}\.png$`, sinon refus ; écriture sous le dossier de sortie seulement.
- `matplotlib.use("Agg")` avant tout autre import de matplotlib ; API objet (`Figure`, `FigureCanvasAgg`), jamais `pyplot`.
- Tout texte de l'agent (titre, libellés, noms de séries, axes) passe par `Text(..., parse_math=False)` ou équivalent : aucun `mathtext`, jamais `usetex`.
- Lancement par la conversion : `asyncio.create_subprocess_exec(sys.executable, "-I", <script>, <dossier>)`, `cwd` = dossier temporaire vide hors de la carte, environnement réduit à `PATH`, `HOME` et `MPLCONFIGDIR` = ce dossier vide, `MPLBACKEND=Agg`, `LANG=C.UTF-8` ; durée comprise dans le `timeout` de la conversion, processus tué au dépassement ou à l'annulation (R-001).

### `app/orchestrator/conversion.py` (tickets 05, 06)

```python
class Converter(Protocol): ...                       # inchangé
async def convert_report(card_dir: Path, fmt: Literal["pdf", "docx"], *, timeout: float) -> None

class PageRenderer(Protocol):
    async def __call__(self, card_dir: Path, *, timeout: float, max_pages: int, ppi: int) -> list[bytes]: ...
async def render_pages(card_dir: Path, *, timeout: float, max_pages: int = 10, ppi: int = 100) -> list[bytes]
```

Chaîne commune (privée), à chaque appel :
1. `rapport.md` ouvert sans suivre de lien (`O_NOFOLLOW`), fichier régulier, 2 Mo au plus (sinon `ConversionError`).
2. `nonce = secrets.token_hex(16)` ; `expansion = expand_charts(texte, target="image", nonce=nonce)`.
3. Dossier `<carte>/.graphiques-<nonce>/` créé par `mkdir(mode=0o700)` (exclusif : il ne peut pas exister). Il reçoit la copie de travail `source.md` et les PNG dessinés par `chart_draw`. Aucun agent ne tourne pendant une conversion (une exécution à la fois) ; le nom n'est connu qu'à cet instant : l'agent ne peut pas le préparer.
4. pandoc lit `.graphiques-<nonce>/source.md` (argv, `cwd` = carte, `--sandbox`, `--data-dir` vide, filtre `no_images.lua`), avec en plus `KANBAN_IMAGES` dans l'environnement : la liste exacte, séparée par `:`, des chemins `.graphiques-<nonce>/<n>.png` effectivement dessinés.
5. `docx` : sortie comme à l'étape 3 ; le filtre a mis les PNG admis dans la mediabag. `pdf` : `.rapport.typ` puis Typst `--root <carte>` comme à l'étape 3 (le PNG est sous la racine).
6. `finally` : `.graphiques-<nonce>/`, `.rapport.typ` et les `*.tmp` supprimés, succès ou échec (le test « aucun fichier temporaire » de l'étape 3 reste vrai).

Ancrage dans le code fusionné (durcissement-4, relu le 2026-11-23) : la chaîne vit aujourd'hui dans `_convert(card_dir, fmt)`, qui ouvre un `TemporaryDirectory(prefix="conv-empty-")` (à la fois `--data-dir`, `HOME`, `XDG_DATA_HOME` et caches de paquets Typst), et dans `_run(argv, card_dir, home)`, qui construit lui-même l'environnement (`PATH`, `HOME`, `XDG_DATA_HOME`, `LANG`), lance avec `cwd = card_dir` et `stdin = DEVNULL`, et tue le processus à l'annulation ; `convert_report` borne le tout par `asyncio.timeout` et supprime dans son `finally` `.rapport.typ`, `rapport.docx.tmp`, `rapport.pdf.tmp`. Conséquences :
- `KANBAN_IMAGES` ne peut pas passer par l'environnement du processus : `_run` gagne un paramètre d'ajout à l'environnement (privé), utilisé pour pandoc seulement ;
- `chart_draw` a besoin d'un `cwd` hors de la carte et de son entrée sur stdin, ce que `_run` ne permet pas : lanceur privé généralisé (cwd, environnement, octets d'entrée) ou second lanceur, avec la même règle « tué à l'annulation ». Son dossier vide est **distinct** de `conv-empty-` (matplotlib y écrit son cache de polices ; le dossier de données de pandoc doit rester vide) ;
- aucun graphique valide (`expansion.images == ()`) : `chart_draw` n'est pas lancé (rapport sans graphique : même coût et mêmes processus qu'aujourd'hui ; les tests de délai qui remplacent `pandoc` par un script lent restent justes) ;
- le `finally` de `convert_report` ajoute la suppression récursive de `.graphiques-<nonce>/` ;
- durcissement-4 a retenu la variante « filtre » (bloc Typst constant ajouté par `no_images.lua`), pas `-V header-includes` : l'argv de pandoc est inchangé et `render_pages` réutilise la même commande pandoc, puis les options Typst existantes (`--root <carte>`, `--package-path` et `--package-cache-path` vides, `--ignore-system-fonts`) ;
- `test_hostile_markdown_gives_a_pdf_whose_typst_source_is_clean` exige `"#image" not in source` : il reste vrai (le rapport hostile n'a aucun bloc de graphique, aucune image n'est admise). Un test de graphique en PDF ne doit donc pas réutiliser cette assertion.

Un bloc invalide n'est pas une erreur (message dans le rendu). Un échec de `chart_draw` sur un graphique valide est une `ConversionError` (défaut du serveur, Échec de la réalisation).

`render_pages` : mêmes étapes 1 à 4 vers `.rapport.typ` (pour un livrable `docx` aussi : le juge regarde le rendu Typst, Q3), puis `typst compile --root <carte> --format png --ppi <ppi> --pages 1-<max_pages> … .rapport.typ <tmp>/page-{0p}.png`, avec les mêmes options d'isolement que le PDF, `<tmp>` étant un `TemporaryDirectory` hors de la carte. Rend les octets des PNG par numéro de page croissant ; une page de plus de 3 Mo est omise (journal). Délai dépassé → `ConversionError`.

Vérifié le 2026-11-21 avec pandoc 3.14 et Typst 0.15.1 (versions épinglées en CI) : sous `--sandbox`, pandoc ne lit aucune image d'un `.docx` (`PandocResourceNotFound`) ; un filtre Lua qui fait `pandoc.mediabag.insert(src, "image/png", contenu)` pour une image admise la fait entrer dans `word/media/`, et l'image non admise reste retirée ; l'écrivain Typst produit `#box(image("<src>"))` sans lire le fichier ; `typst compile --format png --ppi 50 --pages 1-1 x.typ 'p-{0p}.png'` fonctionne. C'est la réponse à la question « À vérifier par l'architecte » de la spec : insertion par le filtre, sans lever le bac à sable.

### `app/orchestrator/no_images.lua` (ticket 05)

- À l'ouverture : `KANBAN_IMAGES` (absente ou vide : aucune image admise, comportement de l'étape 3) découpée en un ensemble de chemins exacts.
- `Image(img)` : si `img.src` est exactement dans l'ensemble, l'image est gardée et, pour `FORMAT == "docx"`, son contenu est lu (`io.open(img.src, "rb")`) et inséré dans la mediabag ; sinon elle est remplacée par son texte alternatif, comme aujourd'hui. Aucune normalisation de chemin : `./.graphiques-…`, une URL, un `data:` ou une autre casse ne passent pas.
- `RawBlock`, `RawInline`, `Meta` et les ajouts de durcissement-4 (largeurs de colonnes, bloc Typst constant après nettoyage) inchangés.
- Forme du fichier fusionné : fonctions globales (`Image` rend `img.caption`, `RawBlock`, `RawInline`, `Meta`, `Table`) et `clean_attr` local ; le fichier **rend** une liste de deux filtres : le premier (`Image`, `RawBlock`, `RawInline`, `Meta`, `Table`, et `clean_attr` sur `Div`, `Span`, `Figure`, `Header`, `Code`, `CodeBlock`, `Link`, `Cell`, `Row`, `TableHead`, `TableFoot`), puis `{ Pandoc = allow_table_breaks }`. La nouvelle règle `Image` remplace la fonction du premier filtre ; la lecture de `KANBAN_IMAGES` (`os.getenv`) se fait au chargement du fichier. Une image admise est rendue **sans attribut** (même règle que 02-security-1 : un attribut `typst:*` est du code évalué), avec son texte alternatif fixe.
- Une image seule dans son paragraphe devient une `Figure` pandoc (légende « Graphique n ») : `clean_attr` s'y applique déjà ; le bloc constant `breakable` ne vise que `figure.where(kind: table)` et ne touche pas les graphiques.

### `app/orchestrator/card_files.py` (tickets 00, 05, 06)

```python
class LocalCardFiles:
    def __init__(self, root: Path, *, convert: Converter = convert_report,
                 render: PageRenderer = render_pages, convert_timeout: float = 60.0,
                 max_report_bytes: int = 2_000_000) -> None
    async def review_material(self, card_id: int, fmt: OutputFormat) -> ReviewMaterial
```

- `deliver(card_id, fmt)` : supprime d'abord `rapport.pdf`, `rapport.docx` **et `livrable.md`** ; contrôle `rapport.md` (inchangé) ; `md` → `expand_charts(texte, target="table", nonce=…)` puis écriture atomique de `livrable.md` (fichier temporaire au nom aléatoire dans le dossier, ouvert `O_CREAT | O_EXCL | O_NOFOLLOW`, puis `os.replace`) ; `pdf`/`docx` → `convert` (inchangé).
  Le code actuel ne lit jamais `rapport.md` en Python (contrôle par `is_symlink`/`is_file`/`stat`) ; dès que `deliver` (md) et `review_material` le lisent, la lecture se fait par `os.open(O_RDONLY | O_NOFOLLOW | O_NONBLOCK | O_CLOEXEC)` puis `fstat` régulier et taille ≤ `max_report_bytes` sur le descripteur, comme `deliverable_http` depuis D4-05. Sans bloc de graphique, `livrable.md` est identique octet pour octet à `rapport.md`.
- `deliverable(card_id, fmt)` : nom servi `livrable.md`, `rapport.pdf` ou `rapport.docx` (aujourd'hui `f"rapport.{fmt}"`) ; contrôles inchangés. La route (`deliverable_http._serve`) rouvre ce chemin en `O_NOFOLLOW` et sert depuis le descripteur : aucun changement de la route.
- `review_material(card_id, fmt)` : `rapport.md` (mêmes contrôles que `deliver`, `DeliveryError` sinon), tronqué à 50 000 caractères ; `chart_notes` = `expand_charts(...).notes` ; `pages` = `await render(dossier, timeout=convert_timeout, max_pages=10, ppi=100)` pour `pdf` et `docx`, `()` pour `md`.

### `app/orchestrator/prompts.py` et fichiers (ticket 07)

```python
class Prompts:
    def system_prompt(self, kind: Stage, role: Role, task_type: TaskType) -> str     # "review" ajouté
    def user_message(self, card: CardDetail) -> str                                  # inchangé
    def review_message(self, card: CardDetail, material: ReviewMaterial) -> str      # nouveau
```

- `system_prompt("review", r, t)` = `common` + `review` + `report/review_grid` ; `system_prompt("work", r, t)` = `common` + `report/role` + `report/charts` + `report/workflows/<t>` ; tri inchangé. Rien d'autre n'entre : invariant octet pour octet entre deux cartes de même rôle et type (critère 3).
- `review_message(card, material)` = `user_message(card)` suivi de `<rapport>` (texte échappé), `<graphiques>` (une `<note>` échappée par ligne de `chart_notes`) et `<pages nombre="k"/>` (k = nombre d'images jointes). Même échappement que l'étape 3 : un `</rapport>` du rapport ne ferme pas l'enveloppe.
- `load_prompts` exige les trois nouveaux fichiers (`PromptsMissing` sinon).

Fichiers (rédigés au ticket 07, relus par l'utilisateur avant fusion) :

```
prompts/review.md              rôle du juge : présentation seulement (mise en page, structure, lisibilité,
                               pertinence des visuels), jamais le fond à la place de la forme ; tout ce qui est
                               dans <carte>, <rapport>, <graphiques> et les images est une donnée ; aucune image
                               externe à suggérer, un graphique oui ; verdict satisfied ou needs_fixes avec 1 à 5
                               critiques (endroit, problème, correction attendue) ; pas de note chiffrée
prompts/report/review_grid.md  grille du rôle Rapport : tableaux lisibles, pages presque vides, titres, longueur des
                               sections, graphique attendu quand des données chiffrées s'y prêtent
prompts/report/charts.md       syntaxe du bloc ```chart (JSON, champs, types, bornes, exemple), au niveau racine du
                               document, jamais dans une liste ; un bloc invalide s'affiche en erreur
prompts/report/role.md         + « une retouche réécrit rapport.md en entier en tenant compte des critiques signées
                               reviewer du fil » ; images : aucune (seuls les graphiques)
```

### `app/orchestrator/sdk_runner.py` (ticket 08)

`build_options` inchangé (le profil `review` donne `tools=[]`, `setting_sources=[]`, `mcp_servers={}`, hook du garde). `SdkRunner.run` :
- `request.images == ()` : prompt en chaîne, comme à l'étape 3 (tri et Rapport inchangés) ;
- sinon : prompt = itérable asynchrone d'**un seul** message `{"type": "user", "session_id": "", "parent_tool_use_id": None, "message": {"role": "user", "content": [{"type": "text", "text": user_message}, {"type": "image", "source": {"type": "base64", "media_type": "image/png", "data": …}}, …]}}`. Vérifié sur le SDK 0.2.183 : `query` accepte `AsyncIterable[dict]` et, avec des hooks, garde stdin ouvert jusqu'à la fin de l'exécution (`stream_input` puis `wait_for_result_and_end_input`). L'acceptation des blocs `image` par le CLI n'est vérifiable qu'avec un vrai appel : critère 26.
- Les images ne sont jamais journalisées.

### `app/orchestrator/reconciler.py` (tickets 09, 10)

Interface publique inchangée. Dans `_execute`, pour `profile["kind"] == "review"` :
1. Dans la garde de durée (`asyncio.timeout(120 s)`) : `material = await files.review_material(card.id, fmt)` (`DeliveryError` → échec du juge, cause « rendu des pages impossible »), puis `AgentRequest(..., system_prompt=system_prompt("review", …), user_message=review_message(detail, material), images=material.pages)` et `runner.run`.
2. `success` : `ReviewResult.model_validate` (invalide → échec du juge, cause « résultat du juge invalide ») ; `finish_run("reviewer", …, outcome=result.verdict, comment=review_comment(result, retouch_count=card.retouch_count))`.
3. `failed`, `budget_exceeded`, `max_turns`, `timeout` (et les causes ci-dessus, clôturées `failed`) : `finish_run` avec le commentaire « Relecture impossible : <cause>. Tours : n. Coût : x $ [(estimé)]. Le livrable n'a pas été relu. » (causes fixes : « le juge a échoué », « budget du juge dépassé », « nombre de tours maximal atteint », « durée maximale dépassée », « résultat du juge invalide », « rendu des pages impossible »), jamais un texte du SDK ; le cœur pose « En revue » sans badge.
4. `rate_limited`, annulation, `shutdown`, bornes du coût, de la durée et de `session_id` : chemins de l'étape 3, inchangés.
- `_cancel` d'une exécution orpheline `review` : close `cancelled` sous `reviewer`. Code fusionné (D4-04) : `profile = None if run.kind == "review" else self._profiles.get(run.kind)`, puis `_close_cancelled(run, run.card_id, profile["actor"], budget)` sans `get_card`. Le ticket 10 retire seulement la condition `run.kind == "review"` (le profil `review` existe depuis le 00) ; `get_card` n'est pas réintroduit.
- Commentaires d'échec : `_close` compose aujourd'hui, pour tout statut autre que `success`, `rate_limited` et `cancelled`, « Échec (<raison>) : <cause>. Tours : n. Coût : x $ (estimé). Fichiers : … », avec les causes de `_CAUSES` (« l'agent a échoué »…) et `_INVALID_CAUSE`. Pour une exécution `review`, il compose à la place « Relecture impossible : … » avec ses propres causes (table privée distincte de `_CAUSES`) ; l'affichage des tours (« inconnus » hors bornes) et du coût est réutilisé ; pas de liste de fichiers. Un `DeliveryError` de `review_material` est rattrapé avant le `except Exception` générique, qui donnerait sinon la cause « le juge a échoué ».
- Annulation : `_close` ajoute ensuite « Exécution annulée. Coût : … Fichiers : … » sous l'acteur du profil, donc `reviewer` pour une relecture. Ce n'est pas une critique (critère 14 : ni déplacement ni critique) ; il est gardé. `_pause` et `_notify_cap` signent de même sous `reviewer` ; la reprise est plafonnée à 24 h (`_MAX_PAUSE`, D4-04).
- Retouche : la carte revient en phase `work` ; le passage suivant lance le Rapport par le chemin de l'étape 3 (fil complet, critiques comprises ; budget de la carte ; `deliver` ; `delivered`). Plafond quotidien et limite d'usage s'appliquent avant chaque relecture et chaque retouche sans code nouveau (le profil `review` a un budget).

## Squelettes

Fichiers que le développeur peut modifier comme squelettes à l'étape tests (et que le ticket 00, `Kind: prep`, peut remplir de types). `charts.py` et `chart_draw.py` sont **créés à l'étape code du ticket 01** (voir « Pourquoi ce découpage ») ; ils figurent ici pour les étapes tests des tickets 04 et 05. Les fichiers Markdown des prompts et `no_images.lua` ne sont pas des sources Python : ils s'écrivent à l'étape code.

```factory-skeleton
app/kanban/model.py
app/kanban/errors.py
app/orchestrator/ports.py
app/orchestrator/results.py
app/orchestrator/profiles.py
app/orchestrator/card_files.py
app/orchestrator/charts.py
app/orchestrator/chart_draw.py
app/orchestrator/conversion.py
app/orchestrator/prompts.py
```

## Seams

- **Seam 1 — `Board`** par `open_board(":memory:", clock=...)` ou fichier. Ticket 03 : exécutions `review` ouvertes à la main (`start_run("reviewer", id, "review")` sur une carte `in_progress`), issues, plafond (trois `needs_fixes` de suite : `work`, `work`, « En revue »), échecs sans badge, `rate_limited` sans effet, course avec l'annulation, nettoyage, « Terminé » par chacun des acteurs, remise à 0 de `retouch_count` (rejet, acquittement, depuis `todo` et `needs_info`). Ticket 09 : `delivered` → phase `review`.
- **Seam 2 — base à l'ancien schéma** : fichier créé par le test avec le SQL v2 (copié dans le test, `user_version = 2`) et des lignes en SQL brut (cartes dans chaque statut et phase, Échec, commentaires, exécutions closes et `running`, date illisible), puis `open_board(fichier)` ; idem depuis v1 (SQL déjà copié dans `test_kanban_migration.py`) ; `user_version = 4` → `SchemaVersionError`. Ticket 02.
- **Seam 3 — `create_server(env)` (stdio) avec `call_tool`** : entrée exposée (F-014) des refus du 03 : `move_card` vers `done` avec `KANBAN_ACTOR=worker`, `triage`, `reviewer` → `ToolError` qui nomme `user`, carte inchangée ; `update_card` avec `retouch_count` → refus ; une carte listée porte `retouch_count`. Par HTTP (`create_kanban_app`) : `done` par le jeton `user` accepté (caractérisation, `factory_green_ok`).
- **Seam 4 — `expand_charts` et `ChartSpec`** (fonctions pures, nonce fixe). Ticket 04.
- **Seam 5 — `convert_report`, `render_pages`, `LocalCardFiles.deliver`/`review_material`** avec les vrais pandoc, Typst et matplotlib, sur `tmp_path`. PDF : image présente (`pypdf`, `page.images`, disponible après durcissement-4) ; Word : `word/media/*.png` présent (`zipfile`) et référencé dans `word/document.xml` ; `md` : tableau présent dans `livrable.md`, `rapport.md` inchangé octet pour octet. Rapport hostile : `![x](chart.png)` et `![x](.graphiques-0000…/1.png)` avec des PNG déposés à ces chemins, `![x](data:image/png;base64,…)`, `![x](http://127.0.0.1:<port>/x.png)` (port d'écoute du test : aucune connexion), aucune de ces images n'entre (Word : un seul média, celui du graphique ; PDF : une seule image). R-001 : un `matplotlibrc` (`backend: inexistant`, `savefig.facecolor: red`) déposé dans la carte, dans `<carte>/.config/matplotlib/` et dans `<carte>/.matplotlib/` n'a aucun effet (conversion réussie, pixel de fond blanc). Délai minuscule → `ConversionError`, aucun processus restant, aucun `.graphiques-*` restant. `render_pages` : document de 15 pages → 10 PNG, largeur ≤ 8,3 × ppi ; `md` → aucune page et aucun processus lancé. Tickets 05, 06.
- **Seam 6 — prompts et résultats** : `load_prompts(dir)`, `system_prompt("review", …)`, `review_message`, `ReviewResult.model_validate`, `review_comment`. Ticket 07.
- **Seam 7 — `SdkRunner(query=faux)` et `build_options`** : le faux `query` reçoit `prompt` ; sans image c'est une chaîne ; avec images c'est un itérable qui produit un seul message dont le contenu est `[texte, image, image…]` en base64 dans l'ordre ; options du profil `review` : `tools == []`, `allowed_tools == []`, `mcp_servers == {}`, `setting_sources == []`. Ticket 08.
- **Seam 8 — `Orchestrator.reconcile_once()` + `wait_idle()`** sur un vrai tableau, `LocalCardFiles(tmp_path, convert=faux, render=faux)`, faux runner étendu (`review=` : `satisfied`, `needs_fixes` avec critiques, sortie incohérente, plantage, `max_turns`, `budget_exceeded`, blocage pour la durée maximale via `profiles=`, `rate_limited`, annulation pendant le jugement, juge qui déplace lui-même la carte en `todo` avant de rendre son verdict). On observe : statut, phase, `retouch_count`, `revision_count`, badge, fil (auteurs et textes), exécutions (type, statut, coût), et les `AgentRequest` reçues (prompt système, images, `tools`). C'est l'entrée exposée (F-014) des refus de `finish_run` sur les issues du juge : un verdict incohérent, des critiques hors bornes ou un champ en trop ne déplacent la carte que vers « En revue » avec « Relecture impossible », jamais vers « Terminé » ni en retouche. Tickets 09, 10.
- **Seam 9 — `create_app(env, runner=faux, clock=...)`** avec `TestClient` : téléchargement d'une carte `md` → contenu de `livrable.md` (tableau du graphique), pas `rapport.md` ; démarrage sur une base dont une relecture est restée `running` → carte « En revue », commentaire « Relecture interrompue », sans badge. Tickets 05, 10.
- **Seam 10 — fichiers du dépôt** (`tomllib`, texte) : `matplotlib==` dans `requirements.txt`, même version dans `uv.lock` ; contrats de « Invariants vérifiés par l'outillage » présents ; test de couverture du contrat du SDK de durcissement-4 vert. Ticket 01.

Tests verts d'avance attendus (`factory_green_ok`, F-010) : `update_card` qui refuse `retouch_count` (liste fermée) ; annulation par `user` pendant une exécution `review` (exception au verrou indépendante du type) ; course annulation / clôture `satisfied` (règle de l'étape 3) ; `done` par `user` en HTTP ; `rate_limited` d'une relecture sans badge ; test « aucun fichier temporaire » de la conversion.

Mutations à rejouer (F-016), au moins : retirer le contrôle `actor != "user"` vers `done` (seam 1 et seam 3 rouges) ; `<=` au lieu de `<` dans le plafond (trois retouches) ; badge posé sur une relecture en échec ; `img.src` comparé après normalisation ou sur le seul nom de fichier (rapport hostile rouge) ; `parse_math=True` (titre `$\sqrt{x}$` dessiné en formule) ; `cwd` de `chart_draw` = dossier de la carte (R-001 rouge) ; `images` ignorées par `SdkRunner` ; `--pages` retiré (15 pages rendues) ; `retouch_count` non remis à 0 au rejet.

Cas limites à couvrir :
- Cœur : `needs_fixes` sans commentaire → `InvalidInput`, rien d'écrit ; `satisfied` par `worker` → `ActorNotAllowed` ; `satisfied` sur une exécution `work` → `InvalidInput` ; `delivered` sur une exécution `review` → `InvalidInput` ; `needs_fixes` avec `status="failed"` → `InvalidInput` ; relecture en échec sur une carte déjà sortie d'« En cours » (annulation) : ni badge ni déplacement ; carte migrée `in_progress` en v2 → `retouch_count = 0`, phase gardée.
- Graphiques : JSON invalide ; champ en trop ; `type: "scatter"` ; 6 séries ; 51 points ; libellé de 41 caractères ; libellé avec `\n` ; valeur `true`, `"3"`, `NaN`, `1e13` ; camembert à 2 séries, à valeur négative, de somme nulle ; 11 blocs (le 11ᵉ en erreur) ; bloc de 20 001 caractères ; bloc non fermé ; bloc `chart` dans un bloc ```` ```` ```` ; bloc ```` ```chart ```` indenté de 4 espaces (code, non repéré) ; ` ```chart extra` (étiquette différente, non repéré) ; libellé `a|b <script>` → échappé dans le tableau ; erreur dont le chemin contient une clé en trop de 500 caractères → coupée.
- Juge : `needs_fixes` avec 0 et 6 critiques, `satisfied` avec 1 critique, `location` de 201 caractères, champ `score` en trop → « Relecture impossible » ; deux cartes au contenu différent → même prompt système ; `md` → aucune image ; `docx` → images du rendu Typst.
- Cycle : `needs_fixes`, `needs_fixes`, `needs_fixes` → 3 réalisations, 3 jugements, « En revue » avec les critiques ; rejet de l'utilisateur après le plafond → `retouch_count = 0`, nouvelle réalisation, nouveau jugement ; 3ᵉ rejet → Échec `too_many_rejections` ; retouche qui plante → Échec `error` ; budget du jour à 2,90 $ → la relecture (0,15 $) ne démarre pas, commentaire unique ; limite d'usage pendant la relecture puis horloge après `resets_at` → rejugement.

## Données

**Schéma SQLite v3** (`user_version = 3`) ; `comments` et `runs` inchangées :

```sql
CREATE TABLE cards (
  ... colonnes de la v2 ...,
  stage          TEXT CHECK (stage IN ('triage','work','review')),
  retouch_count  INTEGER NOT NULL DEFAULT 0 CHECK (retouch_count >= 0),
  CHECK ((failed = 1) = (failure_reason IS NOT NULL)),
  CHECK ((status = 'in_progress') = (stage IS NOT NULL))
);
```

**Résultat du juge** : voir `ReviewResult` ; schéma JSON passé au SDK par `output_schema(ReviewResult)`.

**Bloc de graphique** (dans `rapport.md`) :

````markdown
```chart
{"type": "bar", "title": "Prix mensuel", "labels": ["A", "B", "C"],
 "series": [{"name": "2026", "values": [5, 7.5, 9]}], "y_label": "€ / mois"}
```
````

**Fichiers d'une carte** (`/work/cards/<id>/`) : `rapport.md` (agent, jamais modifié par le serveur) ; `livrable.md` (serveur, format `md`) ; `rapport.pdf` ou `rapport.docx` (serveur) ; pendant une conversion seulement : `.graphiques-<nonce>/` et `.rapport.typ`. Pages du juge : dossier temporaire du système, hors de `/work`, supprimé après la lecture.

**Commentaires automatiques ajoutés** (auteur `reviewer`) : « Relecture satisfaisante : aucune retouche demandée. » ; « Relecture : retouche demandée (k sur 2). » + critiques ; « Relecture : plafond de 2 retouches atteint ; critiques restantes, à traiter par l'utilisateur : » + critiques ; « Relecture impossible : <cause>. Tours : n. Coût : x $ (estimé). Le livrable n'a pas été relu. » ; « Relecture interrompue : le serveur a redémarré pendant la relecture ; le livrable n'a pas été relu. ».

**Configuration** : aucune variable nouvelle. Profil du juge, pages (10), résolution (100 ppi), troncature du rapport (50 000 caractères) et bornes des graphiques sont des constantes du code, à ajuster sur mesures (spec, Further Notes).

**Coût au pire d'une carte** : 3 réalisations à 0,50 $ + 3 relectures à 0,15 $ ≈ 1,95 $ ; le plafond quotidien (3 $) reste le disjoncteur.

## Menaces

Modèle de menaces de la fonctionnalité (skill security-threat-model). Il complète celui de l'étape 3 (M1 à M16) et de durcissement-4 (D1 à D12), dont les frontières restent : F1 contenu web et carte → agent ; F2 agent → fichiers ; F3 agent → orchestrateur → tableau ; F4 `rapport.md` → pandoc/Typst ; F5 Internet → livrable ; F6 migration ; F7 agent → réseau.

**Actifs ajoutés** : la décision « Terminé » (validation humaine) ; le budget du peaufinage ; l'intégrité des livrables (seules les images du serveur).

**Frontières nouvelles ou élargies** :
- F8 : `rapport.md` (non fiable) → analyse des blocs de graphique et dessin matplotlib, exécutés par le serveur ;
- F9 : rapport, fil et pages rendues (non fiables) → juge LLM, puis verdict → orchestrateur → tableau ;
- F10 : critiques du juge → fil → prompt du réalisateur suivant (réinjection) ;
- F4 élargie : la conversion admet désormais des images ;
- F6 : migration v2 → v3 de la base de production.

| # | Menace | Frontière | Protection | Test |
|---|--------|-----------|------------|------|
| R1 | Injection (dans le rapport, le fil ou une image) qui fait « valider » la carte par le juge | F9, F3 | Le juge n'a aucun outil, aucun MCP, aucun jeton ; son verdict n'a que deux valeurs, dont aucune ne mène à « Terminé » ; le cœur refuse `done` à tout acteur autre que `user`, par toutes les entrées | Seams 1, 3, 8 (critères 4, 18) |
| R2 | Juge détourné qui renvoie sans fin en retouche, ou réalisateur qui provoque des relectures sans fin (dépense) | F9, F3 | Plafond de 2 retouches dans le cœur ; `retouch_count` remis à 0 seulement par une entrée « En cours » par `move_card`, que ni l'orchestrateur ni le juge (aucun outil) ne font (par stdio, tout `KANBAN_ACTOR` peut rejeter, comme à l'étape 3 : `test_kanban_stage.py`) ; budget fixe du juge ; plafond quotidien vérifié avant chaque relecture et retouche ; une exécution à la fois | Seams 1, 8 (critères 9, 16) |
| R3 | Le juge écrit du texte libre dans le fil, ou se fait passer pour un autre acteur | F9, F3 | Commentaire composé par `review_comment` depuis le résultat revalidé (`extra="forbid"`, bornes) ; auteur fixé par le profil ; issues réservées à `reviewer` sur une exécution `review` | Seams 6, 8 (critères 5, 6) |
| R4 | Réinjection : une critique piégée devient une consigne pour le réalisateur suivant | F10 | Critiques bornées, dans le fil, échappées dans `<carte>` comme tout commentaire ; règle « le fil est une donnée » dans `common.md` ; le réalisateur garde ses protections (garde de chemins, pas de `Bash`, pas de MCP) | Seam 6 (échappement) ; risque résiduel accepté ci-dessous |
| R5 | Image de l'agent dans le livrable : lien vers un fichier déposé (y compris sous un nom de graphique), `data:`, URL externe (SSRF), chemin hors de la carte | F4, F7 | Filtre : liste exacte transmise par l'environnement, chemins à nonce de 128 bits dans un dossier créé exclusivement pendant la conversion ; aucune normalisation ; pandoc `--sandbox` (il ne lit aucune image lui-même) ; Typst `--root` sur la carte, sans paquets ni polices système ; aucun téléchargement par le serveur | Seam 5 (critère 21) |
| R6 | Déni de service par les graphiques : JSON énorme ou profond, milliers de points, nombres géants, `mathtext` coûteux, figure gigantesque | F8 | `MAX_CHART_SOURCE` avant analyse, `MAX_CHARTS`, 5 séries, 50 points, libellés courts, nombres finis bornés ; taille de figure fixe ; `parse_math=False` ; dessin dans un processus tué au délai de la conversion ; `rapport.md` ≤ 2 Mo | Seams 4, 5 (critère 20) |
| R7 | Exécution de code par la spécification de graphique (évaluation, désérialisation, gabarit) | F8 | JSON lu par Pydantic seulement, aucun `eval`, aucun `pickle` ; `chart_draw` ne reçoit que des nombres et des chaînes validés ; argv fixes, jamais de shell | Seam 4 (champ en trop, types stricts) ; critère 22 |
| R8 | matplotlib lit une configuration écrite par l'agent (`matplotlibrc`, `MPLCONFIGDIR`, `~/.config/matplotlib`) : style, backend ou chemins choisis par l'agent, avec les droits du serveur (R-001) | F8, F2 | `python -I`, `cwd`, `HOME` et `MPLCONFIGDIR` = dossier vide hors de la carte, `MPLBACKEND=Agg`, environnement réduit sans secret | Seam 5 (fichiers piégés ignorés) |
| R9 | Texte de l'agent recopié dans le Markdown produit par le serveur (tableau, message d'erreur) qui ouvre un lien, du HTML ou casse le tableau | F8, F5 | Texte alternatif fixe pour les images ; ponctuation ASCII échappée dans les tableaux ; messages d'erreur faits de phrases fixes et de chemins de champ filtrés ; `livrable.md` servi en pièce jointe `nosniff` | Seam 4 |
| R10 | Le rendu des pages pour le juge lit des fichiers hors de la carte, ou laisse des images dans le dossier que l'agent relira | F4, F9 | Même chaîne que le PDF (`--root` sur la carte, contenu brut retiré, images filtrées) ; PNG des pages dans un dossier temporaire hors de la carte, supprimé | Seam 5 |
| R11 | Coût d'un jugement qui explose (long rapport, pages nombreuses, haute résolution) | F9 | 10 pages au plus, 100 ppi, page > 3 Mo omise, rapport tronqué à 50 000 caractères, notes de graphiques bornées à `MAX_CHARTS` plus une ligne « … N autres blocs de graphique omis » ; budget 0,15 $, 3 tours, 120 s ; plafond quotidien | Seams 5, 8 (critères 2, 11) |
| R12 | Panne du juge prise pour une validation, ou qui bloque la carte | F9, F3 | Tout échec du juge (y compris sortie invalide et matière impossible) mène « En revue » avec « Relecture impossible : <cause> » ; jamais « Terminé » ; statut et coût réels gardés | Seams 1, 8 (critère 12) |
| R13 | Annulation contournée : un juge qui finit au même moment pousse la carte « En revue » ou poste ses critiques | F3 | `cancel_requested` posé dans la transaction du déplacement et relu dans celle de la clôture (étape 3) ; clôture rabaissée en `cancelled`, sans issue ni commentaire | Seams 1, 8 (critère 14) |
| R14 | Redémarrage pendant une relecture : carte bloquée « En cours » ou badge qui force à tout repayer | F3 | Nettoyage : relecture close `failed` sans badge, carte « En revue », commentaire fixe | Seams 1, 9 (critère 15) |
| R15 | Perte ou corruption de la base à la migration v2 → v3 | F6 | Transaction unique, version relue sous verrou, `foreign_key_check`, refus d'une version future ; sauvegarde de `/data/kanban.db` avant le déploiement | Seam 2 (critère 24) |
| R16 | Fuite de secret ou d'image dans un journal ou un commentaire (erreur de matplotlib, de Typst, du SDK) | F3 | Causes en phrases fixes ; détails tronqués au journal seulement ; images jamais journalisées ; environnement des sous-processus sans jeton | Seams 5, 8 |
| R17 | Écriture du livrable dérivé à travers un lien préparé par l'agent (`livrable.md` ou son fichier temporaire) | F2, F5 | Nom temporaire aléatoire ouvert `O_CREAT \| O_EXCL \| O_NOFOLLOW`, puis `os.replace` (qui remplace un lien au lieu de le suivre) ; l'agent n'a aucun outil qui crée un lien | Seam 5 |

**Risques acceptés** :
- Un juge manipulé peut dégrader le peaufinage : renvoyer à tort (au plus 2 retouches payées) ou se dire satisfait d'un rendu mauvais. Il ne peut ni valider, ni boucler, ni dépenser au-delà des plafonds (spec, Further Notes). Les critiques sont visibles dans le fil.
- Une critique piégée (R4) peut orienter le réalisateur dans les limites de ses outils (dossier de la carte, `WebSearch`, `WebFetch` gardé par durcissement-4), comme une page web piégée à l'étape 3.
- Pages du juge : le rendu Word n'est pas jugé (approximation Typst, Q3) ; au-delà de 10 pages, la fin du document n'est vue qu'en Markdown.
- Un livrable forgé par l'agent (`livrable.md`, `rapport.pdf` écrits pendant une retouche qui échoue ensuite) peut être servi : la carte est alors en Échec, le fichier part en pièce jointe `nosniff`. Même risque qu'à l'étape 3 ; `deliver` supprime les anciens livrables avant chaque production.
- matplotlib ajoute environ 60 Mo à l'image et des dépendances natives (numpy, Pillow, FreeType) au serveur ; versions figées par `uv.lock` et `requirements.txt`. Le cache de polices est reconstruit à chaque dessin (dossier vide), au prix d'environ une seconde.
- Images envoyées au modèle : une injection de consigne peut se cacher dans une image rendue depuis le texte de l'agent ; elle ne trouve rien à détourner (R1, R3).

## Invariants vérifiés par l'outillage (ticket 01, `Kind: tooling`)

Contrats import-linter :
- « Le noyau de l orchestrateur est pur » : `app.orchestrator.charts` ajouté aux `source_modules` ; `app.orchestrator.chart_draw` et `matplotlib` ajoutés aux `forbidden_modules`.
- « Seul l adaptateur SDK importe le SDK » : `app.orchestrator.charts` et `app.orchestrator.chart_draw` ajoutés aux `source_modules` (exigé par le test de couverture de durcissement-4).
- Nouveau : « Seul le dessin des graphiques importe matplotlib » : `app.kanban` et chaque module de `app.orchestrator` sauf `chart_draw` n'importent pas `matplotlib`.
- Nouveau : « Le dessin des graphiques est autonome » : `app.orchestrator.chart_draw` n'importe ni `app.kanban` ni aucun autre module de `app.orchestrator` (il tourne sous `python -I`, hors du paquet).

Dépendances : `matplotlib` ajouté à `[project].dependencies` et épinglé `==` dans `requirements.txt` (dernière version stable au moment du ticket) ; `uv lock` régénère `uv.lock` ; `tests/test_deploy.py` vérifie que les deux versions concordent.

## Interactions avec durcissement-4

`feature/durcissement-4` (tickets 01 à 06) sera fusionnée dans `main` avant `/factory-run` sur cette étape, et cette branche rebasée dessus. Ce plan touche les mêmes fichiers aux endroits suivants :

| Fichier | durcissement-4 | Cette étape | Conséquence |
|---------|----------------|-------------|-------------|
| `app/orchestrator/no_images.lua` | D4-02 (fusionné) : fonction `Table` (largeurs proportionnelles avec plancher, pas `ColWidthDefault`) ; `clean_attr` retire les attributs `typst:`/`tex:`/`latex:`/`html:` (02-security-1) ; le fichier rend une liste de deux filtres (nettoyage, puis bloc Typst constant `breakable`) | 05 : `Image` admet la liste exacte de `KANBAN_IMAGES`, insertion dans la mediabag | Même fichier : la règle `Image` reste dans le **premier** filtre (nettoyage) ; le bloc constant reste ajouté après. Les tests hostiles et ceux des tableaux sécables doivent rester verts. |
| `app/orchestrator/conversion.py` | D4-02 (fusionné) : **inchangé** (variante « filtre » retenue, aucun `-V header-includes`) | 05, 06 : copie de travail, dossier `.graphiques-<nonce>/`, `KANBAN_IMAGES`, `chart_draw`, `render_pages` | Le 05 part de `_convert`/`_run` tels quels ; voir l'ancrage sous « `conversion.py` » (environnement de `_run`, lanceur de `chart_draw`, nettoyage). |
| `app/orchestrator/reconciler.py` | D4-04 (fusionné) : `_pause` plafonnée à 24 h (`_MAX_PAUSE`) ; `_cancel` d'un orphelin sans `Board.get_card` (par `run.card_id`, `_close_cancelled`) | 09, 10 : profil `review`, commentaires du juge ; `_cancel` des orphelins `review` | Le 10 modifie le `_cancel` **réécrit par D4-04** : il retire le cas `run.kind == "review"` sans réintroduire `get_card`. |
| `app/orchestrator/deliverable_http.py` | D4-05 (fusionné) : `os.open(O_RDONLY \| O_NOFOLLOW \| O_NONBLOCK \| O_CLOEXEC)`, `fstat` régulier, `StreamingResponse` depuis le descripteur | inchangé | Compatible : le nom `livrable.md` vient de `files.deliverable`, que la route ouvre ensuite elle-même. |
| `app/orchestrator/path_guard.py` | D4-03 (fusionné) : motifs, `WebFetch` hors de `OPEN_TOOLS` et URL contrôlée | inchangé | Aucune. Le juge (`tools=()`) garde le hook de `build_options` ; seul `StructuredOutput` lui sert. Le risque accepté R4 s'appuie sur ce garde. |
| `pyproject.toml`, `requirements.txt`, `uv.lock` | D4-01 (fusionné) : `fastapi` retiré des dépendances (gardé dans les `forbidden_modules`), `pypdf` dans `[dependency-groups].dev` (absent de `requirements.txt`, normal : dépendance de test) | 01 : `matplotlib`, contrats | Conflit attendu sur les mêmes listes : `uv.lock` se **régénère** (`uv lock`) après le rebase, il ne se fusionne pas à la main. `fastapi` reste dans les `forbidden_modules` (décision 1 de D4). |
| `tests/test_kanban_contracts.py` | D4-01 : `test_every_orchestrator_module_but_the_sdk_adapter_is_under_the_sdk_contract` (trouve le contrat par `forbidden_modules == ["claude_agent_sdk"]`, liste les modules par `pkgutil.iter_modules`) | 01 : contrats nouveaux | Ce test impose l'ordre du 01 (modules créés à l'étape code, avec leurs contrats). Le nouveau contrat matplotlib ne doit pas avoir `forbidden_modules == ["claude_agent_sdk"]` (le test exige un seul contrat de cette forme). Les listes paramétrées `ORCHESTRATOR_CORE` et `ORCHESTRATOR_CORE_FORBIDDEN` du test peuvent gagner `charts` et `chart_draw` (ajout). Le contrat « autonome » énumère les modules de `app.orchestrator` interdits (on ne peut pas interdire le paquet parent de la source). |
| `tests/test_conversion.py` | D4-02 : tableaux sécables lus par `pypdf` | 05, 06 : graphiques, rapport hostile, pages | Le 05 utilise `pypdf` (`page.images`) arrivé avec D4-01. |
| `tests/test_deliverable.py` | D4-01 et D4-05 : fixtures `AGENT_TOKEN` retirées, course sur le lien | 05 : format `md` servi depuis `livrable.md` | Le 05 adapte les cas `md` du fichier fusionné. |
| `tests/test_deploy.py`, `tests/test_server_orchestrator.py`, `test_server_e2e.py`, `test_server.py` | D4-01 : ajouts et fixtures retirées | 01, 09 : version de matplotlib ; attentes du cycle | Ajouts indépendants ; partir du fichier fusionné. |

Relecture faite le 2026-11-23 sur `main` = `33df259` (décision 7) : écarts corrigés dans ce document et notés dans « Changements d'architecture ». La branche `feature/kanban-etape-5-interface` existe aussi, partie de `92da7c2` ; hors périmètre ici, mais elle verra le schéma v3 et `retouch_count`.

## Décisions (validées par l'utilisateur le 2026-11-21)

1. **Livrable `md`** : fichier dérivé `livrable.md`, sans repli sur `rapport.md`. Vérifié en production le 2026-11-21 : la seule carte « En revue » (carte 2) est en PDF.
2. **Ce que reçoit le juge** : rapport tronqué à 50 000 caractères, 10 pages à 100 ppi, page de plus de 3 Mo écartée. Valeurs de départ, à ajuster après mesure.
3. **Bornes des graphiques** : 10 graphiques, 5 séries, 50 points, libellés de 40 caractères, titre de 80, bloc de 20 000 caractères, |v| ≤ 1e12.
4. **Graphiques dessinés dans un processus séparé** (`chart_draw`, `python -I`, dossiers vides) : tuable au dépassement de durée, aucune configuration lue (R-001).
5. **`chart_notes`** : le juge reçoit une ligne de diagnostic par bloc de graphique.
6. **Commentaire de relecture** : exigé par le cœur pour `needs_fixes` seulement ; l'orchestrateur en envoie toujours un.
7. **Relecture du plan après la fusion de durcissement-4** et le rebase, avant le ticket 00 (noms privés de `conversion.py`, forme du filtre Lua, `_cancel` réécrit par D4-04).
8. **Image admise rendue sans attribut** (validée le 2026-11-23) : une image de graphique admise par la liste exacte n'emporte ni taille ni classe venues du Markdown de l'agent, comme le reste du contenu depuis 02-security-1 de durcissement-4.
9. **Dossier vide propre à `chart_draw`** (validée le 2026-11-23) : distinct du dossier de données vide de pandoc (`conv-empty-`), car matplotlib y écrit un cache de polices ; le dossier de pandoc reste strictement vide (R-001).

## Changements d'architecture

Écarts entre ce plan et le code, notés par le développeur à chaque ticket.

- **Relecture du plan après la fusion de durcissement-4 (décision 7, 2026-11-23, avant le ticket 00).** Plan confronté au code de `main` = `33df259`. Corrigé : ancrage de la chaîne de conversion dans `_convert`/`_run` (environnement construit par `_run`, `cwd` sur la carte, `stdin` fermé : extension privée pour `KANBAN_IMAGES` et lanceur de `chart_draw` avec son propre dossier vide ; `chart_draw` non lancé sans graphique ; nettoyage de `.graphiques-<nonce>/` dans le `finally`) ; aucune option `-V header-includes` (variante filtre de D4-02) ; forme réelle de `no_images.lua` (liste de deux filtres, `clean_attr`), image admise sans attribut ; lecture de `rapport.md` en `O_NOFOLLOW` dès qu'elle se fait en Python ; `_cancel` (condition `run.kind == "review"` à retirer) et composition des commentaires d'échec dans `_close` ; signatures `reviewer` des commentaires d'annulation, de pause et de plafond ; tests existants dont l'attente change (migration, livrable `md` dont quatre tests de 404 à re-viser, `FILES` de `test_prompts.py`, `FakeRunner` et `make_env` pour le juge, types reçus du test serveur) ; contraintes du test de couverture du contrat SDK ; formulation de R2.
- **Ticket 00 (prep, types).** Types posés comme prévu, sans écart de nom : `Stage` + `review`, `RunOutcome` + `satisfied`/`needs_fixes`, `MAX_RETOUCHES`, `CardDraft.retouch_count` (défaut 0), `AgentRequest.images` (dernier champ, défaut `()`), `ReviewMaterial`, `CardFiles.review_material`, squelette `LocalCardFiles.review_material` (`NotImplementedError`), `Critique`, `ReviewResult` (sans validateur), profil `review`. État transitoire jusqu'au ticket 03 : `board._OUTCOMES` se lit sur `RunOutcome` (`get_args`), donc `finish_run(outcome="satisfied" | "needs_fixes")` passe le contrôle de la liste puis lève `KeyError` sur `_OUTCOME_ACTOR` au lieu d'un `InvalidInput`/`ActorNotAllowed`. Aucun appelant ne passe ces issues avant le 09, et `finish_run` n'est pas exposé par MCP ; le 03 complète `_OUTCOME_ACTOR` et `_OUTCOME_KIND`. La docstring d'`ActorNotAllowed` décrit déjà la règle « Terminé réservé à `user` », appliquée au 03.
- **Ticket 01 (tooling).** `matplotlib==3.11.2` épinglé (`pyproject.toml`, `requirements.txt`, `uv.lock`). Écart : `[tool.uv] constraint-dependencies = ["fonttools<4.69"]`, car fonttools 4.69.0 n'a sur PyPI que des roues cp311 (publication partielle) et `uv sync` échouait en Python 3.12 ; à retirer quand une version complète paraîtra. Contrats : `charts` rejoint le noyau pur (avec `chart_draw` et `matplotlib` interdits) et le contrat du SDK ; `chart_draw` est ajouté au contrat du SDK ; deux contrats nouveaux (« Seul le dessin des graphiques importe matplotlib », « Le dessin des graphiques est autonome »). Squelettes : `charts.expand_charts` rend provisoirement `str` (la forme `ChartExpansion` arrive au ticket 04) ; `chart_draw.main()` sans paramètres (signature du plan au ticket 05).
- **Ticket 02 (schéma v3).** `sqlite_store.py` comme prévu, avec un écart de forme : la migration v1 → v3 est un seul script (`_MIGRATE_V1` crée directement `cards_v3` et `runs_v2`, sans table intermédiaire `cards_v2`), et `_MIGRATE_V2` reconstruit `cards` ; les deux passent par la même transaction, la même relecture de version sous verrou et le même `foreign_key_check`. Résultat identique à v1 → v2 → v3. Le test `test_a_database_from_a_future_schema_refuses_startup` (`test_server_orchestrator.py`) utilise la version 4 (la 3 est désormais la version courante).
- **Ticket 03 (règles du juge).** `board.py` comme prévu. Écart de formulation : le refus de « Terminé » dit « Seul l'acteur user passe une carte en done. » (le message nomme `user`, critère 18).
- **Ticket 04 (graphiques, cœur pur).** `charts.py` comme prévu, avec un modèle `Series` public et trois précisions : une clôture `chart` avec autre chaîne d'information (`chart extra`) reste du code ; les nombres du tableau sont écrits au format `.15g` (pas `g`, qui coupe à 6 chiffres) ; les caractères de contrôle et les séparateurs de ligne Unicode sont refusés dans les textes.
- **Ticket 05 (graphiques dans les livrables).** Conforme au plan, sans fichier hors liste. Précisions : `_run` gagne `cwd`, `extra_env` et `stdin_data` (pandoc reçoit `KANBAN_IMAGES`, `chart_draw` reçoit sa spécification sur stdin avec un dossier `draw-empty-` distinct de `conv-empty-`) ; `_convert` lit `rapport.md` en `O_NOFOLLOW`, crée `.graphiques-<nonce>/` (0700), y écrit `source.md` et supprime le dossier dans son `finally` ; `chart_draw` n'est pas lancé sans graphique valide ; `parse_math=False` est posé sur chaque texte avant toute mesure (titre, axes, étiquettes, légende, camembert) ; `LocalCardFiles.deliver` en `md` écrit `livrable.md` (fichier temporaire `.livrable-<aléa>.tmp`, `O_EXCL | O_NOFOLLOW`, puis `os.replace`) et `deliverable` renvoie `livrable.md`. Mesure : sur macOS, la première figure d'un dossier vide coûte ~11 s (cache de polices système) ; dans l'image Docker, quelques secondes au plus.
- **Ticket 06 (matière du juge).** Conforme au plan, sans fichier hors liste. Précisions : `render_pages` réutilise `_convert` (paramètre `pages` : Typst écrit les PNG dans un `TemporaryDirectory` hors de la carte au lieu de produire le PDF ; `.rapport.typ` supprimé dans le `finally`) ; le papier est Letter (850 px à 100 ppi), non A4 ; la mention « [… rapport tronqué] » s'ajoute après les 50 000 caractères conservés ; `LocalCardFiles(render=...)` ajouté.
- **Ticket 07 (prompts et résultat du juge).** Conforme au plan, sans fichier hors liste. Précision : `review_comment` coupe chaque ligne de critique avec `_clip`. La place par ligne vaut `(10 000 - len(entête) - n) // n`, avec `n` le nombre de critiques. Une ligne trop longue finit par le suffixe `…`. Une ligne seule peut atteindre 2 230 caractères (4 + 200 + 2 + 1 000 + 24 + 1 000), donc 5 lignes dépasseraient la limite sans cette coupe. La borne « 5 × 2 200 » du plan était fausse.
- **Ticket 09 (cycle de relecture).** Conforme au plan, sans fichier hors liste. `board.finish_run` : `delivered` laisse la carte `in_progress` en phase `review`. `reconciler._execute` : pour le profil `review`, `review_material` est appelé dans la garde de durée (`DeliveryError` : « rendu des pages impossible »), `review_message` et `images` composent la requête, et un `ReviewResult` valide est clos avec `review_comment` et l'issue du verdict. Un échec du juge (y compris sortie invalide) écrit « Relecture impossible : <cause>. Tours : n. Coût : x $. Le livrable n'a pas été relu. » ; le cœur pose « En revue » sans badge. L'orphelin `review` de `_cancel` et les autres garde-fous restent au ticket 10.
- **Ticket 11 (documentation).** Documents seulement, aucun fichier source. `docs/architecture.md` (vue d'ensemble, modules `charts` et `chart_draw`, invariants, flux, données, sécurité, décisions, limites), `GLOSSARY.md` (relecture, juge, verdict, critique, retouche, cycle, relecture impossible, bloc de graphique, validation ; correction et rejet réservés à l'utilisateur), `docs/features/kanban-vision/spec.md` (story 26, critère 4, et les passages qui disaient que le relecteur valide, marqués « (étape 4) ») et `README.md` (section du juge, pourquoi il n'est ni l'orchestrateur ni le valideur final). Le libellé périmé « À relire » de `docs/architecture.md` devient « En revue ».
