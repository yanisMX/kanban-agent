# 14: Thème de la maquette v5

Status: in-progress
Blocked by: 10
Spec stories: 52, 55
Security boundary: no

## What to build
La spec fixe le thème : « sombre seulement, comme la maquette v5 » (section Décisions, Q16, Q17), et `design.md` (approuvé) désigne `prototype/interface/maquette-v5.html` comme design. Aucun ticket ne l'applique : après le ticket 10, `web/src/styles/index.css` ne porte que la mise en page mobile et le focus, et les composants n'ont presque aucune classe de style. Le tableau s'affiche fonctionnel mais nu.

- `index.css` : jetons de la maquette (`--bg`, `--panel`, `--raised`, `--line`, `--line-2`, `--ink`, `--muted`, `--faint`, `--accent`, `--ok`, `--warn`, `--bad`, `--agent` et leurs `-soft`, `--radius`) exposés à Tailwind par `@theme` ; fond, police et boutons de base (primaire, danger, discret) comme la maquette.
- Composants (classes Tailwind sur les jetons, sans nouvelle dépendance) : `TopBar`, `Board`, `Column`, `CardTile` (pastilles de statut, Échec, budget), `AgentWorking`, `CardDrawer`, `Thread`, `RunsPanel`, `CardActions`, `CardForm`, `AccountMenu`, `SignInPage`, `AdminPage`, `NotFoundPage`, `components/ui/*`.
- La mise en évidence « Nouvelle » (ticket 07) devient visible : anneau sur `--accent`.
- Contraste : texte ≥ 4,5:1 et éléments d'interface ≥ 3:1 sur leur fond (`--muted` sur `--panel` compris) ; focus visible gardé (critère 32).
- Repris de la review 10-3 : marge horizontale de la barre du haut (le bouton « Compte » touche le bord à 390 px) ; plein écran sous 900 px réservé au tiroir (classe propre), pas à tout `[role="dialog"]`.
- Rien ne change dans le comportement, le texte ou le balisage accessible.

## Acceptance criteria
- [ ] `index.css` déclare les jetons de la maquette avec ses valeurs, exposés par `@theme` (seam 7 : test qui lit le fichier).
- [ ] Les couples encre/fond de la maquette utilisés ont un contraste ≥ 4,5:1, et les bordures de focus ≥ 3:1 (seam 7 : calcul sur les valeurs des jetons).
- [ ] La carte mise en évidence porte une classe d'anneau sur l'accent ; une carte en Échec porte la couleur `--bad` ; « Agent au travail » la couleur `--agent` (seam 2).
- [ ] Tous les tests existants passent

## Seams under test
2, 7. Vérification visuelle par la capture du ticket 11 (bureau 1440 × 900, iPhone 13), à comparer à `prototype/interface/capture.mjs` sur la maquette.
