# Étude comparative : trois Kanban de référence

Date : 2026-12-02. But : trouver des idées de parcours et de design pour le Kanban agentique.

## Les trois outils retenus

| Outil | Pourquoi lui |
|---|---|
| **Linear** | Référence du design sombre, dense et rapide. Il délègue déjà des tickets à des agents IA. |
| **GitHub Projects + agent Copilot** | Le parcours « je confie un ticket à un agent, je suis son travail, je relis son livrable » le plus abouti. |
| **Trello** | Le Kanban grand public : la création de carte et le détail de carte les plus simples. |

## Ce que fait chaque outil

### Linear
- **Déléguer n'est pas assigner.** Un agent travaille sur le ticket, mais un humain en reste responsable. C'est déjà notre modèle : l'agent livre, `user` seul valide.
- **Statut de l'agent sur la carte.** Depuis mai 2026, la carte porte un pied « délégation » : le nom de l'agent et son statut en direct.
- **Plusieurs délégations en parallèle**, et une vue filtrée « par délégué » pour suivre ce que font les agents.
- **Le tri peut déléguer seul** : une règle de tri confie le ticket à un agent.
- **Clavier d'abord** : une touche crée un ticket, ⌘K ouvre la palette de commandes.
- **Design** : fond presque noir, une seule couleur d'accent, texte secondaire très atténué, beaucoup d'espace, aucun cadre superflu.

### GitHub Projects + agent Copilot
- **Confier = assigner le ticket à Copilot.** L'agent ouvre aussitôt un brouillon de livrable lié au ticket. Le fil du ticket affiche cet événement.
- **Journal de session en direct** (« View session ») : on voit les étapes de l'agent et les outils qu'il utilise. On peut arrêter la session depuis ce journal.
- **Notification à la fin** : l'agent demande une relecture.
- **Le retour se fait sur le livrable**, pas sur le ticket : on commente le livrable, et l'agent repart de ce commentaire.
- **Celui qui a demandé le travail ne peut pas l'approuver seul** : la relecture reste humaine.

### Trello
- **Ajout rapide** : « Ajouter une carte » en bas de chaque colonne, un titre, Entrée, et la carte existe. Le détail vient après.
- **Boîte de réception** personnelle : on note une idée vite, on la range plus tard.
- **Détail de carte (nouvelle version, 2025)** : un menu « Ajouter » juste sous le titre, et les actions rares dans un menu « … » en haut à droite.
- **Raccourcis** : `?` affiche l'aide, `n` ajoute une carte sous la carte survolée.

## Ce que nous faisons déjà bien
- La responsabilité humaine : l'agent livre, seul `user` passe une carte en « Terminé » (comme Linear et Copilot).
- Le refus avec commentaire repart vers l'agent (comme le commentaire sur le livrable de Copilot).
- Le thème sombre épuré et l'accent unique (comme Linear).

## Idées à reprendre, par ordre de valeur

| # | Idée | Inspiré de | Coût | Valeur |
|---|---|---|---|---|
| 1 | **Notification de fin** : titre de l'onglet « (1) Kanban agentique » et message discret quand une carte passe « En revue » ou « Précisions demandées ». | Copilot | faible (front seul, données déjà lues toutes les 5 s) | forte : on n'attend plus devant l'écran |
| 2 | **Pied d'agent sur la carte** : « Rapport · Sonnet — rédaction · 1 min 20 », temps écoulé qui avance. | Linear | faible (front seul) | forte : on voit que l'agent vit |
| 3 | **Raccourcis clavier** : `n` nouvelle carte, `Échap` ferme, `?` aide. | Linear, Trello | faible | moyenne |
| 4 | **Ajout rapide** en bas de « À faire » : un titre, Entrée, puis le tiroir s'ouvre pré-rempli pour compléter la description, le type et le format. | Trello | moyen (la spec exige 4 champs) | moyenne |
| 5 | **Actions rares dans un menu « … »** du tiroir (Supprimer, Modifier) ; actions principales seules en bas. | Trello | faible | moyenne : moins de boutons |
| 6 | **Coût et âge sur la carte**, comme la maquette v5 (« 0,85 $ · 3 h »). | maquette | moyen (le coût n'est pas dans `GET /api/cards`) | moyenne |
| 7 | **Journal d'exécution en direct** dans le tiroir : étapes de l'agent (recherche, rédaction, conversion, relecture). | Copilot | fort (le serveur doit publier les étapes) | forte, mais plus tard |
| 8 | **Vue « À traiter »** : les cartes qui attendent `user` (Prêt à valider, Question du tri, Échec). | Linear (Inbox) | moyen | moyenne quand le tableau grandit |

**Recommandation** : faire 1, 2, 3 et 5 dans un petit ticket de front (aucun changement de serveur). Garder 6 et 7 pour une fonctionnalité suivante, car elles touchent l'API.

## Sources
- Linear : [AI Agents](https://linear.app/docs/agents-in-linear), [page Agents](https://linear.app/agents), [Changelog](https://linear.app/changelog), [How we use Linear Agent](https://linear.app/blog/how-we-use-linear-agent-at-linear)
- GitHub : [Using Copilot to work on an issue](https://docs.github.com/en/copilot/using-github-copilot/coding-agent/using-copilot-to-work-on-an-issue), [Track Copilot sessions](https://docs.github.com/en/copilot/how-tos/use-copilot-agents/coding-agent/track-copilot-sessions), [Microsoft Learn : assigning and tracking tasks](https://learn.microsoft.com/en-us/training/modules/github-copilot-code-agent/3-assign-track-troubleshoot-copilot-code-agent-tasks)
- Trello : [New card back](https://support.atlassian.com/trello/docs/new-card-back/), [Trello Inbox](https://support.atlassian.com/trello/docs/trello-inbox/), [Keyboard shortcuts](https://support.atlassian.com/trello/docs/keyboard-shortcuts-in-trello/)
