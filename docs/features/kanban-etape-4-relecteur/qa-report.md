# Test d'acceptation — kanban-etape-4-relecteur

Status: pass

25 critères sur 26 vérifiés ; le critère 26 n'est pas observable ici, c'est un test de production manuel.

Résultat de `make check` : tout est vert.
- `make lint` : ruff, mypy et lint-imports (10 contrats tenus, 0 rompu) passent. gitleaks ne trouve aucune fuite.
- `uv run pytest` : 1330 passed en 190 s, aucun test sauté ni échoué. Les tests de conversion tournent donc avec pandoc, Typst et matplotlib.
- L'arbre de travail est resté propre. Aucune tâche ne tourne à la fin.

Preuves par critère. Je n'ai pas relancé de rapport en direct : j'ai lu les tests nommés plus bas et je me fie à leur passage dans les 1330.

1. pass. Réalisation puis phase `review` : `test_kanban_outcomes`, `test_kanban_stage`, `test_orchestrator_cycle`.
2. pass. Images PNG plafonnées pour PDF et Word, aucune pour Markdown : `test_review_material`, `test_orchestrator_review`, `test_conversion`.
3. pass. Fil complet transmis, prompt système identique pour deux cartes de même rôle et type : `test_prompts`, `test_orchestrator_review`.
4. pass. Profil du juge dans `app/orchestrator/profiles.py` : `claude-sonnet-5-5`, `tools=()`, 3 tours, 0,15 $, 120 s ; `test_sdk_runner` et `test_sdk_cli_settings` passent.
5. pass. Sortie du juge absente, invalide ou incohérente : `test_orchestrator_judge_guards`, `test_judge_bounds`.
6. pass. Commentaire signé `reviewer`, composé par l'orchestrateur : `test_orchestrator_review`, `test_kanban_review`.
7, 8, 9. pass. Retouches, plafond de 2, passage « En revue » sans Échec : `test_orchestrator_cycle` (34 tests) et `test_kanban_outcomes`.
10. pass. Rejet : compteur de retouches à 0, 3ᵉ rejet en `too_many_rejections` : `test_kanban_review`, `test_kanban_moves`.
11. pass. Budget de la carte sur les réalisations, budget fixe pour le juge : `card_budget_applies` vaut True pour `work` et False pour `review` ; `test_orchestrator_guards`.
12. pass. Échec du juge : « relecture impossible » avec la cause, sans badge : `test_orchestrator_judge_guards`, `test_kanban_outcomes`.
13. pass. Une retouche en échec pose l'Échec : `test_orchestrator_cycle`.
14. pass. Annulation pendant une relecture : `test_kanban_cancel`, `test_orchestrator_guards`.
15. pass. Nettoyage au démarrage : `test_kanban_runs`, `test_orchestrator_cycle`.
16. pass. Plafond quotidien : `test_orchestrator_guards`.
17. pass. Limite d'usage, pause puis relecture : `test_orchestrator_review`, `test_orchestrator_cycle`.
18. pass. « Terminé » réservé à `user` par stdio, appel direct et HTTP : `test_kanban_mcp`, `test_kanban_review`, `test_kanban_http`, `test_token_separation`.
19, 20. pass. Graphiques valides et invalides, en PDF, Word et Markdown : `test_charts`, `test_charts_tooling`, `test_conversion`.
21, 22. pass. Aucune image de l'agent, aucun réseau : `test_conversion`, `test_retraits`, `test_charts_tooling`. Le contrat d'imports « Le dessin des graphiques est autonome » est tenu.
23. pass. Prompts du Rapport et du juge : `test_prompts`.
24. pass. Migration v2 vers v3 : `test_kanban_migration` (33 tests).
25. pass. Documentation lue : `docs/architecture.md`, `GLOSSARY.md` (Relecture, Retouche, phase de relecture) et `docs/features/kanban-vision/spec.md` décrivent la relecture, la retouche, la phase et « Terminé = `user` seul ». Le README dit la même chose. La section « Changements d'architecture » est à jour (F-009).
26. non vérifié ici. Il demande une vraie carte en production : un graphique, un commentaire `reviewer`, « En revue », puis « Terminé » par l'utilisateur. `docs/architecture.md` le note déjà comme étape manuelle, avec une sauvegarde de `/data/kanban.db` avant la migration v3. Il valide aussi l'envoi réel des images au CLI, qui n'est pas testable en CI.

Non-régression : les 1330 tests incluent les suites des étapes précédentes (kanban, orchestrateur, conversion, serveur, e2e) et toutes passent.

Lecture des reviews : la sécurité finale cycle 2 (`final-security-2.md`) est `clean`. Elle ne garde que des constats mineurs.

## Open questions
1. Faut-il regrouper les constats mineurs de `final-security-2.md` dans un ticket de durcissement après cette fonctionnalité ? Ces constats sont les séparateurs de ligne restants dans `_flat`, la coupe Python dans `render_pages`, un rapport hostile passé par `render_pages`, le seam 9 par `create_app`, `fonttools` absent de `requirements.txt`, et la sauvegarde de la base. Réponse recommandée : oui, un ticket de durcissement. Aucun ne bloque l'acceptation.
2. Qui exécute le critère 26 en production ? Réponse recommandée : l'utilisateur, après sauvegarde de `/data/kanban.db`, avant de fermer la fonctionnalité.
