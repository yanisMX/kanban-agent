# Standards du projet

Règles propres à ce projet, en plus des standards de l'usine. Moins de 100 lignes. Une règle n'entre qu'après validation, à la rétrospective d'une fonctionnalité.

Format d'une règle :

```markdown
### R-001 — <règle>   [hard|soft]
**Pourquoi :** …
**Comment l'appliquer :** …
**Source :** reviews <NN> de <fonctionnalité>, validée le <date>.
```

### R-001 — Un outil lancé sur le dossier d'un agent n'y lit aucune configuration   [hard]
**Pourquoi :** le serveur a plus de droits que l'agent ; si pandoc, Typst ou le CLI de Claude lisent une configuration, un gabarit ou un script trouvé dans le dossier de la carte, l'agent exécute du code avec les droits du serveur (confused deputy, RCE par `init.lua` au ticket 07).
**Comment l'appliquer :** `HOME`, `XDG_*` et les dossiers de données pointent un dossier vide hors de la carte ; les sources de réglages sont désactivées (`--setting-sources=`, `--data-dir`, métadonnées vidées) ; un test par outil écrit le fichier piégé dans le dossier et vérifie qu'il est ignoré.
**Source :** review 07-security-1 de kanban-etape-3-agents, validée le 2026-11-21.
