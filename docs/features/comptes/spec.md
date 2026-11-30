# Spec : Kanban agentique — étape 5a : les comptes

Status: approved

> L'étape 5 ouvre le Kanban au navigateur et à quelques proches. Elle se fait en deux fonctionnalités (décision Q10) : **`comptes`** (serveur seulement, cette spec), puis **`interface`** (le front React). Cette spec livre tout ce dont le front aura besoin : comptes sur invitation, connexion déléguée à Firebase, sessions serveur, isolation des cartes, deux sources de facturation, plafonds par personne, suppression d'une carte et API `/api` complète. Elle se teste sans navigateur. Source des choix : `docs/features/kanban-etape-5-interface/decisions.md` (Q0 à Q17).

## Problem Statement

Aujourd'hui, le Kanban n'a qu'un utilisateur : moi, reconnu par un seul jeton (`KANBAN_TOKEN_USER`), et seulement par Claude Code en MCP. Je veux une interface web, et je veux la prêter à quelques proches. D'où plusieurs problèmes :

- **Un navigateur ne doit pas porter mon jeton.** Le jeton MCP vaut tous les droits. Gardé dans une page web, la moindre faille XSS le vole.
- **Le tableau ne connaît personne.** Il n'a ni comptes, ni propriétaire de carte. Un proche verrait mes cartes, et moi les siennes.
- **Je ne peux pas ouvrir le service à tout le monde.** Un inconnu qui crée un compte ne doit rien pouvoir lire ni dépenser.
- **Mon abonnement est personnel.** Les conditions d'Anthropic interdisent de le partager (Q12). Les cartes d'un proche doivent partir avec une clé API, et jamais avec mon abonnement.
- **Les dépenses n'ont qu'un plafond global.** Un proche pourrait consommer tout le budget du jour, le mien compris.
- **Le front n'a pas d'API.** Le MCP est un protocole pour les hôtes LLM. Il manque des routes HTTP simples, la liste des exécutions d'une carte, la suppression d'une carte et la dépense du jour.

## Solution

- **Firebase Authentication prouve qui est la personne** (lien par e-mail ou Google). Le serveur vérifie le jeton d'identité Firebase une seule fois, puis ouvre **sa propre session**. Firebase est caché derrière un adaptateur : le reste du code ne connaît qu'un « utilisateur vérifié ».
- **Le serveur décide qui entre.** L'accès se fait sur invitation. J'invite une adresse e-mail ; la première connexion avec cette adresse vérifiée crée le compte. Sans invitation : refus, aucune session, aucune ligne créée.
- **La session vit en base.** Le cookie `HttpOnly`, `Secure`, `SameSite=Strict` porte un identifiant aléatoire ; la base n'en garde que l'empreinte SHA-256. Une session expire après 7 jours sans usage, et dans tous les cas 30 jours après la connexion. Désactiver un compte coupe aussitôt toutes ses sessions.
- **Chaque carte a un propriétaire.** Une personne ne voit et ne touche que ses cartes. La carte d'un autre répond « introuvable » (404). Moi, l'administrateur, je gère des comptes, jamais le contenu des autres.
- **Deux sources de facturation.** Mes cartes partent avec mon abonnement ; celles d'un proche, avec la clé API. Sans clé API, la carte d'un proche ne part pas. Il n'y a jamais de repli sur l'abonnement.
- **Un plafond quotidien par personne** (1 $ par proche, 3 $ pour moi) et un plafond pour la clé API (5 $). Je les règle dans l'administration. Une carte qui ne peut pas partir ne bloque pas celles des autres.
- **Une API `/api` en JSON**, sur la même origine que le futur front, ouverte par le cookie seul. `/mcp` et l'ancienne route du livrable restent ouvertes par le jeton seul, rattaché à mon compte. Claude Code sur le Mac continue de marcher sans changement.
- **Une carte se supprime** depuis l'API web (suppression logique), jamais depuis le MCP.
- Les paramètres `subject`, `goal`, `audience` et `depth` deviennent **facultatifs** (Q15).

## User Stories

### Connexion et session

1. En tant que personne invitée, je veux me connecter avec un lien reçu par e-mail ou avec mon compte Google, afin de ne retenir aucun mot de passe de plus.
2. En tant qu'utilisateur, je veux que le serveur vérifie lui-même le jeton d'identité Firebase (signature, émetteur, audience, expiration, adresse vérifiée), afin qu'un jeton forgé ou périmé n'ouvre rien.
3. En tant qu'utilisateur, je veux que le jeton Firebase ne serve qu'à ouvrir la session, afin qu'il ne circule pas à chaque requête.
4. En tant qu'utilisateur, je veux que ma session tienne dans un cookie `HttpOnly`, `Secure`, `SameSite=Strict`, afin qu'un script de la page ne puisse pas la lire.
5. En tant qu'utilisateur, je veux que la base ne garde que l'empreinte de mon identifiant de session, afin qu'une base volée n'ouvre aucune session.
6. En tant qu'utilisateur, je veux que ma session expire après 7 jours sans usage, afin qu'un onglet oublié se ferme tout seul.
7. En tant qu'utilisateur, je veux que ma session expire 30 jours après la connexion, même utilisée sans arrêt, afin de borner la vie d'un cookie volé.
8. En tant qu'utilisateur, je veux que le rafraîchissement périodique du front n'écrive pas en base à chaque requête, afin que le serveur reste léger.
9. En tant qu'utilisateur, je veux me déconnecter, ce qui supprime ma session côté serveur et le cookie, afin que le cookie ne serve plus.
10. En tant qu'utilisateur, je veux que toute écriture par le cookie vérifie l'en-tête `Origin`, afin qu'un autre site ne puisse pas agir en mon nom (CSRF).
11. En tant qu'utilisateur, je veux qu'une session absente, inconnue ou expirée réponde 401, afin que le front sache qu'il faut se reconnecter.
12. En tant qu'utilisateur, je veux lire qui je suis (adresse, rôle), afin que le front affiche mon compte et l'accès à l'administration.
13. En tant qu'utilisateur, je veux que la vérification de Firebase soit derrière un adaptateur, afin de pouvoir changer de fournisseur sans toucher au cœur.

### Invitations et comptes

14. En tant qu'administrateur, je veux inviter une adresse e-mail, afin d'ouvrir le service à un proche, et à lui seul.
15. En tant qu'administrateur, je veux voir les invitations (adresse, date, état), afin de savoir qui peut encore entrer.
16. En tant qu'administrateur, je veux retirer une invitation pas encore utilisée, afin de corriger une erreur d'adresse.
17. En tant que personne invitée, je veux que ma première connexion avec l'adresse invitée crée mon compte, afin de ne rien avoir à faire de plus.
18. En tant qu'utilisateur, je veux que mon compte soit lié ensuite à mon identifiant Firebase stable (`uid`), et non à mon adresse, afin qu'un changement d'adresse ne donne pas mon compte à un autre.
19. En tant qu'administrateur, je veux qu'une connexion sans invitation soit refusée sans rien créer en base, afin qu'un inconnu avec un compte Firebase n'obtienne rien.
20. En tant qu'administrateur, je veux que seule une adresse **vérifiée** par Firebase consomme une invitation, afin qu'on ne puisse pas se faire passer pour un invité.
21. En tant qu'administrateur, je veux lister les comptes (adresse, rôle, statut, dépense du jour, plafond), afin de suivre qui utilise le service.
22. En tant qu'administrateur, je veux désactiver un compte, ce qui supprime aussitôt toutes ses sessions, afin d'exclure quelqu'un sans redéployer.
23. En tant qu'administrateur, je veux réactiver un compte désactivé, afin de revenir sur une exclusion.
24. En tant qu'administrateur, je veux que le serveur refuse que je désactive mon propre compte, afin de ne pas m'enfermer dehors.
25. En tant qu'administrateur, je veux que les cartes d'un compte désactivé ne partent plus, afin qu'il ne dépense plus rien.
26. En tant qu'administrateur, je veux que mon compte existe dès la migration, avec mon adresse, afin de retrouver mes cartes à ma première connexion.
27. En tant que proche, je veux que les routes d'administration me répondent « interdit », afin que le rôle soit vérifié par le serveur, pas par le front.

### Isolation des cartes

28. En tant qu'utilisateur, je veux que chaque carte appartienne à la personne qui l'a créée, afin que le tableau sache à qui elle est.
29. En tant qu'utilisateur, je veux ne voir que mes cartes, afin que mes demandes restent privées.
30. En tant qu'utilisateur, je veux que la carte d'un autre réponde 404 pour toute action (lire, modifier, déplacer, commenter, supprimer, télécharger), afin que le serveur ne révèle même pas qu'elle existe.
31. En tant qu'administrateur, je veux ne voir aucune carte de mes proches, ni par le web ni par le MCP, afin de respecter le moindre privilège.
32. En tant qu'utilisateur, je veux que l'isolation soit appliquée dans le cœur, afin que le web et le MCP suivent la même règle.
33. En tant qu'administrateur, je veux que mes cartes existantes me soient rattachées par la migration, afin de ne rien perdre.
34. En tant qu'administrateur, je veux que mon jeton MCP soit rattaché à mon compte, afin que Claude Code sur le Mac ne voie et ne crée que mes cartes.
35. En tant qu'utilisateur, je veux que seul le propriétaire passe sa carte « Terminé », afin que la validation reste humaine et personnelle.

### Facturation et plafonds

36. En tant qu'administrateur, je veux que mes cartes partent avec mon abonnement, afin de ne pas payer deux fois mon usage personnel.
37. En tant qu'administrateur, je veux que les cartes d'un proche partent avec la clé API, afin de respecter les conditions de mon abonnement.
38. En tant qu'administrateur, je veux qu'une carte d'un proche ne parte jamais avec l'abonnement, même si la clé API manque, afin qu'aucune erreur de configuration ne viole ces conditions.
39. En tant que proche, je veux un commentaire clair quand ma carte ne peut pas partir faute de clé API, afin de comprendre pourquoi elle attend.
40. En tant qu'administrateur, je veux un plafond quotidien par personne, afin qu'un proche ne consomme pas le budget des autres.
41. En tant qu'administrateur, je veux un plafond quotidien pour toute la clé API, afin de borner ce que me coûtent mes proches ensemble.
42. En tant qu'administrateur, je veux régler ces plafonds dans l'administration, sans redéployer, afin de les ajuster à l'usage.
43. En tant qu'utilisateur, je veux qu'une carte bloquée par un plafond attende le lendemain sans Échec, avec un commentaire, afin de ne rien avoir à relancer.
44. En tant qu'utilisateur, je veux qu'une carte qui ne peut pas partir ne bloque pas les cartes des autres, afin qu'un proche au plafond ne retarde personne.
45. En tant qu'utilisateur, je veux que la limite d'usage de l'abonnement ne bloque que les cartes de l'abonnement, et celle de la clé API que les cartes de la clé API, afin qu'une source épuisée n'arrête pas l'autre.
46. En tant qu'utilisateur, je veux lire ma dépense du jour, mon plafond et une éventuelle pause, afin de savoir si mes cartes vont partir.
47. En tant qu'administrateur, je veux que les exécutions d'une carte supprimée comptent toujours dans les dépenses du jour, afin qu'une suppression ne remette pas un plafond à zéro.

### Cartes par l'API web

48. En tant qu'utilisateur, je veux lister, lire, créer, modifier, déplacer et commenter mes cartes par `/api`, afin que le front fasse tout ce que fait le MCP.
49. En tant qu'utilisateur, je veux lire les exécutions d'une carte (phase, statut, coût, coût estimé, durée, dates) et son coût total, afin de savoir ce qu'elle m'a coûté.
50. En tant qu'utilisateur, je veux télécharger le livrable d'une carte par `/api`, avec mon cookie, afin de ne jamais toucher au jeton MCP.
51. En tant qu'utilisateur, je veux que le front lise les listes du modèle (rôles, types, formats, profondeurs, statuts, transitions, bornes), afin qu'il n'en code aucune en dur.
52. En tant qu'utilisateur, je veux des erreurs de même forme (`error`, `detail`), avec un code HTTP par famille, afin que le front les affiche simplement.
53. En tant qu'utilisateur, je veux qu'une erreur imprévue réponde 500 sans détail, afin qu'aucune information interne ne fuie.
54. En tant qu'utilisateur, je veux que l'identité vienne de la session, jamais du corps de la requête, afin qu'on ne puisse pas signer à la place d'un autre.
55. En tant qu'utilisateur, je veux créer une carte avec seulement le titre, la description, le type de tâche et le format, afin de ne pas remplir des champs que je n'ai pas en tête.
56. En tant qu'utilisateur, je veux que l'agent déduise le sujet du titre et de la description quand je ne le donne pas, et que le tri me demande des précisions s'il manque l'essentiel, afin que les champs facultatifs le restent vraiment.

### Suppression

57. En tant qu'utilisateur, je veux supprimer une de mes cartes, afin de garder un tableau propre.
58. En tant qu'utilisateur, je veux qu'une carte supprimée disparaisse partout (web, MCP, file de l'orchestrateur), afin qu'elle ne revienne jamais.
59. En tant qu'utilisateur, je veux que le dossier de la carte (fichiers de l'agent, livrable) soit effacé du disque, afin de ne rien garder d'inutile.
60. En tant qu'utilisateur, je veux que la suppression soit refusée pendant une exécution, afin de ne pas effacer les fichiers d'un agent au travail.
61. En tant qu'administrateur, je veux que la suppression n'existe pas dans le MCP, afin qu'un hôte LLM ne puisse rien effacer.

### Exploitation

62. En tant qu'administrateur, je veux que la migration de la base se fasse au démarrage, en une transaction, sans perte, afin de déployer sans geste manuel.
63. En tant qu'administrateur, je veux que le serveur refuse de démarrer s'il lui manque une configuration obligatoire, avec un message sans secret, afin de voir l'erreur tout de suite.
64. En tant qu'administrateur, je veux que la clé API soit facultative, afin de pouvoir déployer avant d'avoir invité qui que ce soit.
65. En tant qu'administrateur, je veux que la documentation (architecture, glossaire, README) décrive les comptes, afin de pouvoir expliquer ces choix en entretien.

## Acceptance Criteria

1. `POST /api/session` avec un jeton Firebase valide d'une adresse invitée et vérifiée répond 200 et pose un cookie `__Host-session` `HttpOnly`, `Secure`, `SameSite=Strict`, `Path=/`. Le compte est créé et l'invitation est marquée consommée. (Stories 1, 4, 14, 17)
2. Un jeton Firebase de signature fausse, d'émetteur ou d'audience fausse, expiré, ou d'adresse non vérifiée est refusé (401) sans ligne créée en base. (2, 20)
3. Une connexion valide sans invitation, ou d'un compte désactivé, est refusée (403, `access_denied`), sans session ni ligne créée. (19, 22)
4. Après la première connexion, une connexion avec le même `uid` mais une autre adresse ouvre le même compte ; une connexion avec la même adresse mais un autre `uid` est refusée. (18)
5. La table des sessions ne contient que des empreintes SHA-256 : l'identifiant du cookie n'apparaît nulle part dans la base. (5)
6. Avec une horloge injectée : une session inutilisée depuis plus de 7 jours répond 401, une session utilisée chaque jour répond 401 après 30 jours, et `last_seen_at` n'est réécrit que si la valeur en base a plus d'une heure. (6, 7, 8)
7. `DELETE /api/session` supprime la ligne de session et efface le cookie ; le même cookie répond ensuite 401. (9)
8. Toute requête `POST`, `PATCH` ou `DELETE` sur `/api`, `POST /api/session` compris, sans `Origin` ou avec une origine autre que `https://<DOMAIN>`, répond 403 sans effet. (10)
9. Toute route `/api` (hors `POST /api/session`) sans cookie valide répond 401 ; un jeton Bearer valide sur `/api` répond aussi 401. Un cookie valide sur `/mcp` ou `/cards/{id}/deliverable` répond 401. (11, 54)
10. `GET /api/me` renvoie l'adresse et le rôle du compte de la session. (12)
11. L'administrateur invite, liste et retire une invitation non consommée. Inviter une adresse déjà invitée ou déjà liée à un compte est refusé (409). Retirer une invitation consommée est refusé. (14, 15, 16)
12. L'administrateur liste les comptes avec adresse, rôle, statut, dépense du jour et plafond. Il désactive un compte : toutes ses sessions répondent 401 dès la requête suivante. Il le réactive. Il ne peut pas désactiver son propre compte (409). (21, 22, 23, 24)
13. Un compte `member` reçoit 403 sur toute route `/api/admin`. (27)
14. Pour deux comptes A et B, chaque action de A sur une carte de B (lire, modifier, déplacer, commenter, supprimer, télécharger le livrable, lister les exécutions) répond 404, avec le même corps que pour une carte inexistante. `GET /api/cards` de A ne contient aucune carte de B. (28, 29, 30)
15. Le jeton MCP agit comme le compte administrateur : `list_cards` par `/mcp` ne renvoie aucune carte d'un proche, `get_card` d'une carte d'un proche est refusé comme une carte inexistante, et `create_card` crée une carte de l'administrateur. (31, 34)
16. Après migration d'une base v3 contenant des cartes, toutes les cartes appartiennent au compte administrateur créé depuis `ADMIN_EMAIL`. Ce compte n'a pas d'`uid` ; la première connexion valide avec cette adresse le lie. Une base v1, v2 ou v3 migre en v4 en une transaction ; une base plus récente refuse de démarrer. (26, 33, 62)
17. Seul le propriétaire, sous l'acteur `user`, passe sa carte « Terminé » ; l'orchestrateur et l'administrateur sur la carte d'un proche sont refusés. (35)
18. Avec un faux runner : une carte de l'administrateur part avec la source « abonnement », une carte d'un proche avec la source « clé API ». (36, 37)
19. `build_options` d'une exécution « abonnement » met `CLAUDE_CODE_OAUTH_TOKEN` à la valeur du jeton et `ANTHROPIC_API_KEY` à vide. Une exécution « clé API » fait l'inverse. Aucun cas ne transmet les deux valeurs. (36, 37, 38)
20. Sans clé API configurée, une carte « En cours » d'un proche ne démarre pas. Elle reste « En cours » sans Échec, avec un seul commentaire automatique qui explique pourquoi ; l'abonnement n'est jamais utilisé. (38, 39)
21. Avec une horloge injectée : un proche dont la dépense du jour plus le budget de l'exécution dépasse son plafond n'a pas de nouvelle exécution. Sa carte reçoit un seul commentaire et repart après minuit UTC. Le même comportement vaut pour le plafond de la clé API, tous proches confondus. (40, 41, 43)
22. Une carte d'un proche bloquée (plafond personnel, plafond de la clé API, clé absente ou compte désactivé), d'`id` plus petit, n'empêche pas une carte éligible d'un autre compte de démarrer au même passage. (25, 44)
23. Une limite d'usage reçue sur une exécution « abonnement » met en pause les cartes de l'abonnement seulement ; une carte d'un proche démarre pendant cette pause. L'inverse est vrai pour une limite de la clé API. (45)
24. `GET /api/schedule` renvoie la dépense du jour du compte connecté, son plafond, et la fin de la pause de sa source si une pause est en cours. (46)
25. L'administrateur change le plafond d'un compte et le plafond de la clé API par `/api/admin` ; la valeur s'applique au passage suivant de l'orchestrateur, sans redémarrage. Un plafond non fini, négatif ou booléen est refusé (422). (42)
26. `GET /api/cards`, `GET /api/cards/{id}` (avec commentaires, exécutions et coût total), `POST /api/cards`, `PATCH /api/cards/{id}`, `POST /api/cards/{id}/move`, `POST /api/cards/{id}/comments` et `GET /api/cards/{id}/deliverable` font ce que font les outils MCP et la route du livrable, avec les mêmes refus. (48, 49, 50)
27. `GET /api/meta` renvoie les listes fermées et les bornes du modèle, lues dans le cœur. Un test vérifie qu'elles égalent celles du modèle. (51)
28. Chaque erreur du cœur donne `{"error": <code>, "detail": <message>}` avec le code HTTP de la table de la section « Contrat de l'API ». Une exception imprévue donne 500 avec un corps générique, et une trace `ERROR` dans le journal. (52, 53)
29. Un champ `author`, `owner_id`, `actor` ou `user_id` dans le corps d'une requête est refusé (422) ; le commentaire est signé par la session. (54)
30. `POST /api/cards` et `create_card` par MCP acceptent une carte sans `subject`, `goal`, `audience` ni `depth` ; `depth` vaut alors `summary`. Les cartes existantes restent valides. Le message envoyé à l'agent ne contient aucune ligne vide pour un champ absent. (55, 56)
31. `DELETE /api/cards/{id}` pose `deleted_at`. Ensuite, la carte est absente de `GET /api/cards` et de `list_cards`, `get_card` la refuse comme inexistante, l'orchestrateur ne la lance plus, et son dossier n'existe plus sur le disque. Ses exécutions restent en base et comptent dans les dépenses du jour. (47, 57, 58, 59)
32. `DELETE /api/cards/{id}` pendant une exécution est refusé (409) et ne touche ni à la carte ni au dossier. (60)
33. Les outils MCP restent exactement les six de l'étape 4 : aucune suppression. (61)
34. Le serveur refuse de démarrer, avec un message sans valeur secrète, si `ADMIN_EMAIL` ou `FIREBASE_PROJECT_ID` manque. Il démarre sans `ANTHROPIC_API_KEY`. (63, 64)
35. `docs/architecture.md`, `GLOSSARY.md`, `README.md` et `.env.example` décrivent les comptes, les sessions, les sources de facturation, les plafonds et les nouvelles variables. (65)
36. **Production** : après sauvegarde de la base et déploiement par le pipeline, `/health` répond 200, `/api/me` sans cookie répond 401, et Claude Code sur le Mac relit les cartes 1 et 2 par le MCP `kanban`. Une vérification en lecture seule montre qu'aucun `.credentials.json` n'existe dans `/home/app/.claude` du conteneur (ajouté le 2026-11-27). **Premier test réel** (demandé par l'élève le 2026-11-27) : une carte de l'administrateur, créée par le MCP, va jusqu'à « En revue » avec l'abonnement, **avant** que `ANTHROPIC_API_KEY` soit posée en production ; la console Anthropic ne montre aucune dépense de clé API pour cette carte. (18, 19, 33, 34, 36, 38, 62)

## Implementation Decisions

### Modèle et cœur

- **Compte** (nouveau) : identifiant, `uid` Firebase (vide jusqu'à la première connexion de l'administrateur), adresse e-mail normalisée (minuscules, sans espaces autour), rôle `admin` | `member`, statut `active` | `disabled`, plafond quotidien en dollars, dates de création et de dernière connexion.
- **Invitation** (nouveau) : adresse normalisée, date, compte qui invite, date de consommation (vide tant qu'elle n'est pas utilisée).
- **Réglages** (nouveau) : le plafond quotidien de la clé API, réglable par l'administrateur.
- **Carte** : gagne `owner_id` (obligatoire, clé étrangère vers le compte) et `deleted_at` (suppression logique).
- **L'acteur ne change pas.** `user` reste l'acteur des connexions humaines ; `triage`, `worker` et `reviewer` restent ceux de l'orchestrateur. Les méthodes humaines du cœur reçoivent en plus le **compte** de la connexion. Le cœur applique l'isolation : une carte d'un autre compte, ou supprimée, lève `CardNotFound`. Un commentaire `user` sur une carte est donc toujours du propriétaire : aucun auteur nominatif n'est ajouté.
- Les méthodes de l'orchestrateur (`start_run`, `finish_run`, `recover_interrupted_runs`, `schedule`) restent sans compte et voient toutes les cartes non supprimées.
- Nouvelles méthodes humaines : lister les exécutions d'une carte, supprimer une carte (refusée si une exécution est en cours, `CardLocked`), lire la dépense du jour d'un compte.
- Nouvelles règles de comptes, pures et dans le cœur : consommer une invitation (adresse vérifiée exigée, une seule fois), lier un `uid`, refuser une adresse liée à un autre `uid`, désactiver (et supprimer les sessions dans la même transaction), refuser la désactivation de soi, inviter une adresse déjà présente.
- `ReportParams` : `subject`, `goal`, `audience` deviennent facultatifs (absents ou de 1 à 1 000 caractères) ; `depth` vaut `summary` par défaut. `task_type` et `output_format` restent obligatoires.
- La file de l'orchestrateur n'est plus « la plus petite carte » : `Board.schedule` donne les cartes candidates dans l'ordre des `id`, avec, pour chacune, le rôle et le statut de son propriétaire et la dépense du jour de ce propriétaire, plus la dépense du jour de la clé API. L'orchestrateur prend la première carte qui peut partir.

### Base

- Schéma `user_version = 4`, migré au démarrage sous `BEGIN IMMEDIATE`, depuis v1, v2 ou v3, avec `foreign_key_check`. Nouvelles tables `users`, `invitations`, `sessions`, `settings` ; `cards` reconstruite avec `owner_id NOT NULL` et `deleted_at`.
- La migration crée le compte administrateur depuis `ADMIN_EMAIL` (rôle `admin`, `uid` vide, plafond 3 $) et lui rattache toutes les cartes. Elle pose le plafond de la clé API à 5 $.
- `sessions` : empreinte SHA-256 de l'identifiant (clé), compte, date de création, `last_seen_at`. Les sessions expirées sont supprimées à leur lecture et au démarrage.
- Les exécutions ne sont jamais supprimées. La dépense d'un compte se calcule par jointure des exécutions avec le propriétaire de la carte, cartes supprimées comprises.
- Sauvegarder `/data/kanban.db` avant le déploiement (artefact du workflow `backup.yml`).

### Identité (adaptateur Firebase)

- Un port `IdentityVerifier` : il reçoit un jeton et renvoie un utilisateur vérifié (`uid`, adresse, adresse vérifiée oui ou non), ou lève une erreur d'identité.
- L'adaptateur Firebase vérifie la signature RS256 avec les clés publiques de Google (téléchargées avec délai borné, gardées selon `Cache-Control`), `kid` connu, `aud` = `FIREBASE_PROJECT_ID`, `iss` = `https://securetoken.google.com/<FIREBASE_PROJECT_ID>`, `exp` futur, `iat` et `auth_time` passés, `sub` non vide. Tout autre algorithme est refusé.
- Clés publiques inaccessibles : 503, aucune session. Le choix de la bibliothèque (une bibliothèque JWT légère ou le SDK `firebase-admin`) revient à l'architecte ; le plus léger est préféré.
- Les tests utilisent un faux vérificateur. L'adaptateur réel se teste avec des clés RSA générées dans le test et un faux téléchargement de clés.
- Défense en profondeur hors code : fermer les inscriptions publiques côté Firebase si la console le permet, sans s'y fier.

### Sessions et gardiens

- `POST /api/session` : `Origin` vérifiée, jeton Firebase vérifié, règles de comptes du cœur, puis identifiant de 32 octets (`secrets.token_urlsafe(32)`) dans le cookie `__Host-session` (`HttpOnly`, `Secure`, `SameSite=Strict`, `Path=/`, sans `Domain`, `Max-Age` de 30 jours).
- Expiration : 7 jours d'inactivité, 30 jours au plus après la création. `last_seen_at` n'est réécrit que si la valeur en base a plus d'une heure.
- **Un seul mode par route, séparé par préfixe** (Q11) : `/api/*` par cookie seul ; `/mcp` et `/cards/{id}/deliverable` par Bearer seul, inchangés, rattachés au compte administrateur. Le livrable existe sous deux routes qui appellent le même service.
- `Origin` vérifiée sur toute écriture de `/api` : elle doit égaler `https://<DOMAIN>`. Absente ou autre : 403.
- Le mode stdio (`python -m app.kanban`) agit comme le compte administrateur.

### Contrat de l'API

Toutes les routes répondent en JSON, sauf le livrable.

| Méthode et route | Rôle |
|---|---|
| `POST /api/session` `{ "id_token" }` | ouvre la session |
| `DELETE /api/session` | ferme la session |
| `GET /api/me` | adresse et rôle |
| `GET /api/meta` | listes fermées, transitions permises et bornes du modèle |
| `GET /api/cards?status=&role=` | mes cartes |
| `GET /api/cards/{id}` | carte, commentaires, exécutions, coût total |
| `POST /api/cards` | création |
| `PATCH /api/cards/{id}` | modification (`params` fusionné champ par champ) |
| `POST /api/cards/{id}/move` `{ "status" }` | déplacement (annulation, acquittement, rejet, « Terminé » compris) |
| `POST /api/cards/{id}/comments` `{ "body" }` | commentaire signé par la session |
| `DELETE /api/cards/{id}` | suppression logique |
| `GET /api/cards/{id}/deliverable` | livrable en pièce jointe (`nosniff`, `no-store`) |
| `GET /api/schedule` | ma dépense du jour, mon plafond, pause de ma source |
| `GET /api/admin/users` | comptes |
| `PATCH /api/admin/users/{id}` `{ "status"?, "daily_budget_usd"? }` | désactiver, réactiver, plafond |
| `GET /api/admin/invitations` | invitations |
| `POST /api/admin/invitations` `{ "email" }` | inviter |
| `DELETE /api/admin/invitations/{id}` | retirer une invitation non consommée |
| `GET /api/admin/settings`, `PATCH /api/admin/settings` `{ "api_key_daily_budget_usd" }` | plafond de la clé API |

Erreurs : `{ "error": "<code>", "detail": "<message du cœur>" }`.

| Cas | HTTP |
|---|---|
| `CardNotFound` (inexistante, d'un autre compte ou supprimée) | 404 |
| `InvalidInput`, `EditRefused`, champ d'identité dans le corps | 422 |
| `TransitionRefused`, `CardLocked`, `CardFailed`, conflit de comptes | 409 |
| `ActorNotAllowed`, `Origin` refusée, route d'administration pour un `member` | 403 |
| connexion refusée (sans invitation, compte désactivé) | 403 `access_denied` |
| session absente ou expirée, jeton Firebase invalide | 401 |
| clés publiques de Firebase inaccessibles | 503 |
| erreur imprévue | 500, corps générique |

L'adaptateur web est fin : il traduit HTTP et cœur, sans règle métier. Il n'importe ni `mcp` ni `claude_agent_sdk`.

### Orchestrateur et facturation

- `AgentRequest` gagne la **source de facturation** : `subscription` pour une carte d'un compte `admin`, `api_key` pour une carte d'un compte `member`. L'orchestrateur la choisit d'après le rôle du propriétaire.
- `SdkRunner` pose explicitement les deux variables à chaque exécution : la valeur de la source choisie, et une chaîne vide pour l'autre. Il vide aussi `ANTHROPIC_AUTH_TOKEN` (ajouté le 2026-11-27). C'est nécessaire car `ANTHROPIC_API_KEY` est prioritaire dans le CLI et le processus du serveur connaît les deux valeurs.
- Une carte ne part pas, sans Échec et avec un seul commentaire automatique, si : son propriétaire est désactivé (aucun commentaire dans ce cas), son plafond personnel serait dépassé, la clé API manque pour un `member`, ou le plafond de la clé API serait dépassé. Elle repart dès que la cause disparaît. Elle ne bloque pas les cartes suivantes.
- La pause de limite d'usage devient **une pause par source** : `subscription` et `api_key` ont chacune leur heure de reprise.
- `DAILY_BUDGET_USD` reste un **plafond absolu, toutes sources confondues**. Son défaut passe de 3 à 8 $ (3 $ pour moi plus 5 $ de clé API). Les plafonds réglables vivent en base.
- Plafonds par défaut : 1 $ par jour par `member`, 3 $ pour l'`admin`, 5 $ pour la clé API. La limite mensuelle de 20 $ se pose dans la console Anthropic, hors code.

### Configuration et déploiement

- Nouvelles variables : `ADMIN_EMAIL` (obligatoire, variable GitHub), `FIREBASE_PROJECT_ID` (obligatoire, variable GitHub, non secrète), `ANTHROPIC_API_KEY` (facultative, secret GitHub) à côté de `CLAUDE_CODE_OAUTH_TOKEN`. `.env.example` et `deploy.yml` les listent ; `test_deploy.py` vérifie les listes.
- La configuration Firebase du front (clé publique du projet Web) relève de `interface`.

### Documentation

- `GLOSSARY.md` : nouveaux termes **Compte**, **Propriétaire**, **Invitation**, **Session**, **Administrateur**, **Proche**, **Source de facturation**, **Plafond personnel**, **Suppression** ; mise à jour de **Acteur** (`user` = une connexion humaine, le compte dit laquelle), de **Plafond quotidien** et de **Limite d'usage** (par source).
- `docs/architecture.md` : modules, routes, données, invariants et menaces des comptes.
- `README.md` : créer le projet Firebase, poser les variables, inviter un proche, sauvegarder avant migration.

## Testing Decisions

- **Un bon test passe par l'extérieur** : une route HTTP, un outil MCP, un passage de l'orchestrateur. Il ne lit ni table ni attribut privé, sauf pour prouver une propriété de stockage (empreintes seules, crit. 5 ; exécutions gardées, crit. 31).
- **Seam principal : `create_app`**, appelé par un client HTTP ASGI avec un faux `IdentityVerifier`, un faux runner et une horloge injectée. Il couvre les sessions, l'`Origin`, les invitations, les comptes, l'isolation, l'API, la suppression et le contrat d'erreurs. C'est le seul nouveau point d'injection (`IdentityVerifier`), à côté du `runner` et de l'horloge existants.
- **Seams existants** :
  - `Orchestrator.reconcile_once()` avec `tests/orchestrator_fakes.py` : source de facturation, plafonds, file sans blocage, pause par source ;
  - `build_options` : variables d'environnement de chaque source ;
  - `create_server` et `/mcp` : isolation par le jeton MCP, six outils, paramètres facultatifs ;
  - `open_board` sur un fichier : migration v1, v2 et v3 vers v4.
- **F-014** : chaque refus se teste par l'entrée exposée (route `/api` ou outil MCP), pas seulement par le cœur.
- **F-016** : chaque règle de sécurité a un test qui échoue si on la retire : `Origin`, expiration, empreinte, isolation par action, source de facturation, `alg` refusé.
- **Adaptateur Firebase** : jetons signés dans le test par des clés RSA générées, téléchargement de clés simulé ; un cas par vérification (signature, `kid`, `aud`, `iss`, `exp`, `iat`, `alg`, adresse non vérifiée, clés inaccessibles).
- Antériorité : `tests/test_server.py` et `test_deliverable.py` (application composée), `test_orchestrator_guards.py` (plafond quotidien, limite d'usage), `test_kanban_migration.py`, `test_sdk_runner.py`, `test_kanban_mcp.py`.

## Out of Scope

- Le front (React, Vite, shadcn/ui, maquettes) et l'outillage TypeScript : fonctionnalité `interface`.
- La connexion Apple (programme développeur payant) : plus tard, sans changement chez nous.
- Des jetons MCP personnels pour les proches : plus tard, sans migration grâce à `users` et `owner_id`.
- Une clé API par proche (secrets tiers sur le serveur).
- Une corbeille ou la restauration d'une carte supprimée.
- L'envoi d'e-mails par le serveur : Firebase envoie les liens de connexion, et l'administrateur prévient lui-même ses proches.
- L'expiration des invitations, une limite de débit sur `/api/session`, l'audit détaillé des actions de l'administrateur.
- Le passage en SSE (Q4 : rafraîchissement périodique côté front).
- Les mineurs ouverts des durcissements précédents.

## Further Notes

- **Tarifs et quotas de Firebase** (Q6 bis, lus le 2026-11-27 dans la documentation de Firebase et de Google Cloud) :
  - offre gratuite (Spark) : **5 e-mails de lien de connexion par jour** pour tout le projet ; 25 000 avec un compte de facturation (Blaze) ;
  - utilisateurs : gratuit jusqu'à 50 000 actifs par mois ; avec Identity Platform sur Spark, 3 000 actifs par jour ;
  - conséquence : 5 liens par jour suffisent pour un petit cercle, car une session dure 7 à 30 jours et la connexion Google n'envoie aucun e-mail. Passer en Blaze seulement si la limite gêne, avec une alerte de budget ;
  - fermer les inscriptions publiques : un réglage de la console après le passage à Identity Platform, à confirmer dans la console. La défense réelle reste l'invitation, vérifiée par le serveur.
- **Choix pris dans cette spec, pas tranchés dans `decisions.md`** (tous confirmés par l'élève le 2026-11-27) :
  1. ✅ confirmé le 2026-11-27 : `DAILY_BUDGET_USD` reste un plafond absolu toutes sources confondues, avec un défaut à 8 $. C'est un filet hors de la base, qu'une erreur de réglage dans l'administration ne peut pas dépasser ;
  2. ✅ confirmé le 2026-11-27 : le compte administrateur est créé par la migration depuis `ADMIN_EMAIL` (variable GitHub), puis lié à l'`uid` par la première connexion avec cette adresse vérifiée. Une commande lancée par `ssh` a été écartée : la production ne se modifie que par le pipeline ;
  3. ✅ confirmé le 2026-11-27 : une carte bloquée (clé API absente, plafond) attend « En cours » sans Échec, avec un seul commentaire, comme le plafond quotidien actuel. Elle n'a rien raté : elle attend une ressource. L'Échec, qu'il faudrait acquitter, a été écarté ;
  4. ✅ confirmé le 2026-11-27 : la pause de limite d'usage devient une pause par source. Les deux sources sont deux comptes distincts chez Anthropic, et le quota de l'abonnement est partagé avec Claude Code sur le Mac : une pause globale bloquerait les proches sans raison ;
  5. ✅ confirmé le 2026-11-27 : le cookie s'appelle `__Host-session`. Le navigateur refuse un cookie à ce préfixe sans `Secure`, sans `Path=/` ou avec un `Domain` : un sous-domaine ne peut ni le lire ni l'écraser (fixation de session). Le développement local du front (`localhost` ou HTTPS) se règle dans `interface` ;
  6. ✅ confirmé le 2026-11-27 : une connexion refusée répond le même `access_denied` (« Accès sur invitation »), que l'invitation manque ou que le compte soit désactivé. Le serveur ne révèle pas l'état d'un compte, et il n'y a qu'un chemin à tester.
- **Avant d'inviter un proche** (ajouté le 2026-11-27, validé par l'élève) : poser le pare-feu de sortie du conteneur, un ticket `tooling` séparé. Avec des comptes, un proche peut pousser `WebFetch` vers une adresse privée par un nom DNS public (SSRF). Le README le dit.
- **Production** : sans le front, aucune connexion par navigateur n'est possible après cette fonctionnalité. La vraie connexion Firebase sera vérifiée en production par `interface`. Ici, le critère 36 vérifie la migration et que le MCP n'a rien perdu.
- **Menaces à porter dans l'architecture** : jeton Firebase rejoué ou forgé, fixation et vol de session, CSRF, confusion d'adresse (adresse non vérifiée, changement d'adresse), contournement de l'isolation par une route oubliée, mauvaise source de facturation, administrateur qui s'enferme dehors, suppression pendant une exécution, dépense hors plafond par un proche.
- Ordre de fusion : `comptes`, puis `interface`, sur la même branche de l'étape 5 ou sur deux branches ; `comptes` part de `main` = `2b54694`, qui contient l'étape 4.
