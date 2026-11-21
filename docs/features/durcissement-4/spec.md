# Spec : durcissement 4 (après l'étape 3)

Status: approved

## Problème
L'étape 3 est en production : des agents lisent du contenu web non fiable, écrivent dans le dossier de leur carte, et le serveur convertit leur rapport. La revue de sécurité finale et le premier vrai rapport (carte 2, 2026-11-21) ont laissé des défauts mineurs :
- un long tableau du rapport déborde en PDF (lignes superposées, illisibles) ;
- l'agent peut lister des noms de fichiers hors de sa carte par des accolades dans un motif `Glob` ;
- rien n'empêche l'agent de viser le réseau interne par `WebFetch` (SSRF) ;
- aucun test ne prouve que le CLI de Claude ignore un `.claude/settings.json` posé dans le dossier de la carte (règle R-001) ;
- quelques chemins de l'orchestrateur et de la route du livrable manquent de bornes ;
- le contrat d'import du SDK peut vieillir sans qu'on le voie, et du code mort traîne.

## Solution
Le PDF coupe un tableau d'une page à l'autre. Le garde de chemins refuse les motifs à accolades ou à `..`. Le garde refuse aussi les URL de `WebFetch` qui visent une adresse privée, un nom sans point ou un autre schéma que `https`. Un test lance le vrai CLI hors ligne pour prouver qu'il ignore la configuration du dossier. L'orchestrateur borne la pause d'usage à 24 h et ne dépend plus d'une lecture de carte pour annuler une exécution orpheline. La route du livrable refuse un lien symbolique au moment même de l'ouverture. Un test vérifie que le contrat du SDK couvre chaque module de l'orchestrateur. Le ménage retire ce qui ne sert plus.

## User stories
1. En tant qu'utilisateur, je veux qu'un tableau plus long qu'une page se poursuive sur la page suivante dans le PDF, pour que la grille d'un rapport reste lisible.
2. En tant qu'utilisateur, je veux que les colonnes d'un tableau du PDF aient une largeur adaptée à leur contenu, pour qu'une colonne de numéros ne prenne pas la place du texte.
3. En tant que propriétaire du serveur, je veux que le garde refuse un motif `Glob` ou un `glob` de `Grep` contenant `{`, `}` ou `..`, pour que l'agent ne liste aucun nom de fichier hors de sa carte.
4. En tant que propriétaire du serveur, je veux que le garde refuse un `WebFetch` vers une IP littérale privée, de boucle locale, lien-local (dont `169.254.169.254`) ou réservée, sous toutes ses écritures, pour que l'agent n'atteigne ni les métadonnées du serveur ni le réseau interne.
5. En tant que propriétaire du serveur, je veux que le garde refuse un `WebFetch` vers un nom sans point (`localhost`, `agent`, `caddy`) ou un schéma autre que `https`, pour que l'agent n'atteigne pas les services Docker internes par leur nom.
6. En tant que propriétaire du serveur, je veux un test qui lance le CLI de Claude hors ligne avec les options de l'orchestrateur, dans un dossier qui contient un `.claude/settings.json` piégé, et qui prouve que ce fichier est ignoré, pour qu'une mise à jour du SDK qui change ce comportement casse un test.
7. En tant que propriétaire du serveur, je veux que la pause sur limite d'usage ne dépasse jamais 24 h, quelle que soit l'heure de reprise annoncée, pour qu'une valeur absurde ne suspende pas l'orchestrateur indéfiniment.
8. En tant que propriétaire du serveur, je veux que l'annulation d'une exécution orpheline ne dépende pas d'une lecture de la carte, pour qu'une erreur persistante sur cette carte ne fasse pas échouer chaque passage.
9. En tant que propriétaire du serveur, je veux que la route du livrable refuse un fichier qui est un lien symbolique au moment de son ouverture, pour fermer l'écart entre la vérification et la lecture.
10. En tant que mainteneur, je veux un test qui échoue si un module de l'orchestrateur, autre que l'adaptateur SDK, n'est pas soumis au contrat « seul l'adaptateur importe le SDK », pour qu'un nouveau module ne lui échappe pas.
11. En tant que mainteneur, je veux que les dépendances, la configuration et les tests ne gardent aucune trace de l'ancienne API (`fastapi`, commentaire de durée du `Caddyfile`, `AGENT_TOKEN` posé dans les tests), pour que le dépôt décrive ce qui existe.
12. En tant que mainteneur, je veux que l'architecture de l'étape 3 décrive la protection réelle de M16 (routes en 404) et range le SSRF résiduel parmi les risques acceptés, pour que la documentation ne promette rien que le code ne fait pas.

## Critères d'acceptation
1. Un `rapport.md` contenant un tableau d'au moins 60 lignes est converti en PDF sans erreur ; le texte de la première et de la dernière ligne du tableau se trouve dans le PDF, sur des pages différentes, et aucune ligne n'est imprimée par-dessus une autre (le texte extrait de chaque ligne est intact). (US 1)
2. Dans le PDF d'un tableau à trois colonnes dont la première contient des numéros courts, la première colonne est plus étroite que les autres. (US 2)
3. `check_tool_call` refuse `Glob` avec `pattern` contenant `{`, `}` ou `..` (dont `{..,x}/{..,y}/*` et `a/../../b`), et `Grep` avec `glob` contenant les mêmes motifs ; il accepte toujours `**/*.md` et `notes/*.txt`. (US 3)
4. `check_tool_call` refuse `WebFetch` quand l'hôte de l'URL est une IP littérale non publique, y compris : `127.0.0.1`, `10.0.0.5`, `172.16.0.1`, `192.168.1.1`, `169.254.169.254`, `0.0.0.0`, `[::1]`, `[fc00::1]`, `[::ffff:127.0.0.1]`, `2130706433`, `0x7f.0.0.1`, `0177.0.0.1`. Il accepte `https://example.com/page` et `https://93.184.215.14/`. (US 4)
5. `check_tool_call` refuse `WebFetch` quand l'URL n'est pas en `https`, n'a pas d'hôte, contient des identifiants (`user@host`), ou que son hôte n'a pas de point (`localhost`, `agent`, `caddy`) ou se termine par `.localhost` (RFC 6761). Le message de refus ne contient pas l'URL complète. (US 5)
6. Un test lance le CLI fourni par le SDK épinglé, sans identifiants, avec les options de l'orchestrateur, dans un dossier contenant un `.claude/settings.json` dont un hook `SessionStart` créerait un fichier témoin : le fichier témoin n'existe pas après l'exécution. Un test témoin, identique mais avec les sources de réglages par défaut, constate que le fichier témoin est créé. Si le CLI ne peut pas démarrer, les deux tests échouent (aucun saut). (US 6)
7. Après une exécution `rate_limited` annonçant une reprise dans 3 jours, l'orchestrateur reprend au plus tard 24 h après ; une reprise annoncée dans 2 h reste à 2 h. (US 7)
8. Quand la lecture de la carte d'une exécution orpheline lève une erreur à chaque passage, l'annulation de cette exécution aboutit quand même, et le passage ne lève pas d'exception. (US 8)
9. Quand le fichier livrable est un lien symbolique, y compris s'il le devient entre la vérification et l'ouverture, la route répond 404 sans lire la cible. (US 9)
10. Un test liste les modules de `app/orchestrator/` et échoue si l'un d'eux, hors `sdk_runner`, n'est pas source du contrat d'import du SDK. (US 10)
11. `fastapi` n'apparaît plus dans `requirements.txt` ni dans les dépendances de `pyproject.toml` (il reste dans les listes de modules interdits des contrats d'import) ; le commentaire de durée du `Caddyfile` ne parle plus de l'ancienne API ; aucun test ne pose `AGENT_TOKEN`. Le serveur démarre et `make check` passe. (US 11)
12. `docs/features/kanban-etape-3-agents/architecture.md` décrit M16 par « routes en 404 (seam 7) » et liste le SSRF par résolution DNS parmi les risques acceptés. (US 12)
13. Tous les tests existants passent.

## Décisions d'implémentation
- **Tableaux en PDF** : le correctif se fait dans la conversion (filtre Lua ou réglage du gabarit Typst passé par pandoc), sans toucher au prompt ni au rapport de l'agent. Le tableau doit pouvoir se couper entre deux pages (un tableau pandoc devient une `figure` Typst, non sécable par défaut). Les largeurs de colonnes sont automatiques plutôt qu'égales. Aucune configuration n'est lue depuis le dossier de la carte (R-001).
- **Motifs** : refus de `{`, `}` et de toute sous-chaîne `..` dans `Glob.pattern` et `Grep.glob`, en plus des règles actuelles. Les autres caractères de motif (`*`, `?`, `[]`) restent permis.
- **SSRF (choix A, 2026-11-21)** : contrôle de l'URL seule, sans résolution DNS. Analyse avec `urllib.parse` et `ipaddress`, jamais par expression régulière sur l'adresse ; un hôte qui ressemble à une adresse numérique sous une forme non standard (entier, octal, hexadécimal) est refusé. Refus si l'adresse n'est pas globale (`is_global` faux) ou si elle est mappée IPv4 vers une adresse non globale. **Risque accepté** : un nom public qui résout vers une adresse privée passe ; le vrai remède serait un pare-feu de sortie du conteneur, hors périmètre.
- **CLI hors ligne (choix A, 2026-11-21)** : test lent mais exécuté dans `make check` et la CI. Le CLI utilisé est celui du SDK épinglé (0.2.183). Aucune clé ni jeton dans l'environnement du test. `CLAUDE.md` n'étant observable qu'avec un appel au modèle, il reste couvert par `setting_sources=[]` seulement.
- **Pause** : la reprise est `min(resets_at, maintenant + 24 h)`.
- **Orphelin** : l'annulation utilise l'identifiant de carte porté par l'exécution, pas une relecture de la carte.
- **Livrable** : ouverture avec `O_NOFOLLOW`, et le contenu est servi depuis ce descripteur.
- **Ménage** : ticket `Kind: tooling` (F-012), car il touche `requirements.txt`, `pyproject.toml` et le `Caddyfile`.

## Décisions de test
- Un bon test passe par le comportement observable, jamais par les détails internes ; chaque test de refus prouve le chemin qu'il nomme (F-016 : la mutation qui retire la protection le rend rouge).
- Seams : `convert_report` sur un dossier temporaire (PDF lu par son texte extrait) ; `check_tool_call` (fonction pure) ; `reconcile_once` avec horloge et runner factices ; la route du livrable par `TestClient` avec le vrai `create_app` (F-014) ; un test de contrat sur `pyproject.toml` ; le vrai CLI pour R-001.
- Précédents : `tests/test_conversion.py`, `tests/test_path_guard.py`, `tests/test_orchestrator_guards.py`, `tests/test_deliverable.py`, `tests/test_kanban_contracts.py`.

## Hors périmètre
- Le pare-feu de sortie du conteneur (réseau Docker sans accès aux plages privées).
- La résolution DNS dans le garde.
- Le comptage de `Schedule.running` dans la concurrence de l'orchestrateur (coût déjà borné par le plafond quotidien).
- Toute modification des prompts.

## Notes
Date de création du ticket de durcissement : 2026-11-21. Sources : `reviews/final-security.md` et `qa-report.md` de kanban-etape-3-agents, test en production de la carte 2.
