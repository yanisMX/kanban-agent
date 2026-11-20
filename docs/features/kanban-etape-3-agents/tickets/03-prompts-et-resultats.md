# 03: Prompts versionnés et résultats structurés revalidés

Status: in-progress
Blocked by: 00
Spec stories: 11, 16, 17, 20, 25, 26, 27, 28, 29, 31
Security boundary: yes

## What to build
Les consignes des agents vivent dans des fichiers Markdown versionnés (section `prompts.py` de l'architecture) : règle commune des données, rôle du tri, *Definition of Ready* du rôle Rapport, règles du rôle Rapport, un workflow par type de tâche. Le chargement refuse un fichier manquant ou vide, dont un workflow absent pour un type de tâche. Le prompt système ne dépend que de la phase, du rôle et du type de tâche ; le message utilisateur enveloppe la carte, sa surcharge de workflow et tout son fil, échappés. Les résultats du tri et du Rapport sont revalidés avec leurs bornes. Le contenu des workflows est rédigé ici et relu par l'utilisateur avant la fusion.

## Acceptance criteria
- [ ] Deux cartes de même rôle et même type, avec titre, description, surcharge et fil différents, donnent un prompt système identique octet pour octet
- [ ] La surcharge et chaque commentaire apparaissent dans le message utilisateur, jamais dans le prompt système
- [ ] Un commentaire contenant la balise de fin d'enveloppe ne la ferme pas
- [ ] Chaque type de tâche a son workflow ; un dossier sans l'un d'eux refuse de se charger en nommant le fichier
- [ ] Les règles du rôle disent : écrire `rapport.md` à la racine du dossier, citer ses sources, rester dans le dossier, français sauf demande contraire, une surcharge ne remplace que le workflow
- [ ] `needs_info` avec 0 ou 6 questions, `ready` avec une question, question trop longue, champ en trop, résumé vide : tous invalides

## Seams under test
Seam 4 de l'architecture : fonctions pures `load_prompts`, `system_prompt`, `user_message`, `model_validate` des résultats.

## Notes
Critères 10, 11, 15 de la spec. Menaces M4, M5, M6. Exigence de l'utilisateur (Q12 bis) : rien de la carte n'entre dans le prompt système.
