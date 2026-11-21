# 03: garde des outils de l'agent : motifs, URL de WebFetch, configuration du dossier ignorée

Status: in-progress
Blocked by: None
Spec stories: 3, 4, 5, 6
Security boundary: yes

## What to build
`check_tool_call` refuse les motifs `Glob`/`Grep` contenant `{`, `}` ou `..`. Il refuse aussi un `WebFetch` dont l'URL n'est pas en `https`, porte des identifiants, n'a pas d'hôte, contient `\`, une espace ou un caractère de contrôle, ou vise un hôte non public : IP littérale non globale sous toutes ses écritures (dont IPv4 cachée dans IPv6 et formes numériques non standard), nom sans point, `localhost` ou `*.localhost`. Le contrôle porte sur l'URL seule, sans résolution DNS, avec `urllib.parse` et `ipaddress`. Les messages de refus sont fixes et ne contiennent ni l'URL ni l'hôte. Deux tests lancent le vrai CLI du SDK hors ligne pour prouver qu'un `.claude/settings.json` du dossier est ignoré avec les options de l'orchestrateur, et exécuté avec les sources par défaut.

## Acceptance criteria
- [ ] `Glob` avec `{..,x}/{..,y}/*`, `a/../../b` ou `{a,b}` et `Grep` avec un `glob` équivalent sont refusés ; `**/*.md` et `notes/*.txt` sont acceptés
- [ ] `WebFetch` est refusé pour : `127.0.0.1`, `10.0.0.5`, `172.16.0.1`, `192.168.1.1`, `169.254.169.254`, `0.0.0.0`, `[::1]`, `[fc00::1]`, `[::ffff:127.0.0.1]`, `[::7f00:1]`, `[64:ff9b::7f00:1]`, `2130706433`, `0x7f.0.0.1`, `0177.0.0.1`, `127.1`
- [ ] `WebFetch` est refusé pour `http://example.com`, `https://user@example.com`, `https://localhost/`, `https://x.localhost/`, `https://agent/`, `https://caddy/`, `https://127.0.0.1\.evil.com/`, une URL vide ou absente
- [ ] `https://example.com/page`, `https://93.184.215.14/` et `https://example.com:8443/x` sont acceptés
- [ ] Aucun message de refus ne contient l'URL ni l'hôte
- [ ] Le test R-001 lance le CLI du SDK épinglé sans identifiants, dans un dossier avec un `.claude/settings.json` dont le hook `SessionStart` créerait un fichier témoin : avec les options de l'orchestrateur, le témoin n'existe pas ; avec les sources par défaut, il existe ; si le CLI ne démarre pas, les deux tests échouent
- [ ] Pour chaque famille de refus, retirer la règle rend au moins un test rouge (F-016)

## Seams under test
Seam : `check_tool_call(tool_name, tool_input, root)` (fonction pure) ; le vrai CLI pour R-001, avec les options de `build_options`.

## Notes
Critères 3 à 6 de la spec ; choix A pour le SSRF et pour le CLI (2026-11-21) ; décisions 3 et 4 de l'architecture. Tests R-001 verts d'avance (`factory_green_ok`, caractérisation).
