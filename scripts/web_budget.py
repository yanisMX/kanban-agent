"""Budget du paquet principal du front.

Usage : `python scripts/web_budget.py <dist> <limite en octets>`.
Additionne la taille gzip (niveau 9) de l'entrée `index.html` du manifeste Vite et de ses
imports statiques, jamais de ses imports dynamiques. Codes : 0 sous la limite, 1 au-dessus,
2 si le manifeste manque ou est illisible.
"""

import gzip
import json
import sys
from pathlib import Path


def _static_chunks(manifest: dict[str, dict[str, object]]) -> list[str]:
    seen: set[str] = set()
    files: list[str] = []
    todo = ["index.html"]
    while todo:
        key = todo.pop()
        if key in seen or key not in manifest:
            continue
        seen.add(key)
        entry = manifest[key]
        file = entry.get("file")
        if isinstance(file, str):
            files.append(file)
        imports = entry.get("imports", [])
        if isinstance(imports, list):
            todo.extend(item for item in imports if isinstance(item, str))
    return files


def main(argv: list[str]) -> int:
    if len(argv) != 2 or not argv[1].isdigit():
        print("Usage : web_budget.py <dist> <limite>", file=sys.stderr)
        return 2
    dist, limit = Path(argv[0]), int(argv[1])
    manifest_path = dist / ".vite" / "manifest.json"
    try:
        manifest = json.loads(manifest_path.read_text())
        if "index.html" not in manifest:
            raise KeyError("index.html")
        total = sum(len(gzip.compress((dist / f).read_bytes(), 9)) for f in _static_chunks(manifest))
    except (OSError, ValueError, KeyError) as error:
        print(f"Manifeste ou fichier illisible : {error}", file=sys.stderr)
        return 2
    print(f"Paquet principal : {total} octets gzip (limite {limit:,})".replace(",", " "))
    return 1 if total > limit else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
