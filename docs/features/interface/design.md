# Design : interface web du Kanban

Status: approved

La maquette retenue par l'élève fait office de design : `prototype/interface/maquette-v5.html`, choisie au fil des décisions Q14 à Q17 (`docs/features/kanban-etape-5-interface/decisions.md`), du 2026-11-21 au 2026-11-27.

- Thème sombre épuré ; 4 colonnes (« Précisions demandées » sous « À faire ») ; détail et création dans un tiroir à droite ; fil en conversation.
- Animations : agent au travail, glissement FLIP d'une carte qui change de colonne, coupées sous `prefers-reduced-motion`.
- Mobile (moins de 900 px) : colonnes à 86 % avec aimantation, tiroirs plein écran, barre du haut sur une ligne, menu « Compte » (☰).
- Vérification visuelle : `prototype/interface/capture.mjs` (bureau 1440 × 900, iPhone 13).

Composants : shadcn/ui (Radix + Tailwind), règles du skill `frontend` de l'usine.
