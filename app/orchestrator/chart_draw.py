"""Dessin des graphiques : script autonome lancé dans un processus isolé par la conversion.

Lancé par `python -I chart_draw.py <dossier de sortie>` avec les spécifications déjà validées sur
stdin. Il n'importe que la bibliothèque standard et matplotlib (aucun module `app`). Aucun texte de
l'agent n'est interprété comme une formule : pas de `mathtext`, jamais `usetex`.
"""

import json
import re
import sys
from collections.abc import Mapping, Sequence
from pathlib import Path
from typing import IO, Any

import matplotlib

matplotlib.use("Agg")

from matplotlib.backends.backend_agg import FigureCanvasAgg  # noqa: E402
from matplotlib.figure import Figure  # noqa: E402
from matplotlib.text import Text  # noqa: E402

_FILE = re.compile(r"^[0-9]{1,2}\.png$")


def draw(spec: Mapping[str, Any], target: Path) -> None:
    """Dessine une figure de 1200 × 675 pixels (8 × 4,5 pouces à 150 ppp) dans `target`."""
    figure = Figure(figsize=(8, 4.5), dpi=150)
    FigureCanvasAgg(figure)
    axes = figure.add_subplot()
    labels = list(spec["labels"])
    series = list(spec["series"])
    kind = spec["type"]
    if kind == "pie":
        axes.pie(series[0]["values"], labels=labels)
    elif kind == "line":
        for item in series:
            axes.plot(range(len(labels)), item["values"], marker="o", label=item["name"])
    else:
        width = 0.8 / len(series)
        for index, item in enumerate(series):
            offsets = [position + index * width - 0.4 + width / 2 for position in range(len(labels))]
            axes.bar(offsets, item["values"], width=width, label=item["name"])
    if kind != "pie":
        axes.set_xticks(range(len(labels)), labels, parse_math=False)
        if spec.get("x_label"):
            axes.set_xlabel(spec["x_label"], parse_math=False)
        if spec.get("y_label"):
            axes.set_ylabel(spec["y_label"], parse_math=False)
        if len(series) > 1 or kind == "line":
            axes.legend()
    axes.set_title(spec["title"], parse_math=False)
    for text in figure.findobj(Text):  # légende, étiquettes du camembert : avant toute mesure
        text.set_parse_math(False)
    figure.tight_layout()
    figure.savefig(str(target), format="png")


def main(argv: Sequence[str], stdin: IO[str]) -> int:
    """0 si tout est dessiné, 1 sinon (message court sur stderr)."""
    try:
        if len(argv) != 2:
            raise ValueError("un dossier de sortie attendu")
        folder = Path(argv[1])
        charts = json.load(stdin)["charts"]
        for chart in charts:
            if not isinstance(chart["file"], str) or _FILE.match(chart["file"]) is None:
                raise ValueError("nom de fichier refusé")
            draw(chart["spec"], folder / chart["file"])
    except Exception as error:  # noqa: BLE001 - tout échec devient un code de sortie
        print(f"dessin impossible : {type(error).__name__}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv, sys.stdin))
