# 12: Borne des notes de graphiques du juge

Status: in-progress
Blocked by: 11
Spec stories: 3, 4
Security boundary: yes

## What to build
`LocalCardFiles.review_material` borne les notes de graphiques envoyées au juge. Elle garde les `MAX_CHARTS` premières notes, puis ajoute une seule ligne « … N autres blocs de graphique omis » s'il en reste. `review_comment` remplace `\r` et `\n` par une espace dans `location`, `problem` et `fix`. Le juge ne peut donc plus écrire de fausses lignes numérotées ni un faux en-tête dans le commentaire signé `reviewer`. La ligne R11 de `architecture.md` cite la nouvelle borne.

## Acceptance criteria
- [ ] Un rapport avec plus de `MAX_CHARTS` blocs de graphique donne au juge `MAX_CHARTS` notes au plus, plus une ligne qui donne le nombre de blocs omis
- [ ] Un rapport avec `MAX_CHARTS` blocs ou moins donne toutes ses notes, sans ligne d'omission
- [ ] Les notes du juge restent sous une taille fixe, même pour un rapport de près de 2 Mo fait de blocs vides
- [ ] Un retour à la ligne (`\n`, `\r`) dans un champ d'une critique devient une espace dans le commentaire `reviewer`
- [ ] Retirer la borne des notes rend un test rouge, et retirer le remplacement des retours à la ligne aussi (F-016)
- [ ] La ligne R11 de la section « Menaces » de `architecture.md` cite la borne des notes
- [ ] Tous les tests existants passent

## Seams under test
`LocalCardFiles.review_material` sur un dossier temporaire ; `review_comment` sur un `ReviewResult` validé.

## Notes
Ticket ajouté après le constat bloquant [cost] de `reviews/final-security.md` (R11), avec l'accord de l'utilisateur le 2026-11-26. Il traite aussi le constat mineur [injection] des reviews 07-1, 07-2, 07-security-1 et final-security. Les autres constats mineurs de la sécurité finale restent pour un ticket de durcissement.
